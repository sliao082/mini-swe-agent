"""History management for conversation compression."""

import logging
from typing import Any

try:
    import litellm
except ImportError:
    litellm = None

logger = logging.getLogger("minisweagent.memory.history")


class HistoryManager:
    """Manages conversation history with compression capabilities."""

    def __init__(
        self,
        max_messages: int = 50,
        keep_system: bool = True,
        context_window: int | None = None,
        model_name: str | None = None,
    ):
        """Initialize history manager.

        Args:
            max_messages: Maximum number of messages to keep
            keep_system: Whether to always keep system messages
            context_window: Maximum context window size in tokens (None = disable token-based compression)
            model_name: Model name for token counting (required if context_window is set)
        """
        self.max_messages = max_messages
        self.keep_system = keep_system
        self.context_window = context_window
        self.model_name = model_name

    def _count_tokens(self, messages: list[dict[str, Any]]) -> int:
        """Count tokens in messages using litellm's tokenizer.

        Args:
            messages: List of message dictionaries

        Returns:
            Total token count
        """
        if not litellm:
            logger.warning("litellm not available, cannot count tokens")
            return 0

        if not self.model_name:
            logger.warning("model_name not set, cannot count tokens")
            return 0

        try:
            # Use litellm's token counting
            # litellm.token_counter returns a dict with 'count' key
            result = litellm.token_counter(model=self.model_name, messages=messages)
            if isinstance(result, dict):
                return result.get("count", 0)
            elif isinstance(result, int):
                return result
            else:
                logger.warning(f"Unexpected token_counter result type: {type(result)}")
                return 0
        except Exception as e:
            logger.warning(f"Error counting tokens: {e}, falling back to message count")
            return 0

    def compress_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Compress message history by keeping system messages, first user message, and recent messages.

        This ensures the PR description (first user message) is always preserved,
        along with system instructions and recent conversation context.

        Compression is triggered if:
        1. Message count exceeds max_messages, OR
        2. Token count exceeds context_window (if set)

        Args:
            messages: List of message dictionaries

        Returns:
            Compressed list of messages
        """
        # Check if compression is needed based on message count
        needs_message_compression = len(messages) > self.max_messages

        # Check if compression is needed based on token count
        needs_token_compression = False
        token_count = 0
        if self.context_window and self.model_name:
            token_count = self._count_tokens(messages)
            if token_count > self.context_window:
                needs_token_compression = True
                logger.info(
                    f"COMPRESS: Token count ({token_count}) exceeds context window ({self.context_window}), "
                    f"compressing from {len(messages)} messages"
                )

        # Log compression status
        if needs_message_compression:
            logger.info(f"COMPRESS: Message count ({len(messages)}) exceeds max_messages ({self.max_messages})")
        elif not needs_message_compression and not needs_token_compression:
            if self.context_window and self.model_name:
                logger.debug(f"No compression needed: {len(messages)} messages, {token_count} tokens (limit: {self.max_messages} msgs, {self.context_window} tokens)")
            else:
                logger.debug(f"No compression needed: {len(messages)} messages (limit: {self.max_messages} msgs)")
            return messages

        if not self.keep_system:
            # Simple truncation if not keeping system messages
            return messages[-self.max_messages:]

        # Keep system messages
        system_messages = [msg for msg in messages if msg.get("role") == "system"]
        logger.info(f"COMPRESS: Keeping {len(system_messages)} system messages")

        # Find first user message (usually contains PR description)
        first_user_msg = None
        for msg in messages:
            if msg.get("role") == "user":
                first_user_msg = msg
                break

        if first_user_msg:
            logger.info("COMPRESS: Keeping first user message (task description)")

        # Get other messages (excluding system and first user)
        other_messages = [
            msg for msg in messages
            if msg.get("role") != "system" and msg != first_user_msg
        ]
        logger.info(f"COMPRESS: Processing {len(other_messages)} other messages")

        # Start with system + first user message
        result = system_messages[:]
        if first_user_msg:
            result.append(first_user_msg)

        # If we have too many system messages, prioritize them
        if len(system_messages) >= self.max_messages:
            return system_messages[:self.max_messages]

        # If token-based compression is needed, use binary search to find optimal number of recent messages
        if needs_token_compression:
            # Binary search for the maximum number of recent messages that fit in context window
            low, high = 0, len(other_messages)
            best_recent_count = 0

            while low <= high:
                mid = (low + high) // 2
                test_messages = result + other_messages[-mid:] if mid > 0 else result
                token_count = self._count_tokens(test_messages)

                if token_count <= self.context_window:
                    best_recent_count = mid
                    low = mid + 1
                else:
                    high = mid - 1

            recent_messages = other_messages[-best_recent_count:] if best_recent_count > 0 else []
            logger.info(
                f"COMPRESS: Token-based compression complete - kept {len(recent_messages)} recent messages "
                f"(total: {len(result) + len(recent_messages)} messages, removed {len(messages) - len(result) - len(recent_messages)} messages)"
            )
        else:
            # Message-based compression: use max_messages limit
            reserved_count = len(system_messages) + (1 if first_user_msg else 0)
            available_slots = max(0, self.max_messages - reserved_count)
            recent_messages = other_messages[-available_slots:] if available_slots > 0 else []
            logger.info(
                f"COMPRESS: Message-based compression complete - kept {len(recent_messages)} recent messages "
                f"(total: {len(result) + len(recent_messages)} messages, removed {len(messages) - len(result) - len(recent_messages)} messages)"
            )

        # Combine: system messages + first user message + recent messages
        result.extend(recent_messages)
        
        logger.info(f"COMPRESS: Compression complete - {len(messages)} -> {len(result)} messages")

        return result

    def get_summary_stats(self, messages: list[dict[str, Any]]) -> dict[str, int]:
        """Get statistics about message history.

        Args:
            messages: List of message dictionaries

        Returns:
            Dictionary with statistics
        """
        role_counts = {}
        total_chars = 0

        for msg in messages:
            role = msg.get("role", "unknown")
            role_counts[role] = role_counts.get(role, 0) + 1
            total_chars += len(msg.get("content", ""))

        return {
            "total_messages": len(messages),
            "total_characters": total_chars,
            "role_counts": role_counts,
            "compressed": len(messages) > self.max_messages
        }