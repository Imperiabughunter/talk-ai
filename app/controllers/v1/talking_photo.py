"""
Talking Photo controller — generates a realistic talking-head video from a
single portrait image and a text script.

Flow:
  1. Upload image (JPG/JPEG/PNG/WebP).
  2. POST /talking-photo/generate with image + script + voice + quality.
  3. Backend:
       a. Generates TTS audio from the script using the project's voice pipeline.
       b. Tries D-ID API first (if configured) for lip-sync & facial animation.
       c. Falls back to open-source talking-head models (SadTalker → Wav2Lip →
          LivePortrait) if D-ID is unavailable or fails.
  4. Poll /talking-photo/status/{task_id} for progress.
  5. Download via /talking-photo/download/{task_id}.

Duration control:
  The ``target_duration`` parameter (seconds) is honoured by trimming or
  padding the final video.  The script's natural TTS length takes precedence;
  ``target_duration`` acts as a *cap* when the TTS audio is shorter than the
  requested length, or trims the video to that length when the audio is longer.
"""

import math
import os
import subprocess
import tempfile
from typing import Optional

import requests
from fastapi import BackgroundTasks, Path, Request, UploadFile
from fastapi.params import File, Form
from fastapi.responses import FileResponse
from loguru import logger

from app.config import config
from app.controllers import base
from app.controllers.manager.base_manager import TaskQueueFullError
from app.controllers.manager.memory_manager import InMemoryTaskManager
from app.controllers.manager.redis_manager import RedisTaskManager
from app.controllers.v1.base import new_router
from app.models.exception import HttpException
from app.models.schema import (
    BaseResponse,
    TalkingPhotoRequest,
    TalkingPhotoResponse,
    TalkingPhotoStatusResponse,
    VideoMaterialUploadResponse,
)
from app.services import state as sm
from app.services import voice as voice_service
from app.services.d_id import d_id_service
from app.services.open_source_talking_head import generate_talking_head
from app.utils import file_security, utils

router = new_router()

_enable_redis = config.app.get("enable_redis", False)
_redis_host = config.app.get("redis_host", "localhost")
_redis_port = config.app.get("redis_port", 6379)
_redis_db = config.app.get("redis_db", 0)
_redis_password = config.app.get("redis_password", None)
_max_concurrent_tasks = config.app.get("max_concurrent_tasks", 5)
_max_queued_tasks = config.app.get("max_queued_tasks", 100)

redis_url = f"redis://:{_redis_password}@{_redis_host}:{_redis_port}/{_redis_db}"
if _enable_redis:
    task_manager = RedisTaskManager(
        max_concurrent_tasks=_max_concurrent_tasks,
        redis_url=redis_url,
        max_queued_tasks=_max_queued_tasks,
    )
else:
    task_manager = InMemoryTaskManager(
        max_concurrent_tasks=_max_concurrent_tasks,
        max_queued_tasks=_max_queued_tasks,
    )

# Supported talking-photo voices (superset of project TTS voices).
# D-ID format voices are prefixed "did:" and routed to D-ID's ElevenLabs
# integration.  All other prefixes go through the project's voice pipeline.
_BUILTIN_TALKING_PHOTO_VOICES = [
    # Edge TTS (free, no key required) — good quality, many languages
    {"id": "en-US-JennyNeural-Female",  "name": "Jenny (EN, Female)",   "engine": "edge"},
    {"id": "en-US-GuyNeural-Male",      "name": "Guy (EN, Male)",        "engine": "edge"},
    {"id": "en-GB-SoniaNeural-Female",  "name": "Sonia (EN-GB, Female)", "engine": "edge"},
    {"id": "en-AU-NatashaNeural-Female","name": "Natasha (EN-AU, Female)","engine": "edge"},
    {"id": "zh-CN-XiaoxiaoNeural-Female","name": "晓晓 (ZH, Female)",    "engine": "edge"},
    {"id": "zh-CN-YunxiNeural-Male",    "name": "云希 (ZH, Male)",       "engine": "edge"},
    {"id": "es-ES-ElviraNeural-Female", "name": "Elvira (ES, Female)",   "engine": "edge"},
    {"id": "fr-FR-DeniseNeural-Female", "name": "Denise (FR, Female)",   "engine": "edge"},
    {"id": "de-DE-KatjaNeural-Female",  "name": "Katja (DE, Female)",    "engine": "edge"},
    {"id": "ja-JP-NanamiNeural-Female", "name": "七海 (JA, Female)",     "engine": "edge"},
    {"id": "ko-KR-SunHiNeural-Female",  "name": "선히 (KO, Female)",     "engine": "edge"},
    # Open-source (local, no API key) — added when enabled in config
    {"id": "coqui:en-Female",  "name": "Coqui EN Female (open-source)",  "engine": "coqui"},
    {"id": "coqui:en-Male",    "name": "Coqui EN Male (open-source)",    "engine": "coqui"},
    {"id": "bark:default-Female","name": "Bark Default Female (open-source)","engine": "bark"},
]


def _sanitize_upload_filename(filename: str, request_id: str) -> str:
    normalized_name = (filename or "").replace("\\", "/").split("/")[-1].strip()
    if not normalized_name or normalized_name in {".", ".."}:
        raise HttpException(
            task_id=request_id,
            status_code=400,
            message=f"{request_id}: invalid filename",
        )
    return normalized_name


def _get_video_duration(video_path: str) -> float:
    """Return duration of a video file in seconds using ffprobe."""
    ffmpeg_bin = utils.get_ffmpeg_binary()
    ffprobe_bin = ffmpeg_bin.replace("ffmpeg", "ffprobe")
    try:
        result = subprocess.run(
            [
                ffprobe_bin, "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                video_path,
            ],
            capture_output=True, text=True, check=False, timeout=30,
        )
        return float(result.stdout.strip())
    except Exception:
        return 0.0


def _trim_or_pad_video(
    input_path: str,
    output_path: str,
    target_duration: float,
) -> str:
    """Trim or pad a video to exactly ``target_duration`` seconds.

    Returns ``output_path`` on success, otherwise ``input_path`` (no-op).
    """
    current_duration = _get_video_duration(input_path)
    if current_duration <= 0 or abs(current_duration - target_duration) < 0.1:
        return input_path

    ffmpeg_bin = utils.get_ffmpeg_binary()
    if current_duration > target_duration:
        # Trim
        cmd = [
            ffmpeg_bin, "-y", "-i", input_path,
            "-t", f"{target_duration:.3f}",
            "-c", "copy", output_path,
        ]
    else:
        # Pad with last frame + silent audio
        cmd = [
            ffmpeg_bin, "-y",
            "-i", input_path,
            "-vf", f"tpad=stop_mode=clone:stop_duration={target_duration - current_duration:.3f}",
            "-af", f"apad=pad_dur={target_duration - current_duration:.3f}",
            "-t", f"{target_duration:.3f}",
            output_path,
        ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
        if result.returncode == 0 and os.path.exists(output_path):
            return output_path
        logger.warning(f"Duration adjustment failed: {result.stderr}")
    except Exception as e:
        logger.warning(f"Duration adjustment exception: {e}")
    return input_path


def _generate_tts_audio(
    task_id: str,
    script: str,
    voice_name: str,
    voice_rate: float = 1.0,
) -> Optional[str]:
    """Generate TTS audio for the script and return the audio file path."""
    task_dir = utils.task_dir(task_id, create=True)
    audio_file = os.path.join(task_dir, "tts_audio.mp3")

    # Use the project's voice pipeline (Edge TTS / SiliconFlow / Gemini /
    # ElevenLabs / Coqui / Bark — all handled transparently).
    sub_maker = voice_service.tts(
        text=script,
        voice_name=voice_service.parse_voice_name(voice_name),
        voice_rate=voice_rate,
        voice_file=audio_file,
    )
    if sub_maker is None:
        logger.error(f"TTS failed for voice '{voice_name}'")
        return None

    if not os.path.exists(audio_file) or os.path.getsize(audio_file) == 0:
        logger.error(f"TTS output file missing or empty: {audio_file}")
        return None

    return audio_file


def generate_talking_photo_task(
    task_id: str,
    image_path: str,
    script: str,
    voice_name: str = "en-US-JennyNeural-Female",
    voice_rate: float = 1.0,
    video_quality: str = "720p",
    presenter_id: str = "",
    target_duration: float = 0.0,
):
    """Background task to generate a realistic talking-head video.

    Steps:
      1. Generate TTS audio from script via the project's voice pipeline.
      2. Call D-ID API for photorealistic lip-sync animation (if configured).
      3. Fall back to open-source talking-head models on D-ID failure.
      4. Optionally trim / pad the result to ``target_duration``.
    """
    try:
        sm.state.update_task(task_id, progress=5, status="generating_audio")

        # ── Step 1: Generate TTS audio ────────────────────────────────────
        audio_file = _generate_tts_audio(task_id, script, voice_name, voice_rate)
        if not audio_file:
            sm.state.update_task(task_id, progress=0, status="error",
                                 error="Failed to generate speech audio")
            return

        sm.state.update_task(task_id, progress=20, status="uploading_image")

        task_dir = utils.task_dir(task_id, create=True)
        video_path = os.path.join(task_dir, "talking_photo.mp4")

        # ── Step 2 (primary): D-ID API ────────────────────────────────────
        used_d_id = False
        if d_id_service.api_key:
            try:
                sm.state.update_task(task_id, progress=30, status="uploading_image")

                # Upload image if no presenter_id cached
                effective_presenter_id = presenter_id
                if not effective_presenter_id:
                    effective_presenter_id = d_id_service.upload_image(image_path)
                    logger.info(f"Uploaded image, presenter ID: {effective_presenter_id}")

                sm.state.update_task(task_id, progress=40, status="creating_talk")

                # D-ID voices: pass raw voice_name; if it looks like an
                # edge/coqui/bark voice, swap to D-ID's default voice since
                # D-ID can't use those provider voices.
                did_voice_id = voice_name
                if any(voice_name.startswith(p) for p in
                       ("coqui:", "bark:", "siliconflow:", "gemini:", "mimo:",
                        "chatterbox:", "elevenlabs:")):
                    did_voice_id = d_id_service.voice_id or ""

                talk_id = d_id_service.create_talk(
                    script=script,
                    voice_id=did_voice_id,
                    presenter_id=effective_presenter_id,
                    video_quality=video_quality,
                )
                logger.info(f"D-ID talk created: {talk_id}")

                sm.state.update_task(task_id, progress=50, status="processing_talk",
                                     extra={"talk_id": talk_id})

                result_url = d_id_service.wait_for_talk_completion(talk_id)
                logger.info(f"D-ID talk completed: {result_url}")

                sm.state.update_task(task_id, progress=80, status="downloading_video")

                response = requests.get(result_url, stream=True, timeout=300)
                response.raise_for_status()
                with open(video_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)

                used_d_id = True
                logger.success(f"D-ID video downloaded to: {video_path}")

            except Exception as e:
                logger.warning(f"D-ID failed, falling back to open-source: {e}")

        # ── Step 3 (fallback): Open-source talking head ───────────────────
        if not used_d_id:
            sm.state.update_task(task_id, progress=40, status="processing_open_source")
            result = generate_talking_head(image_path, audio_file, video_path)
            if not result or not os.path.exists(video_path):
                sm.state.update_task(
                    task_id, progress=0, status="error",
                    error=(
                        "Talking head generation failed. D-ID API key is not configured "
                        "and no open-source model (SadTalker, Wav2Lip, LivePortrait) is "
                        "enabled. Set d_id.api_key in config.toml, or enable and download "
                        "one of the open-source models."
                    )
                )
                return

        # ── Step 4: Duration adjustment ───────────────────────────────────
        if target_duration > 0:
            sm.state.update_task(task_id, progress=90, status="adjusting_duration")
            trimmed_path = os.path.join(task_dir, "talking_photo_trimmed.mp4")
            final_path = _trim_or_pad_video(video_path, trimmed_path, target_duration)
            if final_path != video_path and os.path.exists(final_path):
                # Rename so the result is always "talking_photo.mp4"
                os.replace(final_path, video_path)

        sm.state.update_task(
            task_id,
            progress=100,
            status="done",
            videos=["talking_photo.mp4"],
        )
        logger.success(f"Talking photo task {task_id} completed")

    except Exception as e:
        logger.error(f"Talking photo task {task_id} failed: {e}")
        sm.state.update_task(task_id, progress=0, status="error", error=str(e))
        raise


# ─────────────────────────────── Routes ──────────────────────────────────────

@router.get(
    "/talking-photo/voices",
    summary="Get available voices for talking photo",
)
async def get_talking_photo_voices():
    """Return all voices usable for talking-photo generation.

    Includes Edge TTS (always available), and optional open-source voices
    (Coqui, Bark) when they are enabled in config.
    """
    voices = list(_BUILTIN_TALKING_PHOTO_VOICES)

    # Add ElevenLabs voices if API key is configured
    elevenlabs_key = config.elevenlabs.get("api_key", "")
    if elevenlabs_key:
        el_voices = voice_service.get_elevenlabs_voices(elevenlabs_key)
        for v in el_voices:
            parts = v.split(":")
            name = parts[2] if len(parts) >= 3 else parts[-1]
            voices.append({"id": v, "name": f"{name} (ElevenLabs)", "engine": "elevenlabs"})

    # Add SiliconFlow voices if configured
    sf_key = config.siliconflow.get("api_key", "")
    if sf_key:
        for v in voice_service.get_siliconflow_voices():
            parts = v.split(":")
            voice_label = parts[2] if len(parts) >= 3 else v
            voices.append({"id": v, "name": f"{voice_label} (SiliconFlow)", "engine": "siliconflow"})

    return utils.get_response(200, {"voices": voices})


@router.post(
    "/talking-photo/upload-image",
    response_model=VideoMaterialUploadResponse,
    summary="Upload an image for talking photo",
)
async def upload_talking_photo_image(
    request: Request,
    file: UploadFile = File(...),
):
    request_id = base.get_task_id(request)
    safe_filename = _sanitize_upload_filename(file.filename, request_id)

    allowed_extensions = (".jpg", ".jpeg", ".png", ".webp")
    if not safe_filename.lower().endswith(allowed_extensions):
        raise HttpException(
            "",
            status_code=400,
            message=f"{request_id}: Only {', '.join(allowed_extensions)} files are allowed",
        )

    local_images_dir = utils.storage_dir("talking_photos", create=True)
    save_path = os.path.join(local_images_dir, safe_filename)

    with open(save_path, "wb+") as buffer:
        file.file.seek(0)
        buffer.write(file.file.read())

    logger.info(f"Uploaded talking photo image: {save_path}")
    return utils.get_response(200, {"file": safe_filename})


@router.post(
    "/talking-photo/generate",
    response_model=TalkingPhotoResponse,
    summary="Generate a talking photo video",
)
async def generate_talking_photo(
    background_tasks: BackgroundTasks,
    request: Request,
    script: str = Form(..., description="Text script to be spoken"),
    voice_name: str = Form("en-US-JennyNeural-Female", description="Voice name"),
    voice_rate: float = Form(1.0, description="Speech rate (0.5–2.0)"),
    video_quality: str = Form("720p", description="Video quality: 720p or 1080p"),
    target_duration: float = Form(
        0.0,
        description="Target video duration in seconds (0 = use natural TTS length)",
    ),
    presenter_id: str = Form("", description="D-ID presenter ID (optional)"),
    image_file: Optional[UploadFile] = File(None, description="Portrait image"),
    image_name: Optional[str] = Form(None, description="Previously uploaded image filename"),
):
    """Generate a talking-head video from an image and text script.

    Either ``image_file`` (direct upload) or ``image_name`` (previously
    uploaded file) must be provided.  The ``target_duration`` field controls
    the final video length; set to 0 to use the natural TTS audio length.
    """
    request_id = base.get_task_id(request)
    task_id = utils.get_uuid()

    if video_quality not in ("720p", "1080p"):
        raise HttpException(
            task_id=task_id,
            status_code=400,
            message=f"{request_id}: video_quality must be '720p' or '1080p'",
        )
    if not script.strip():
        raise HttpException(
            task_id=task_id,
            status_code=400,
            message=f"{request_id}: script must not be empty",
        )

    try:
        # Resolve image path
        if image_file and image_file.filename:
            safe_filename = _sanitize_upload_filename(image_file.filename, request_id)
            local_images_dir = utils.storage_dir("talking_photos", create=True)
            save_path = os.path.join(local_images_dir, safe_filename)
            with open(save_path, "wb+") as buffer:
                image_file.file.seek(0)
                buffer.write(image_file.file.read())
        elif image_name:
            local_images_dir = utils.storage_dir("talking_photos", create=True)
            save_path = file_security.resolve_path_within_directory(
                local_images_dir, image_name
            )
            if not os.path.isfile(save_path):
                raise ValueError(f"Image file not found: {image_name}")
        else:
            raise ValueError("Either image_file or image_name must be provided")

        # Initialise task state
        sm.state.update_task(
            task_id,
            task_id=task_id,
            request_id=request_id,
            status="created",
            progress=0,
            params={
                "script": script,
                "voice_name": voice_name,
                "voice_rate": voice_rate,
                "video_quality": video_quality,
                "target_duration": target_duration,
                "presenter_id": presenter_id,
                "image_path": save_path,
            },
        )

        task_manager.add_task(
            generate_talking_photo_task,
            task_id=task_id,
            image_path=save_path,
            script=script,
            voice_name=voice_name,
            voice_rate=voice_rate,
            video_quality=video_quality,
            presenter_id=presenter_id,
            target_duration=target_duration,
        )

        logger.success(f"Talking photo task created: {task_id}")
        return utils.get_response(200, {"task_id": task_id, "status": "created"})

    except TaskQueueFullError as e:
        sm.state.delete_task(task_id)
        raise HttpException(task_id=task_id, status_code=429,
                            message=f"{request_id}: {str(e)}")
    except ValueError as e:
        raise HttpException(task_id=task_id, status_code=400,
                            message=f"{request_id}: {str(e)}")
    except Exception as e:
        logger.error(f"Failed to create talking photo task: {e}")
        raise HttpException(task_id=task_id, status_code=500,
                            message=f"{request_id}: {str(e)}")


@router.get(
    "/talking-photo/status/{task_id}",
    response_model=TalkingPhotoStatusResponse,
    summary="Get talking photo generation status",
)
async def get_talking_photo_status(
    request: Request,
    task_id: str = Path(..., description="Task ID"),
):
    request_id = base.get_task_id(request)
    task = sm.state.get_task(task_id)

    if not task:
        raise HttpException(
            task_id=task_id,
            status_code=404,
            message=f"{request_id}: task not found",
        )

    return utils.get_response(
        200,
        {
            "task_id": task_id,
            "status": task.get("status", "unknown"),
            "progress": task.get("progress", 0),
            "error": task.get("error"),
            "videos": task.get("videos", []),
        },
    )


@router.get(
    "/talking-photo/download/{task_id}",
    summary="Download the generated talking photo video",
)
async def download_talking_photo(
    request: Request,
    task_id: str = Path(..., description="Task ID"),
):
    request_id = base.get_task_id(request)
    task = sm.state.get_task(task_id)

    if not task:
        raise HttpException(task_id=task_id, status_code=404,
                            message=f"{request_id}: task not found")

    videos = task.get("videos", [])
    if not videos:
        raise HttpException(task_id=task_id, status_code=404,
                            message=f"{request_id}: no video found for task")

    video_filename = videos[0]
    task_dir = utils.task_dir(task_id)
    video_path = os.path.join(task_dir, video_filename)

    if not os.path.isfile(video_path):
        raise HttpException(task_id=task_id, status_code=404,
                            message=f"{request_id}: video file not found")

    return FileResponse(
        path=video_path,
        filename="talking_photo.mp4",
        media_type="video/mp4",
    )
