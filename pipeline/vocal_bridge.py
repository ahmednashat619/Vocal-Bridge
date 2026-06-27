"""
Vocal Bridge — 9-Stage Pipeline Orchestrator

Chains all stages into a single pipeline with automatic caching and
resume.  Every stage can also run independently.

Stages:
 1. Download    – fetch / ingest video, extract audio
 2. Transcribe  – speech → SRT subtitles
 3. Thumbnails  – extract key frames
 4. Describe    – structured video summary
 5. Translate   – SRT translation with word budgets
 6. Re-segment  – merge fragments, split long cues
 7. Speak       – per-subtitle TTS with voice cloning
 8. Assemble    – build timeline with tempo/loudness/mixing
 9. Subtitle    – burn subs + mux audio → final video
"""
import asyncio
from datetime import datetime
from typing import Callable, Optional
import shutil
from models.schemas import DubbingJob, JobStatus
from pipeline.cache import stage_is_cached, load_cached, save_cache
from utils.file_manager import create_job_directories, cleanup_job_temp
from utils.logger import pipeline_logger as logger
from config import TEMP_DIR, OUTPUT_DIR

STAGE_NAMES = [
    "extract_audio",
    "speech_recognition",
    "translate",
    "voice_generation",
]

STAGE_STATUS_MAP = {
    0: JobStatus.EXTRACTING_AUDIO,
    1: JobStatus.TRANSCRIBING,
    2: JobStatus.TRANSLATING,
    3: JobStatus.GENERATING_VOICE,
}


class VocalBridgeOrchestrator:
    """
    Orchestrates the simplified 4-stage Vocal Bridge pipeline.
    """

    def __init__(self, job: DubbingJob, progress_callback: Optional[Callable] = None):
        self.job = job
        self.progress_callback = progress_callback
        self.paths = create_job_directories(job.job_id)
        self._num_stages = len(STAGE_NAMES)

    # ── Progress Helpers ─────────────────────────────────────
    async def _update_progress(self, step_idx: int, progress: float, message: str):
        step = self.job.steps[step_idx]
        step.progress = progress
        step.message = message

        pct_per_stage = 100 / self._num_stages
        base = step_idx * pct_per_stage
        self.job.overall_progress = min(base + (progress / 100) * pct_per_stage, 100)
        self.job.current_step = step.name

        if self.progress_callback:
            await self.progress_callback(self.job)

    async def _run_stage(self, idx: int, name: str, func, *args, **kwargs):
        """Run a single stage with progress tracking."""
        step = self.job.steps[idx]

        step.status = "running"
        step.started_at = datetime.utcnow()
        self.job.status = STAGE_STATUS_MAP.get(idx, JobStatus.PENDING)
        await self._update_progress(idx, 0, f"Starting {name}…")

        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, lambda: func(*args, **kwargs))

            step.status = "completed"
            step.completed_at = datetime.utcnow()
            await self._update_progress(idx, 100, f"{name} ✅")

            return result

        except Exception as e:
            step.status = "failed"
            step.message = str(e)
            raise

    # ── Full Pipeline ────────────────────────────────────────
    async def run(self) -> DubbingJob:
        """Execute the 4-stage pipeline."""
        job = self.job
        jid = job.job_id
        logger.info(f"🚀 Vocal Bridge pipeline starting — job {jid}")
        logger.info(f"  {job.source_language} → {job.target_language}")
        job.started_at = datetime.utcnow()

        from pathlib import Path
        from config import TEMP_DIR, OUTPUT_DIR

        job_dir = str(TEMP_DIR / jid)

        try:
            # ── 1. Extract Audio ──
            from pipeline.download import download
            dl = await self._run_stage(
                0, "extract_audio", download,
                job.input_path, job_dir,
            )
            video_path = dl["video_path"]
            audio_path = dl["audio_path"]
            duration = dl["duration"]

            # ── 2. Speech Recognition ──
            from pipeline.transcribe import transcribe
            srt_out = str(Path(job_dir) / "transcript.srt")
            tr = await self._run_stage(
                1, "speech_recognition", transcribe,
                audio_path, srt_out, job.source_language,
            )
            
            srt_path = tr["srt_path"]
            detected_lang = tr["language"]
            job.transcribed_text = tr.get("full_text")
            if job.source_language == "auto":
                job.source_language = detected_lang

            # ── 3. Translate (and Diacritize) ──
            def translate_and_diacritize():
                from pipeline.translate_srt import translate_srt
                translated_srt = str(Path(job_dir) / "translated.srt")
                res = translate_srt(
                    srt_path, translated_srt,
                    job.source_language, job.target_language
                )
                current_srt = translated_srt

                # Remerge the translated output
                from pipeline.remerge import remerge_srt
                remerged_translated_srt = str(Path(job_dir) / "remerged_translated.srt")
                remerge_srt(current_srt, remerged_translated_srt, video_duration=duration)
                
                res["srt_path"] = remerged_translated_srt
                
                return res

            tl = await self._run_stage(2, "translate", translate_and_diacritize)
            job.translated_text = tl.get("full_translated_text")

            # ── 4. Voice Generation (Internal multi-step) ──
            def generate_voice_full():
                # Re-segment
                from pipeline.resegment import resegment
                reseg_srt = str(Path(job_dir) / "resegmented.srt")
                rs = resegment(tl["srt_path"], reseg_srt)

                # Speak
                from pipeline.speak import speak
                segs_dir = str(Path(job_dir) / "segments")
                # Pass voice configuration to speak
                logger.info(f"🗣️  Calling speak() — srt={rs['srt_path']}, segs_dir={segs_dir}, lang={job.target_language}")
                sp = speak(
                    rs["srt_path"], segs_dir, job.target_language, jid,
                    audio_path,
                    gender=job.voice_gender,
                    age=job.voice_age,
                    pitch=job.voice_pitch,
                    style=job.voice_style
                )
                
                
                # Assemble
                from pipeline.assemble import assemble
                assembled_wav = str(Path(job_dir) / "assembled.wav")
                asm = assemble(
                    rs["srt_path"], sp["segment_paths"],
                    assembled_wav, duration,
                    original_audio_path=audio_path, bg_volume=0.00,
                    instruct=sp.get("instruct", "male"),
                    voice_clone_prompt=sp.get("voice_clone_prompt"),
                    segment_details=sp.get("segment_details")
                )
                
                # Subtitle (Mux audio back into video)
                from pipeline.subtitle import subtitle
                output_video_path = str(OUTPUT_DIR / f"vocal_bridge_{jid}.mp4")
                sub = subtitle(
                    video_path, asm["audio_path"],
                    rs["srt_path"], output_video_path,
                    burn_subs=False,
                )
                return sub

            # ── Done ──
            ###################################################################
            sub_result = await self._run_stage(3, "voice_generation", generate_voice_full)

            if not sub_result.get("output_path"):
                raise ValueError("subtitle() produced no video output")

            job.output_path = sub_result["output_path"]
            ###################################################################

            # job.output_path = sub_result["output_path"]
            job.status = JobStatus.COMPLETED
            job.completed_at = datetime.utcnow()
            job.overall_progress = 100

            elapsed = (job.completed_at - job.started_at).total_seconds()
            logger.info(f"🎉 Vocal Bridge complete — job {jid} in {elapsed:.1f}s")

            if self.progress_callback:
                await self.progress_callback(job)

            return job

        except Exception as e:
            job.status = JobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            logger.error(f"💥 Pipeline failed — job {jid}: {e}")

            if self.progress_callback:
                await self.progress_callback(job)
            raise

        finally:
            try:
                # cleanup_job_temp(jid)
                logger.warning(f"⚠️ Temp cleanup disabled — files preserved at: {job_dir}")
            except Exception as ce:
                logger.warning(f"Cleanup failed: {ce}")

