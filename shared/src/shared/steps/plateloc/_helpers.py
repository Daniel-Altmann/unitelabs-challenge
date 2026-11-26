"""
PlateLoc Helpers (SDK-level operations)

Plain async functions that wrap UniteLabs SDK calls.
NOT tracked by the workflow engine — only Steps (@task) are tracked.
"""

from unitelabs.sdk import AsyncApiClient


async def get_plateloc_service(device_name: str):
    """
    Connect to the PlateLoc sealer service by name.

    Args:
      device_name: UniteLabs service name for the PlateLoc device.

    Returns:
      Tuple of (plateloc_service, client).

    Raises:
      ValueError: If the service is not found on the platform.
    """

    client = AsyncApiClient()
    service = await client.get_service_by_name(device_name)
    if service is None:
        msg = (
            f"PlateLoc service '{device_name}' not found. "
            "Check the device name and that it is connected to the platform."
        )
        raise ValueError(msg)
    return service, client
