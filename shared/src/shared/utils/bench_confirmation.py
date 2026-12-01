"""Refuse to advance past a declined physical handoff."""
from prefect.input import RunInput
from shared.utils.operator_input import ask_operator


class BenchConfirmation(RunInput):
    confirmed: bool


async def confirm_handoff(message: str) -> None:
    answer = await ask_operator(message, BenchConfirmation, description=message)
    if not answer.confirmed:
        raise RuntimeError("Operator declined the handoff. Inspect the workcell before resuming operations.")
