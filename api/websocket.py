"""
WebSocket Handler

Manages WebSocket connections for real-time progress updates.
Clients connect with their job_id to receive live pipeline progress.
"""
import json
from typing import Dict, Set
from fastapi import WebSocket, WebSocketDisconnect
from models.schemas import DubbingJob, ProgressUpdate
from utils.logger import api_logger as logger


# Active WebSocket connections: job_id -> set of WebSocket connections
_connections: Dict[str, Set[WebSocket]] = {}


async def connect(websocket: WebSocket, job_id: str):
    """
    Accept a WebSocket connection and register it for a specific job.
    
    Args:
        websocket: The WebSocket connection
        job_id: Job ID to receive updates for
    """
    await websocket.accept()
    
    if job_id not in _connections:
        _connections[job_id] = set()
    
    _connections[job_id].add(websocket)
    logger.info(f"📡 WebSocket connected for job {job_id} "
                f"(total: {len(_connections[job_id])} connections)")


async def disconnect(websocket: WebSocket, job_id: str):
    """
    Remove a WebSocket connection.
    
    Args:
        websocket: The WebSocket connection to remove
        job_id: Job ID the connection was registered for
    """
    if job_id in _connections:
        _connections[job_id].discard(websocket)
        if not _connections[job_id]:
            del _connections[job_id]
    
    logger.info(f"📡 WebSocket disconnected for job {job_id}")


async def broadcast_progress(job: DubbingJob):
    """
    Broadcast progress update to all connected clients for a job.
    
    Args:
        job: The DubbingJob with current progress
    """
    if job.job_id not in _connections:
        return
    
    # Build progress update
    current_step_obj = None
    for step in job.steps:
        if step.status == "running":
            current_step_obj = step
            break
    
    update = ProgressUpdate(
        job_id=job.job_id,
        status=job.status,
        overall_progress=job.overall_progress,
        current_step=job.current_step,
        step_progress=current_step_obj.progress if current_step_obj else 0,
        message=current_step_obj.message if current_step_obj else "",
        steps=job.steps,
        transcribed_text=job.transcribed_text,
        translated_text=job.translated_text,
    )
    
    message = update.model_dump_json()
    
    # Send to all connected clients
    dead_connections = set()
    for ws in _connections[job.job_id]:
        try:
            await ws.send_text(message)
        except Exception:
            dead_connections.add(ws)
    
    # Clean up dead connections
    for ws in dead_connections:
        _connections[job.job_id].discard(ws)


async def websocket_endpoint(websocket: WebSocket, job_id: str):
    """
    WebSocket endpoint handler.
    
    Accepts connection, sends current status, and keeps alive
    until the client disconnects or the job completes.
    """
    await connect(websocket, job_id)
    
    try:
        # Send current job status immediately
        from api.app import jobs_store
        job = jobs_store.get(job_id)
        if job:
            await broadcast_progress(job)
        
        # Keep connection alive
        while True:
            # Wait for client messages (ping/pong, or close)
            data = await websocket.receive_text()
            
            # Handle ping
            if data == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    
    except WebSocketDisconnect:
        pass
    finally:
        await disconnect(websocket, job_id)
