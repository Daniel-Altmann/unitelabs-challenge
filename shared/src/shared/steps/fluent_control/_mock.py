"""Mock implementation of the Tecan FluentControl service interface.

Provides FluentControlMock — a drop-in replacement for the SDK Service object
returned by get_fluentcontrol_service. Used when simulate=True to run the
workflow end-to-end without a live connector.

The mock implements the same duck-typed interface consumed by fluent_control._steps:
  service.execution_channel_controller.get_is_alive()
  service.execution_channel_controller.get_channel()
  service.execution_channel_controller.finish_command()
  service.execution_channel_controller.execute_command(command)
  service.runtime_controller.prepare_method(method)
  service.runtime_controller.run_method()
"""


class _ExecutionChannelControllerMock:
    async def get_is_alive(self) -> bool:
        return False  # clean state — skips the "close existing channel" branch

    async def get_channel(self) -> str:
        return "mock-channel"

    async def finish_command(self) -> None:
        pass

    async def execute_command(self, command: str) -> None:
        pass


class _RuntimeControllerMock:
    async def prepare_method(self, method: str) -> None:
        pass

    async def run_method(self) -> None:
        pass


class FluentControlMock:
    """Simulated FluentControl service. Accepts all step calls and no-ops them."""

    name = "FluentControl (mock)"
    id = "mock"
    execution_channel_controller = _ExecutionChannelControllerMock()
    runtime_controller = _RuntimeControllerMock()
