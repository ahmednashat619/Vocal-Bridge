"""
Test suite for the AI Dubbing System pipeline and API.
"""
import pytest
from pathlib import Path
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import (
    SUPPORTED_LANGUAGES, LANGUAGE_MODELS,
    ALLOWED_VIDEO_EXTENSIONS, UPLOAD_DIR, OUTPUT_DIR, TEMP_DIR,
)
from models.schemas import (
    DubbingJob, JobStatus, PipelineStep, DubRequest,
    DubResponse, HealthResponse, ProgressUpdate,
)
from utils.audio_utils import split_text_into_chunks
from utils.video_utils import format_duration
from utils.file_manager import get_safe_filename, create_job_directories, cleanup_job_temp


class TestConfig:
    """Test configuration values."""
    
    def test_supported_languages_not_empty(self):
        assert len(SUPPORTED_LANGUAGES) > 0
    
    def test_all_language_models_have_valid_keys(self):
        for key in LANGUAGE_MODELS:
            parts = key.split("-")
            assert len(parts) == 2, f"Invalid key: {key}"
            assert parts[0] in SUPPORTED_LANGUAGES, f"Source lang '{parts[0]}' not in supported"
            assert parts[1] in SUPPORTED_LANGUAGES, f"Target lang '{parts[1]}' not in supported"
    
    
    def test_allowed_extensions(self):
        assert ".mp4" in ALLOWED_VIDEO_EXTENSIONS
        assert ".avi" in ALLOWED_VIDEO_EXTENSIONS
        assert ".txt" not in ALLOWED_VIDEO_EXTENSIONS
    
    def test_directories_exist(self):
        assert UPLOAD_DIR.exists()
        assert OUTPUT_DIR.exists()
        assert TEMP_DIR.exists()


class TestSchemas:
    """Test Pydantic schemas."""
    
    def test_create_dubbing_job(self):
        job = DubbingJob()
        assert job.status == JobStatus.PENDING
        assert len(job.job_id) == 8
        assert len(job.steps) == 4
        assert job.overall_progress == 0.0
    
    def test_job_with_custom_values(self):
        job = DubbingJob(
            source_language="en",
            target_language="fr",
            original_filename="test.mp4",
        )
        assert job.source_language == "en"
        assert job.target_language == "fr"
        assert job.original_filename == "test.mp4"
    
    def test_pipeline_step(self):
        step = PipelineStep(name="extract_audio")
        assert step.status == "pending"
        assert step.progress == 0.0
    
    def test_dub_request(self):
        req = DubRequest(target_language="ar")
        assert req.target_language == "ar"
        assert req.source_language == "auto"
    
    def test_dub_response(self):
        resp = DubResponse(
            job_id="abc123",
            status=JobStatus.PENDING,
            message="Job created",
        )
        assert resp.job_id == "abc123"
    
    def test_health_response(self):
        health = HealthResponse()
        assert health.status == "healthy"
        assert health.version == "2.0.0"
    
    def test_progress_update(self):
        update = ProgressUpdate(
            job_id="test",
            status=JobStatus.TRANSCRIBING,
            overall_progress=30.0,
            current_step="transcribe",
            step_progress=50.0,
            message="Transcribing...",
            steps=[],
        )
        assert update.overall_progress == 30.0


class TestAudioUtils:
    """Test audio utility functions."""
    
    def test_split_short_text(self):
        chunks = split_text_into_chunks("Hello world", 200)
        assert len(chunks) == 1
        assert chunks[0] == "Hello world"
    
    def test_split_long_text(self):
        text = "This is sentence one. This is sentence two. This is sentence three. " * 5
        chunks = split_text_into_chunks(text, 100)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= 100 or len(chunk.split()) <= 2  # Allow single long words
    
    def test_split_empty_text(self):
        chunks = split_text_into_chunks("", 200)
        assert len(chunks) == 1
        assert chunks[0] == ""


class TestVideoUtils:
    """Test video utility functions."""
    
    def test_format_duration_seconds(self):
        assert format_duration(30) == "30s"
        assert format_duration(0) == "0s"
    
    def test_format_duration_minutes(self):
        assert format_duration(90) == "1m 30s"
        assert format_duration(600) == "10m 0s"
    
    def test_format_duration_hours(self):
        assert format_duration(3661) == "1h 1m"


class TestFileManager:
    """Test file management utilities."""
    
    def test_safe_filename(self):
        assert get_safe_filename("test.mp4") == "test.mp4"
        assert get_safe_filename("../../etc/passwd") == "passwd"
        assert get_safe_filename("my video (1).mp4") == "myvideo1.mp4"
    
    def test_safe_filename_empty(self):
        assert get_safe_filename("") == "unnamed_video.mp4"
        assert get_safe_filename("///") == "unnamed_video.mp4"
    
    def test_create_job_directories(self):
        paths = create_job_directories("test_job")
        assert "temp_dir" in paths
        assert "extracted_audio" in paths
        assert "dubbed_audio" in paths
        assert "output_video" in paths
        # Cleanup
        cleanup_job_temp("test_job")


class TestSubtitle:
    """Test subtitle/muxing utility."""
    
    def test_subtitle_success(self, monkeypatch):
        import subprocess
        from pipeline.subtitle import subtitle
        
        called_cmd = []
        
        class MockCompletedProcess:
            returncode = 0
            stdout = "success"
            stderr = ""
            
        def mock_run(cmd, *args, **kwargs):
            nonlocal called_cmd
            called_cmd = cmd
            return MockCompletedProcess()
            
        monkeypatch.setattr(subprocess, "run", mock_run)
        
        res = subtitle(
            video_path="input.mp4",
            audio_path="input.wav",
            srt_path="input.srt",
            output_path="output.mp4",
            burn_subs=False
        )
        
        assert res["output_path"] == "output.mp4"
        assert "input.mp4" in called_cmd
        assert "input.wav" in called_cmd
        assert "output.mp4" in called_cmd
        assert "-c:v" in called_cmd
        assert "copy" in called_cmd
        
    def test_subtitle_failure(self, monkeypatch):
        import subprocess
        from pipeline.subtitle import subtitle
        
        class MockCompletedProcess:
            returncode = 1
            stdout = ""
            stderr = "ffmpeg error"
            
        def mock_run(cmd, *args, **kwargs):
            return MockCompletedProcess()
            
        monkeypatch.setattr(subprocess, "run", mock_run)
        
        with pytest.raises(RuntimeError) as exc_info:
            subtitle(
                video_path="input.mp4",
                audio_path="input.wav",
                srt_path="input.srt",
                output_path="output.mp4",
                burn_subs=False
            )
        assert "FFmpeg muxing failed" in str(exc_info.value)


class TestAPIIntegration:
    """Test API endpoints (requires running server)."""
    
    @pytest.mark.asyncio
    async def test_health_endpoint(self):
        """Test health endpoint returns valid response."""
        from httpx import AsyncClient, ASGITransport
        from api.app import app
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "healthy"
            assert "version" in data
    
    @pytest.mark.asyncio
    async def test_languages_endpoint(self):
        """Test languages endpoint returns valid list."""
        from httpx import AsyncClient, ASGITransport
        from api.app import app
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/languages")
            assert response.status_code == 200
            data = response.json()
            assert len(data) > 0
            assert any(lang["code"] == "ar" for lang in data)

    @pytest.mark.asyncio
    async def test_dub_link_success(self, monkeypatch):
        """Test submitting a valid link successfully."""
        from httpx import AsyncClient, ASGITransport
        from api.app import app
        import yt_dlp
        
        # Mock yt_dlp.YoutubeDL
        class MockYoutubeDL:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def extract_info(self, url, download=False):
                return {"title": "test_video", "ext": "mp4"}
            def download(self, urls):
                pass

        monkeypatch.setattr(yt_dlp, "YoutubeDL", MockYoutubeDL)
        
        # Mock the VocalBridgeOrchestrator to avoid running the real AI pipeline
        class MockOrchestrator:
            def __init__(self, job, progress_callback):
                self.job = job
                self.progress_callback = progress_callback
            async def run(self):
                self.job.status = JobStatus.COMPLETED
                
        monkeypatch.setattr("api.routes.dubbing.VocalBridgeOrchestrator", MockOrchestrator)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/dub/link",
                data={"url": "https://youtube.com/watch?v=valid", "target_language": "ar"}
            )
            assert response.status_code == 200
            data = response.json()
            assert "job_id" in data
            assert data["status"] == "pending"

    @pytest.mark.asyncio
    async def test_dub_link_invalid_url(self, monkeypatch):
        """Test submitting an invalid link returns 400."""
        from httpx import AsyncClient, ASGITransport
        from api.app import app
        import yt_dlp
        
        class MockYoutubeDL:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def extract_info(self, url, download=False):
                raise Exception("Invalid URL format")

        monkeypatch.setattr(yt_dlp, "YoutubeDL", MockYoutubeDL)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/dub/link",
                data={"url": "https://youtube.com/watch?v=invalid", "target_language": "ar"}
            )
            assert response.status_code == 400
            data = response.json()
            assert "Invalid URL" in data["detail"]

    @pytest.mark.asyncio
    async def test_dub_link_download_failure(self, monkeypatch):
        """Test download failure updates job status to failed."""
        from httpx import AsyncClient, ASGITransport
        from api.app import app
        import yt_dlp
        import asyncio
        
        class MockYoutubeDL:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def extract_info(self, url, download=False):
                return {"title": "test_video", "ext": "mp4"}
            def download(self, urls):
                raise Exception("Download failed")

        monkeypatch.setattr(yt_dlp, "YoutubeDL", MockYoutubeDL)
        
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/dub/link",
                data={"url": "https://youtube.com/watch?v=fail", "target_language": "ar"}
            )
            assert response.status_code == 200
            job_id = response.json()["job_id"]
            
            # Wait a bit for background task to fail
            await asyncio.sleep(0.5)
            
            # Check status
            status_response = await client.get(f"/api/dub/{job_id}")
            assert status_response.status_code == 200
            assert status_response.json()["status"] == "failed"
            assert "Download or extraction failed" in status_response.json()["error_message"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
