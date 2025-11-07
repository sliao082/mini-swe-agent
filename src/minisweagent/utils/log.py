import logging
from pathlib import Path

from rich.logging import RichHandler


def _setup_root_logger() -> None:
    logger = logging.getLogger("minisweagent")
    logger.setLevel(logging.DEBUG)
    _handler = RichHandler(
        show_path=False,
        show_time=False,
        show_level=False,
        markup=True,
    )
    _formatter = logging.Formatter("%(name)s: %(levelname)s: %(message)s")
    _handler.setFormatter(_formatter)
    logger.addHandler(_handler)
    
    # Also configure litellm_model logger to show INFO level logs
    litellm_logger = logging.getLogger("litellm_model")
    litellm_logger.setLevel(logging.INFO)
    # Create a separate handler instance for litellm_model
    if not litellm_logger.handlers:
        litellm_handler = RichHandler(
            show_path=False,
            show_time=False,
            show_level=False,
            markup=True,
        )
        litellm_handler.setFormatter(_formatter)
        litellm_logger.addHandler(litellm_handler)
        litellm_logger.propagate = False


def add_file_handler(path: Path | str, level: int = logging.DEBUG, *, print_path: bool = True) -> None:
    logger = logging.getLogger("minisweagent")
    handler = logging.FileHandler(path)
    handler.setLevel(level)
    formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    
    # Also add file handler for litellm_model logger so conversation logs are saved
    litellm_logger = logging.getLogger("litellm_model")
    litellm_file_handler = logging.FileHandler(path)
    litellm_file_handler.setLevel(logging.INFO)
    litellm_file_handler.setFormatter(formatter)
    litellm_logger.addHandler(litellm_file_handler)
    
    # Also add file handler for memory history logger
    memory_logger = logging.getLogger("minisweagent.memory.history")
    memory_file_handler = logging.FileHandler(path)
    memory_file_handler.setLevel(logging.INFO)
    memory_file_handler.setFormatter(formatter)
    memory_logger.addHandler(memory_file_handler)
    
    if print_path:
        print(f"Logging to '{path}'")


_setup_root_logger()
logger = logging.getLogger("minisweagent")


__all__ = ["logger"]
