"""
Console entrypoint for local runs.

# Simulation (default) — no hardware required
uv run --directory w02-liquid-handling workflow

# Real hardware — load .env for UniteLabs credentials
uv run --env-file .env --directory w02-liquid-handling workflow --hardware

# Custom device name
uv run --env-file .env --directory w02-liquid-handling workflow --hardware --device "My Hamilton"
"""

import argparse
import asyncio

from shared.config.microlab_star import INSTRUMENT_NAME

from .workflow import liquid_handling


def main() -> None:
    """Parse args and run the workflow."""

    parser = argparse.ArgumentParser(description="Run w02-liquid-handling locally.")
    parser.add_argument(
        "--hardware",
        action="store_true",
        help="Run against the real instrument (default: simulation mode, no hardware).",
    )
    parser.add_argument(
        "--device",
        default=INSTRUMENT_NAME,
        help="UniteLabs service name for the Hamilton Microlab STAR (default: %(default)r).",
    )
    args = parser.parse_args()
    asyncio.run(liquid_handling(simulate=not args.hardware, device_name=args.device))


if __name__ == "__main__":
    main()
