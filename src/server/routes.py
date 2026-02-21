"""
routes.py — Layer 3
Health and monitoring HTTP endpoints for the Mio AI server.
"""
import time
from fastapi import APIRouter

router = APIRouter()

# Simple in-memory metrics (shared via module-level state)
_metrics = {
    "start_time": time.time(),
    "total_calls": 0,
    "active_sessions": 0,
    "total_latency_ms": 0.0,
    "completed_calls": 0,
}


def increment_calls():
    _metrics["total_calls"] += 1
    _metrics["active_sessions"] += 1


def decrement_sessions():
    _metrics["active_sessions"] = max(0, _metrics["active_sessions"] - 1)


def record_latency(latency_ms: float):
    _metrics["total_latency_ms"] += latency_ms
    _metrics["completed_calls"] += 1


@router.get("/health")
async def health():
    """Server health check."""
    return {
        "status": "ok",
        "version": "3.0",
        "uptime_seconds": round(time.time() - _metrics["start_time"], 1),
    }


@router.get("/sessions")
async def sessions():
    """Active session count."""
    return {
        "active_sessions": _metrics["active_sessions"],
        "total_calls": _metrics["total_calls"],
    }


@router.get("/metrics")
async def metrics():
    """Performance metrics."""
    completed = _metrics["completed_calls"]
    avg_latency = (
        round(_metrics["total_latency_ms"] / completed, 1)
        if completed > 0
        else 0.0
    )
    return {
        "total_calls": _metrics["total_calls"],
        "active_sessions": _metrics["active_sessions"],
        "completed_calls": completed,
        "avg_latency_ms": avg_latency,
        "uptime_seconds": round(time.time() - _metrics["start_time"], 1),
    }
