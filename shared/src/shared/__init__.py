"""
Shared library for workflow-template.

Subpackages map to the four conventional categories:

  config/   — per-instrument constants (service names, deck dimensions, defaults)
  library/  — custom labware, liquid classes, and other hardware definitions
  steps/    — reusable @task functions, grouped by hardware/service component
  utils/    — cross-cutting helpers (operator input, validators, etc.)

Workflows import from these subpackages by absolute path:

  from shared.config.plateloc import INSTRUMENT_NAME
  from shared.steps.plateloc import open_plateloc_stage
  from shared.utils.operator_input import operator_confirm
"""
