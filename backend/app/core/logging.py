import sys
from contextvars import ContextVar

from loguru import logger


lead_correlation_id: ContextVar[str] = ContextVar("lead_correlation_id", default="-")


def set_correlation_id(lead_id: str) -> None:
    lead_correlation_id.set(lead_id)


def _inject_correlation_id(record: dict) -> None:
    record["extra"]["correlation_id"] = lead_correlation_id.get()


def configure_logging() -> None:
    logger.remove()
    logger.configure(patcher=_inject_correlation_id)
    logger.add(
        sys.stdout,
        format="{time:YYYY-MM-DDTHH:mm:ss.SSSZ} | {level} | {extra[correlation_id]} | {module} | {message}",
        serialize=False,
        backtrace=False,
        diagnose=False,
    )
