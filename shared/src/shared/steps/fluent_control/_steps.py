"""Shared Tecan FluentControl @step steps.

Connection, channel, and method-execution steps for the Tecan FluentControl
service.
"""

import asyncio

from unitelabs.sdk import AsyncApiClient, get_logger, step
from unitelabs.sdk.core import Service


@step(name="Get FluentControl Service")
async def get_fluentcontrol_service(connector_name: str) -> Service:
    """Connects to a FluentControl connector using the specified connector name.

    Args:
        connector_name (str): The name of the connector to retrieve.

    Returns:
        Service: A connected FluentControl service instance.

    Raises:
        AttributeError: If the service is `None`, indicating the connector was not found.
        Exception: For any other errors encountered during service retrieval.
    """
    logger = get_logger()
    client = AsyncApiClient()
    service = None
    try:
        service = await client.get_service_by_name(connector_name)
        if not service:
            msg = "Service is None"
            raise AttributeError(msg)
        logger.info("Connected to %s connector with ID: %s", service.name, service.id)

    except AttributeError:
        if service is None:
            logger.exception(
                "AttributeError: connector '%s' is None. "
                "Check the connector name spelling and that it is available on the platform.",
                connector_name,
            )
        raise
    except Exception:
        logger.exception("exception:")
        raise
    return service


@step(name="Check Execution Channel Status")
async def check_execution_channel(service: Service) -> None:
    """Checks whether the execution channel is alive and retrieves the open channel name, if available.

    Args:
        service (Service): An active FluentControl service instance.

    Raises:
        RuntimeError: If the execution channel is not alive, indicating that communication cannot proceed.
    """
    logger = get_logger()
    is_channel_alive = await service.execution_channel_controller.get_is_alive()  # type: ignore
    await asyncio.sleep(2)  # required as next command fails as system not in the right state yet.
    logger.info("Channel status is alive: %s", is_channel_alive)

    if is_channel_alive:
        channel = await service.execution_channel_controller.get_channel()  # type: ignore
        logger.info("Open communication channel on: %s", channel)
        await service.execution_channel_controller.finish_command()  # type: ignore
        logger.info("Closing existing channel.")


@step(name="Prepare Method")
async def prepare_method(service: Service, method_name: str) -> None:
    """Prepares the specified method for execution in FluentControl.

    Args:
        service (Service): The FluentControl service instance.
        method_name (str): The name of the method to prepare.

    Raises:
        Exception: If method preparation fails due to invalid state or method not being found.
    """
    logger = get_logger()
    try:
        await service.runtime_controller.prepare_method(method=method_name)  # type: ignore
        logger.info("Prepared method: %s", method_name)
    except Exception:
        logger.exception("exception:")
        raise


@step(name="Run Method")
async def run_method(service: Service) -> None:
    """Starts execution of the currently prepared method in FluentControl.

    Args:
        service (Service): The FluentControl service instance.
    """
    logger = get_logger()
    await service.runtime_controller.run_method()  # type: ignore
    logger.info("Started method")


@step(name="Finish Command")
async def finish_command(service: Service) -> None:
    """Closes the execution channel and returns to EditMode.

    Args:
        service (Service): The FluentControl service instance.
    """
    logger = get_logger()
    await service.execution_channel_controller.finish_command()  # type: ignore
    logger.info("Finished command.")
