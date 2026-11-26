# shared

Shared library for the workflow-template repo. Consumed by every workflow.

## Layout

```
shared/src/shared/
├── config/    per-instrument constants (Hamilton STAR, PlateLoc, …)
├── library/   custom labware, liquid classes
├── steps/     reusable @task functions, grouped by component
└── utils/     cross-cutting helpers (operator input, validators)
```

Import by absolute path from any workflow:

```python
from shared.config.plateloc import INSTRUMENT_NAME
from shared.library.labware import CustomDemoPlate
from shared.steps.plateloc import open_plateloc_stage
from shared.utils.operator_input import operator_confirm
```

## Deploy

`shared/` is vendored into each workflow's deployment bundle by
`scripts/deploy.py`, so the same import path resolves on the platform worker
without any rewriting.
