
"""
Vocal Bridge — AI Video Dubbing System Entry Point

Starts the FastAPI server with the 9-stage Vocal Bridge pipeline,
serves the frontend UI, and handles WebSocket connections.
"""
import sys
import os
import argparse
import shutil
from pathlib import Path

# Fix Windows console encoding
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

import uvicorn
from config import HOST, PORT, DEBUG

BANNER = r"""
  ╔══════════════════════════════════════════════════════════╗
  ║                                                          ║
  ║   ██╗   ██╗ ██████╗  ██████╗ █████╗ ██╗                  ║
  ║   ██║   ██║██╔═══██╗██╔════╝██╔══██╗██║                  ║
  ║   ██║   ██║██║   ██║██║     ███████║██║                  ║
  ║   ╚██╗ ██╔╝██║   ██║██║     ██╔══██║██║                  ║
  ║    ╚████╔╝ ╚██████╔╝╚██████╗██║  ██║███████╗             ║
  ║     ╚═══╝   ╚═════╝  ╚═════╝╚═╝  ╚═╝╚══════╝             ║
  ║                                                          ║
  ║   ██████╗ ██████╗ ██╗██████╗  ██████╗ ███████╗           ║
  ║   ██╔══██╗██╔══██╗██║██╔══██╗██╔════╝ ██╔════╝           ║
  ║   ██████╔╝██████╔╝██║██║  ██║██║  ███╗█████╗             ║
  ║   ██╔══██╗██╔══██╗██║██║  ██║██║   ██║██╔══╝             ║
  ║   ██████╔╝██║  ██║██║██████╔╝╚██████╔╝███████╗           ║
  ║   ╚═════╝ ╚═╝  ╚═╝╚═╝╚═════╝  ╚═════╝ ╚══════╝           ║
  ║                                                          ║
  ║   9-Stage AI Video Dubbing Pipeline                      ║
  ║                                                          ║
  ║   Download → Transcribe → Thumbnails → Describe →        ║
  ║   Translate → Re-segment → Speak → Assemble → Subtitle   ║
  ║                                                          ║
  ╚══════════════════════════════════════════════════════════╝
"""

def main():
    """Launch the Vocal Bridge server."""
    parser = argparse.ArgumentParser(description="Vocal Bridge AI Dubbing System")
    parser.add_argument("--flush-cache", action="store_true", help="Flush only the generated TTS segment WAVs")
    args = parser.parse_args()

    if args.flush_cache:
        print("[INFO] Flushing voice generation cache (WAV segments)...")
        from config import TEMP_DIR
        flushed_any = False
        if TEMP_DIR.exists():
            for job_dir in TEMP_DIR.iterdir():
                if job_dir.is_dir():
                    segments_dir = job_dir / "segments"
                    speak_cache_dir = job_dir / "cache" / "speak"
                    
                    if segments_dir.exists():
                        shutil.rmtree(segments_dir, ignore_errors=True)
                        print(f"  Deleted: {segments_dir}")
                        flushed_any = True
                    if speak_cache_dir.exists():
                        shutil.rmtree(speak_cache_dir, ignore_errors=True)
                        print(f"  Deleted: {speak_cache_dir}")
                        flushed_any = True
                        
        if not flushed_any:
            print("  No cached WAVs found.")
        print("[INFO] Voice generation cache flushed successfully.\n")

    print(BANNER)
    print(f"  Web UI:     http://localhost:{PORT}")
    print(f"  API Docs:   http://localhost:{PORT}/docs")
    print(f"  Health:     http://localhost:{PORT}/api/health")
    print(f"  Debug Mode: {'ON' if DEBUG else 'OFF'}")
    print()

    uvicorn.run(
        "api.app:app",
        host=HOST,
        port=PORT,
        reload=DEBUG,
        log_level="info",
    )

if __name__ == "__main__":
    main()