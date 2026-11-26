"""
PlateLoc Steps — Public API

Usage:
  from shared.steps.plateloc import (
    connect_to_plateloc,
    open_plateloc_stage,
    close_plateloc_stage,
  )
"""

from ._steps import close_plateloc_stage, connect_to_plateloc, open_plateloc_stage

__all__ = [
    "close_plateloc_stage",
    "connect_to_plateloc",
    "open_plateloc_stage",
]
