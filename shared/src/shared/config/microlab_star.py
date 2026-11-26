"""
Hamilton Microlab STAR instrument configuration.

Workflows that target the Microlab STAR import these constants instead of
hard-coding instrument names and timeouts. Keeping them here means a service
rename or hardware swap is a one-line change in one place.
"""

INSTRUMENT_NAME = "Hamilton Microlab STAR"
OPERATOR_TIMEOUT_SECONDS = 3600
