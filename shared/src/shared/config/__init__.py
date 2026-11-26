"""
Per-instrument configuration.

Each module under `config/` collects the constants and defaults specific to one
piece of hardware on the lab — the UniteLabs service name, deck dimensions,
default speeds, anything that should be referenced rather than hard-coded in a
workflow. Workflows import the constants they need:

  from shared.config.microlab_star import INSTRUMENT_NAME
"""
