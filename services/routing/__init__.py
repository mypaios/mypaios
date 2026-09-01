"""Local-first, cost-aware routing across candidate (url, model, headers)."""
from services.routing.router import (  # noqa: F401
    TIER_LOCAL,
    TIER_FREE,
    TIER_PAID,
    TIER_UNKNOWN,
    TIER_NAMES,
    classify_candidate,
    order_candidates,
    estimate_cost,
    filter_for_spend,
    plan_route,
)
