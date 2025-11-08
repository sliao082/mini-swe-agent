import json
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import litellm
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    retry_if_not_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from minisweagent.models import GLOBAL_MODEL_STATS

logger = logging.getLogger("litellm_model")

# Global rate limiting: thread-safe request spacing
_last_request_time: dict[str, float] = {}
_request_lock = threading.Lock()


@dataclass
class LitellmModelConfig:
    model_name: str
    model_kwargs: dict[str, Any] = field(default_factory=dict)
    litellm_model_registry: Path | str | None = os.getenv("LITELLM_MODEL_REGISTRY_PATH")
    request_delay: float = field(
        default_factory=lambda: float(os.getenv("MSWEA_REQUEST_DELAY", "0.2"))
    )  # Delay between requests in seconds
    timeout: int = field(
        default_factory=lambda: int(os.getenv("MSWEA_MODEL_TIMEOUT", "120"))
    )  # Timeout for API calls in seconds (default: 2 minutes)


class LitellmModel:
    def __init__(self, **kwargs):
        self.config = LitellmModelConfig(**kwargs)
        self.cost = 0.0
        self.n_calls = 0
        if self.config.litellm_model_registry and Path(self.config.litellm_model_registry).is_file():
            litellm.utils.register_model(json.loads(Path(self.config.litellm_model_registry).read_text()))
        if self.config.request_delay > 0:
            logger.info(f"Rate limiting enabled: {self.config.request_delay}s delay between requests (max {1.0/self.config.request_delay:.1f} req/s per worker)")

    def _enforce_rate_limit(self):
        """Enforce rate limiting by ensuring minimum delay between requests."""
        if self.config.request_delay <= 0:
            return

        current_time = time.time()
        with _request_lock:
            # Use model name as key to allow different models to have independent rate limits
            model_key = self.config.model_name
            last_time = _last_request_time.get(model_key, 0)
            time_since_last = current_time - last_time

            if time_since_last < self.config.request_delay:
                sleep_time = self.config.request_delay - time_since_last
                logger.debug(
                    f"Rate limiting: sleeping {sleep_time:.3f}s "
                    f"(delay={self.config.request_delay}s, since_last={time_since_last:.3f}s)"
                )
                time.sleep(sleep_time)

            _last_request_time[model_key] = time.time()

    @retry(
        stop=stop_after_attempt(20),
        wait=wait_exponential(multiplier=60, min=60, max=600),  # Start at 1 minute, exponential backoff
        before_sleep=before_sleep_log(logger, logging.WARNING),
        retry=retry_if_exception_type(litellm.exceptions.RateLimitError),
        reraise=True,
    )
    @retry(
        stop=stop_after_attempt(10),
        wait=wait_exponential(multiplier=1, min=4, max=60),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        retry=retry_if_not_exception_type(
            (
                litellm.exceptions.UnsupportedParamsError,
                litellm.exceptions.NotFoundError,
                litellm.exceptions.PermissionDeniedError,
                litellm.exceptions.ContextWindowExceededError,
                litellm.exceptions.APIError,
                litellm.exceptions.AuthenticationError,
                litellm.exceptions.RateLimitError,  # Add this to exclusions since we handle it separately
                KeyboardInterrupt,
            )
        ),
    )
    def _query(self, messages: list[dict[str, str]], **kwargs):
        # Enforce rate limiting before making the request
        self._enforce_rate_limit()

        try:
            # Set timeout for API calls to prevent hanging
            query_kwargs = self.config.model_kwargs | kwargs
            if "timeout" not in query_kwargs:
                query_kwargs["timeout"] = self.config.timeout
            
            return litellm.completion(
                model=self.config.model_name, messages=messages, **query_kwargs
            )
        except litellm.exceptions.AuthenticationError as e:
            e.message += " You can permanently set your API key with `mini-extra config set KEY VALUE`."
            raise e

    def query(self, messages: list[dict[str, str]], **kwargs) -> dict:
        # Log the messages being sent to the model
        logger.info("=" * 80)
        logger.info(f"SENDING MESSAGE TO MODEL ({self.config.model_name}) - Call #{self.n_calls + 1}")
        logger.info("=" * 80)
        for i, msg in enumerate(messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            # Truncate very long messages for readability
            content_preview = content[:500] + "..." if len(content) > 500 else content
            logger.info(f"[{i+1}] {role.upper()}: {content_preview}")
        logger.info("=" * 80)
        
        response = self._query(messages, **kwargs)
        try:
            cost = litellm.cost_calculator.completion_cost(response)
        except Exception as e:
            logger.critical(
                f"Error calculating cost for model {self.config.model_name}: {e}. "
                "Please check the 'Updating the model registry' section in the documentation at "
                "https://klieret.short.gy/litellm-model-registry Still stuck? Please open a github issue for help!"
            )
            raise
        self.n_calls += 1
        self.cost += cost
        GLOBAL_MODEL_STATS.add(cost)

        # Handle empty choices response
        if not response.choices:
            raise ValueError("API response contains no choices. This may indicate an API issue or invalid request.")

        response_content = response.choices[0].message.content or ""  # type: ignore
        
        # Log the response received from the model
        logger.info("=" * 80)
        logger.info(f"RECEIVED RESPONSE FROM MODEL ({self.config.model_name}) - Call #{self.n_calls}")
        logger.info(f"Cost: ${cost:.6f} | Total Cost: ${self.cost:.2f}")
        logger.info("=" * 80)
        response_preview = response_content[:500] + "..." if len(response_content) > 500 else response_content
        logger.info(f"ASSISTANT: {response_preview}")
        logger.info("=" * 80)

        return {
            "content": response_content,
            "extra": {
                "response": response.model_dump(),
            },
        }

    def get_template_vars(self) -> dict[str, Any]:
        return asdict(self.config) | {"n_model_calls": self.n_calls, "model_cost": self.cost}
