import pytest

from fauth.utils import Logger


@pytest.mark.asyncio
async def test_logger_records_info_event_when_info_is_called(
    capture_logs: list[dict],
    message: str,
    logger: Logger,
) -> None:
    await logger.info(message)
    assert capture_logs[0]["event"] == message
    assert capture_logs[0]["log_level"] == "info"


@pytest.mark.asyncio
async def test_logger_records_debug_event_when_debug_is_called(
    capture_logs: list[dict],
    message: str,
    logger: Logger,
) -> None:
    await logger.debug(message)
    assert capture_logs[0]["event"] == message
    assert capture_logs[0]["log_level"] == "debug"


@pytest.mark.asyncio
async def test_logger_records_warning_event_when_warning_is_called(
    capture_logs: list[dict],
    message: str,
    logger: Logger,
) -> None:
    await logger.warning(message)
    assert capture_logs[0]["event"] == message
    assert capture_logs[0]["log_level"] == "warning"


@pytest.mark.asyncio
async def test_logger_records_error_event_when_error_is_called(
    capture_logs: list[dict],
    message: str,
    logger: Logger,
) -> None:
    await logger.error(message)
    assert capture_logs[0]["event"] == message
    assert capture_logs[0]["log_level"] == "error"
