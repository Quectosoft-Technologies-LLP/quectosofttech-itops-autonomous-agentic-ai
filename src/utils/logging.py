"""Structured logging configuration."""

import logging
import sys
from typing import Any, Dict, Optional

import structlog


def configure_logging(level: str = "INFO", json_format: bool = True) -> None:
    """Configure structured logging."""
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )
    
    # Configure structlog
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.ExtraAdder(),
    ]
    
    if json_format:
        structlog.configure(
            processors=shared_processors + [
                structlog.processors.dict_tracebacks,
                structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(
                getattr(logging, level.upper())
            ),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )
    else:
        structlog.configure(
            processors=shared_processors + [
                structlog.dev.ConsoleRenderer(colors=True),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(
                getattr(logging, level.upper())
            ),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )


def get_logger(name: str) -> structlog.BoundLogger:
    """Get a structured logger."""
    return structlog.get_logger(name)


class ContextualLogger:
    """Logger with automatic context binding."""

    def __init__(self, logger: structlog.BoundLogger, context: Dict[str, Any]):
        self.logger = logger
        self.context = context

    def info(self, event: str, **kwargs: Any) -> None:
        self.logger.info(event, **{**self.context, **kwargs})

    def warning(self, event: str, **kwargs: Any) -> None:
        self.logger.warning(event, **{**self.context, **kwargs})

    def error(self, event: str, **kwargs: Any) -> None:
        self.logger.error(event, **{**self.context, **kwargs})

    def debug(self, event: str, **kwargs: Any) -> None:
        self.logger.debug(event, **{**self.context, **kwargs})
