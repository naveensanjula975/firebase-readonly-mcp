import logging

import structlog


def configure_logging(level: str) -> None:
    # Protocol and access logs can include raw arguments, URLs or validation errors.
    for name in ("mcp", "google", "uvicorn.access", "httpx", "httpcore", "grpc"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    # Audit events always retain INFO, even when operational logs are quieter.
    logging.getLogger("uvicorn.error").setLevel(level)
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(min(logging.INFO, getattr(logging, level))),
        logger_factory=structlog.PrintLoggerFactory(),
    )
