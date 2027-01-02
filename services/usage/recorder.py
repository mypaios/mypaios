"""Cost enrichment + spend metering for every LLM generation.

Why this module exists: the spend ledger used to have exactly one writer, on
the chat path. Every other dispatch site (agent loop, scheduled tasks, Mail
Guard, deep research, skills…) spent money invisibly. Any "budget" built on
that would have been fiction, so metering had to become callable from
anywhere first.

`routes/chat_helpers.py` keeps its original public functions as thin wrappers
over this module, so the chat path's behavior is unchanged.
"""
import logging

logger = logging.getLogger(__name__)


def enrich_cost(metrics: dict, endpoint_url: str = None) -> dict:
    """Fill cost_usd/cost_source (+provider) on a metrics dict.

    Provider-reported cost (e.g. OpenRouter's usage.cost) wins and is never
    overwritten; otherwise the layered PriceBook computes it, and an unknown
    price yields cost_source='unknown' — the UI shows 'unknown', never a
    guess. Local endpoints are free ('local'). Estimated token counts produce
    cost_source='estimated'.
    """
    try:
        from services.pricing import get_price, compute_cost
        from services.pricing.pricebook import is_local_url
        from src.llm_core import _detect_provider
        provider = _detect_provider(endpoint_url or "")
        metrics.setdefault("provider", provider)
        if metrics.get("cost_usd") is not None:          # reported — the truth
            metrics.setdefault("cost_source", "reported")
            return metrics
        model = metrics.get("served_model") or metrics.get("model") or ""
        local = provider == "ollama" or is_local_url(endpoint_url)
        model_meta = _lookup_model_meta(endpoint_url, model) if not local and endpoint_url else None
        price = get_price(model, model_meta=model_meta, is_local=local)
        cost = compute_cost(metrics, price, provider)
        if cost is None:
            metrics["cost_source"] = "unknown"
        else:
            metrics["cost_usd"] = cost
            src = (price or {}).get("source", "unknown")
            metrics["cost_source"] = (
                "estimated"
                if metrics.get("usage_source") == "estimated" and src not in ("local",)
                else src
            )
    except Exception as e:
        logger.debug(f"cost enrichment failed: {e}")
    return metrics


def _lookup_model_meta(endpoint_url: str, model: str):
    """Per-model catalog metadata (pricing, context) captured at probe time."""
    try:
        import json
        from core.database import SessionLocal, ModelEndpoint
        db = SessionLocal()
        try:
            base = endpoint_url.split("/chat/completions")[0].rstrip("/")
            for ep in db.query(ModelEndpoint).filter(ModelEndpoint.model_meta.isnot(None)).all():
                ep_base = (ep.base_url or "").rstrip("/")
                if base.startswith(ep_base) or ep_base.startswith(base):
                    meta = (json.loads(ep.model_meta) or {}).get(model)
                    if meta:
                        return meta
        finally:
            db.close()
    except Exception:
        pass
    return None


def record_generation(
    metrics: dict,
    endpoint_url: str = None,
    *,
    session_id: str = None,
    owner: str = None,
    message_id: str = None,
    enrich: bool = True,
) -> dict:
    """Meter one generation: enrich its cost, then persist it.

    Writes a UsageLedger row (counts + cost only, never content) and, when the
    generation belongs to a chat session, adds to that session's running
    totals. Safe to call from any dispatch site — a `session_id` that doesn't
    correspond to a chat session still gets a ledger row, which is what makes
    background spend visible.

    Never raises: metering must not be able to break a working generation.
    """
    try:
        if enrich:
            enrich_cost(metrics, endpoint_url)
        in_t = metrics.get("input_tokens", 0) or 0
        out_t = metrics.get("output_tokens", 0) or 0
        if not (in_t or out_t):
            return metrics

        from core.database import SessionLocal, Session as DBSession, UsageLedger
        db = SessionLocal()
        try:
            db_s = (
                db.query(DBSession).filter(DBSession.id == session_id).first()
                if session_id else None
            )
            cost = metrics.get("cost_usd")
            if db_s:
                db_s.total_input_tokens = (db_s.total_input_tokens or 0) + in_t
                db_s.total_output_tokens = (db_s.total_output_tokens or 0) + out_t
                if cost:
                    db_s.total_cost_usd = (db_s.total_cost_usd or 0.0) + float(cost)
            db.add(UsageLedger(
                owner=owner or (getattr(db_s, "owner", None) if db_s else None),
                session_id=session_id,
                message_id=message_id,
                provider=metrics.get("provider"),
                model=metrics.get("served_model") or metrics.get("model"),
                input_tokens=in_t,
                output_tokens=out_t,
                cached_tokens=metrics.get("cached_tokens", 0) or 0,
                cache_write_tokens=metrics.get("cache_write_tokens", 0) or 0,
                reasoning_tokens=metrics.get("reasoning_tokens", 0) or 0,
                cost_usd=(float(cost) if cost is not None else None),
                cost_source=metrics.get("cost_source"),
                response_id=metrics.get("response_id"),
            ))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"usage metering failed: {e}")
    return metrics


def spend_to_date(owner: str = None) -> dict:
    """Total recorded cloud spend, from the ledger.

    Returns {"cost_usd": float, "unknown_rows": int}. `unknown_rows` counts
    non-local generations whose price we couldn't resolve — spend that really
    happened but isn't in the total. Callers gating on a budget should treat a
    non-zero count as "the true total is at least this much", not as zero.
    """
    out = {"cost_usd": 0.0, "unknown_rows": 0}
    try:
        from core.database import SessionLocal, UsageLedger
        db = SessionLocal()
        try:
            q = db.query(UsageLedger)
            if owner:
                q = q.filter(UsageLedger.owner == owner)
            total = 0.0
            unknown = 0
            for r in q.all():
                if r.cost_usd is not None:
                    total += r.cost_usd
                elif (r.provider or "") not in ("ollama", "local", ""):
                    unknown += 1
            out["cost_usd"] = round(total, 6)
            out["unknown_rows"] = unknown
        finally:
            db.close()
    except Exception as e:
        logger.debug(f"spend_to_date failed: {e}")
    return out


def remaining_allowance(owner: str = None) -> dict:
    """How much of the granted cloud allowance is left.

    The allowance is a pot the user tops up (`cloud_spend_allowance_usd`), not
    a calendar budget — spend is approved per run, so what matters is "how
    much did I agree to spend, and how much of it is gone".
    """
    from src.settings import get_setting
    try:
        granted = float(get_setting("cloud_spend_allowance_usd") or 0.0)
    except (TypeError, ValueError):
        granted = 0.0
    spent = spend_to_date(owner)
    remaining = round(granted - spent["cost_usd"], 6)
    return {
        "granted_usd": granted,
        "spent_usd": spent["cost_usd"],
        "remaining_usd": max(0.0, remaining),
        "exhausted": remaining <= 0,
        "unknown_rows": spent["unknown_rows"],
    }
