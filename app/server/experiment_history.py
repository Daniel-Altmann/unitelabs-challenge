"""Read the experiment ledger created by the team's harness."""

import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException

from weekend.experiments import ExperimentStore, NotFound

from .common import AUDIT, redact

router = APIRouter(prefix="/api/experiments")


@lru_cache(maxsize=1)
def open_store(path: Path) -> ExperimentStore:
    return ExperimentStore(path)


def experiment_store():
    configured = os.getenv("UX_EXPERIMENT_DB")
    path = Path(configured).expanduser() if configured else AUDIT / "experiments.sqlite3"
    return open_store(path) if path.is_file() else None


@router.get("")
def experiments():
    store = experiment_store()
    return redact({"experiments": store.list_experiments() if store else []})


@router.get("/{experiment_id}")
def experiment(experiment_id: str):
    store = experiment_store()
    try:
        if store:
            return redact(store.detail(experiment_id))
    except NotFound:
        pass
    raise HTTPException(404, "This experiment is no longer in the local ledger.")
