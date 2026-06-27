"""
Dubbing API Routes

Core API endpoints for creating, monitoring, and downloading dubbing jobs.
Handles file uploads, background processing, and result delivery.
"""
import asyncio
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
import yt_dlp

from models.schemas import (
    DubbingJob, DubResponse, JobStatusResponse, JobStatus
)
from pipeline.vocal_bridge import VocalBridgeOrchestrator
from utils.file_manager import get_upload_path
from utils.logger import api_logger as logger
from config import ALLOWED_VIDEO_EXTENSIONS, MAX_UPLOAD_SIZE_MB, SUPPORTED_LANGUAGES

router = APIRouter(tags=["Dubbing"])


async def _progress_callback(job: DubbingJob):
    """
    Callback for pipeline progress updates.
    Sends updates to connected WebSocket clients.
    """
    from api.websocket import broadcast_progress
    await broadcast_progress(job)


@router.post("/dub", response_model=DubResponse)
async def create_dubbing_job(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(..., description="Video file to dub"),
    target_language: str = Form(default="ar", description="Target language code"),
    source_language: str = Form(default="auto", description="Source language code or 'auto'"),
    voice_gender: str = Form(default="female"),
    voice_age: str = Form(default="young"),
    voice_pitch: str = Form(default="medium"),
    voice_style: str = Form(default="natural"),
):
    """
    Create a new dubbing job.
    
    Upload a video file and specify the target language and voice parameters.
    The dubbing pipeline will process the video in the background.
    
    - **video**: Video file (MP4, AVI, MKV, MOV, WebM)
    - **target_language**: Target language code (e.g., 'ar', 'fr', 'de')
    - **source_language**: Source language code or 'auto' for detection
    - **voice_gender**: Gender of the voice (male/female)
    - **voice_age**: Age group (young/middle_aged/old)
    - **voice_pitch**: Pitch of the voice
    - **voice_style**: Style of speech
    """
    # Validate file extension
    ext = Path(video.filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format: {ext}. Supported: {', '.join(ALLOWED_VIDEO_EXTENSIONS)}"
        )
    
    # Validate target language
    if target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported target language: {target_language}. Supported: {list(SUPPORTED_LANGUAGES.keys())}"
        )
    
    # Create job
    job = DubbingJob(
        source_language=source_language,
        target_language=target_language,
        original_filename=video.filename,
        voice_gender=voice_gender,
        voice_age=voice_age,
        voice_pitch=voice_pitch,
        voice_style=voice_style,
    )
    
    # Save uploaded file
    upload_path = get_upload_path(video.filename, job.job_id)
    try:
        content = await video.read()
        
        # Check file size
        size_mb = len(content) / (1024 * 1024)
        if size_mb > MAX_UPLOAD_SIZE_MB:
            raise HTTPException(
                status_code=413,
                detail=f"File too large: {size_mb:.1f}MB. Max: {MAX_UPLOAD_SIZE_MB}MB"
            )
        
        with open(upload_path, "wb") as f:
            f.write(content)
        
        job.input_path = upload_path
        logger.info(f"📁 Saved upload: {video.filename} ({size_mb:.1f}MB) → job {job.job_id}")
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save upload: {e}")
    
    # Store job
    from api.app import jobs_store
    jobs_store[job.job_id] = job
    
    # Start background processing
    async def run_pipeline():
        try:
            orchestrator = VocalBridgeOrchestrator(job, progress_callback=_progress_callback)
            await orchestrator.run()

        except Exception as e:
            logger.error(f"Pipeline failed for job {job.job_id}: {e}")
            job.status = JobStatus.FAILED
            job.error_message = str(e)
    
    background_tasks.add_task(run_pipeline)
    
    return DubResponse(
        job_id=job.job_id,
        status=job.status,
        message=f"Dubbing job created! Processing {video.filename} → {SUPPORTED_LANGUAGES[target_language]}",
    )


@router.post("/dub/link", response_model=DubResponse)
async def create_dubbing_job_from_link(
    background_tasks: BackgroundTasks,
    url: str = Form(..., description="Social media link to dub"),
    target_language: str = Form(default="ar", description="Target language code"),
    source_language: str = Form(default="auto", description="Source language code or 'auto'"),
    voice_gender: str = Form(default="female"),
    voice_age: str = Form(default="young"),
    voice_pitch: str = Form(default="medium"),
    voice_style: str = Form(default="natural"),
):
    """
    Create a new dubbing job from a social media link.
    """
    # 1. Synchronous Validation
    ydl_opts = {'quiet': True, 'noplaylist': True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                raise ValueError("Could not extract video info.")
            title = info.get('title', 'video')
            
            # 1. Force ext to mp4 during validation
            ext = info.get('ext', 'mp4')
            if ext == 'webm':
                ext = 'mp4'
            filename = f"{title}.{ext}"
            
            filename = f"{title}.{ext}"
            # Ensure filename is safe (optional, but good practice)
            filename = "".join([c for c in filename if c.isalpha() or c.isdigit() or c==' ' or c=='.']).rstrip()
            if not filename:
                filename = "video.mp4"
    except Exception as e:
        logger.error(f"Invalid URL or unsupported platform: {url} - {e}")
        raise HTTPException(status_code=400, detail=f"Invalid URL or unsupported platform: {e}")

    # Validate target language
    if target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported target language: {target_language}. Supported: {list(SUPPORTED_LANGUAGES.keys())}"
        )
    
    # Create job
    job = DubbingJob(
        source_language=source_language,
        target_language=target_language,
        original_filename=filename,
        voice_gender=voice_gender,
        voice_age=voice_age,
        voice_pitch=voice_pitch,
        voice_style=voice_style,
    )
    
    # Store job
    from api.app import jobs_store
    jobs_store[job.job_id] = job
    
    # Start background processing
    async def run_pipeline():
        try:
            # Download the video
            job.current_step = "extract_audio" # Reusing first pipeline step for UI progress
            upload_path = get_upload_path(filename, job.job_id)
            
            # ydl config for downloading
            download_opts = {
                'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
                'outtmpl': upload_path,
                'quiet': True,
                'noplaylist': True,
                'merge_output_format': 'mp4',  # ← ADD THIS
            }
            # Run in thread to avoid blocking event loop
            def download_video():
                with yt_dlp.YoutubeDL(download_opts) as ydl:
                    ydl.download([url])
            
            await asyncio.to_thread(download_video)
            job.input_path = upload_path
            
            orchestrator = VocalBridgeOrchestrator(job, progress_callback=_progress_callback)
            await orchestrator.run()

        except Exception as e:
            logger.error(f"Pipeline failed for job {job.job_id}: {e}")
            job.status = JobStatus.FAILED
            job.error_message = f"Download or extraction failed: {e}"
            await _progress_callback(job)
    
    background_tasks.add_task(run_pipeline)
    
    return DubResponse(
        job_id=job.job_id,
        status=job.status,
        message=f"Dubbing job created! Downloading and processing link → {SUPPORTED_LANGUAGES[target_language]}",
    )


@router.get("/dub/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    """
    Get the status of a dubbing job.
    
    Returns current progress, pipeline step status, and any results.
    """
    from api.app import jobs_store
    
    job = jobs_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    
    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        overall_progress=job.overall_progress,
        current_step=job.current_step,
        steps=job.steps,
        transcribed_text=job.transcribed_text,
        translated_text=job.translated_text,
        error_message=job.error_message,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


@router.get("/dub/{job_id}/download")
async def download_dubbed_video(job_id: str):
    """
    Download the dubbed video for a completed job.
    
    Returns the video file with dubbed audio.
    """
    from api.app import jobs_store
    
    job = jobs_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"Job is not completed yet. Current status: {job.status}"
        )
    
    if not job.output_path or not Path(job.output_path).exists():
        raise HTTPException(status_code=404, detail="Output file not found")
    
    return FileResponse(
        job.output_path,
        media_type="video/mp4",
        filename=f"dubbed_{job.original_filename}",
    )


@router.get("/dub", response_model=list[JobStatusResponse])
async def list_jobs():
    """List all dubbing jobs with their current status."""
    from api.app import jobs_store
    
    return [
        JobStatusResponse(
            job_id=job.job_id,
            status=job.status,
            overall_progress=job.overall_progress,
            current_step=job.current_step,
            steps=job.steps,
            transcribed_text=job.transcribed_text,
            translated_text=job.translated_text,
            error_message=job.error_message,
            created_at=job.created_at,
            completed_at=job.completed_at,
        )
        for job in jobs_store.values()
    ]
