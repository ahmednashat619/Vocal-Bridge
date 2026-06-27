"""
Health Check API Route

Provides a health endpoint for monitoring the server status,
active jobs, and system information.
"""
import time
from fastapi import APIRouter
from models.schemas import HealthResponse

router = APIRouter(tags=["Health"])

_start_time = time.time()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Check API health status.
    
    Returns server status, version, active job count, and uptime.
    """
    from api.app import jobs_store
    
    active = sum(
        1 for j in jobs_store.values()
        if j.status not in ("completed", "failed")
    )
    
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        active_jobs=active,
        uptime_seconds=round(time.time() - _start_time, 1),
    )
