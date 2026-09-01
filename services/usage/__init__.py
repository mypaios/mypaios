"""Spend metering — one entry point every LLM dispatch site can call.

Lives under services/ (not routes/) so background workers in src/ can meter
their spend too: src/ → services/ is the right dependency direction, whereas
importing routes/ from src/ is not.
"""
from services.usage.recorder import (  # noqa: F401
    enrich_cost,
    record_generation,
    spend_to_date,
    remaining_allowance,
)
