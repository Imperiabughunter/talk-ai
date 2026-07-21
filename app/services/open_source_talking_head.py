"""
Open-source talking head service with fallback orchestration.
Supports: SadTalker, Wav2Lip, LivePortrait.
"""

import os
import subprocess
import sys
from typing import Optional
from loguru import logger
from app.config import config


def is_sadtalker_enabled() -> bool:
    return config.sadtalker.get("enabled", False)


def is_wav2lip_enabled() -> bool:
    return config.wav2lip.get("enabled", False)


def is_liveportrait_enabled() -> bool:
    return config.liveportrait.get("enabled", False)


def run_sadtalker(
    image_path: str,
    audio_path: str,
    output_path: str,
    model_path: Optional[str] = None,
    use_enhancer: bool = True,
    enhancer_model: str = "gfpgan",
) -> Optional[str]:
    """Run SadTalker to generate talking head."""
    try:
        if not model_path:
            model_path = config.sadtalker.get("model_path", "./models/SadTalker")

        if not os.path.exists(model_path):
            logger.error(f"SadTalker model path not found: {model_path}")
            return None

        # Check if SadTalker is available (simplified, adjust based on actual setup)
        # This assumes SadTalker is installed as a package or script
        cmd = [
            sys.executable, "-m", "SadTalker",
            "--driven_audio", audio_path,
            "--source_image", image_path,
            "--result_dir", os.path.dirname(output_path),
            "--enhancer", enhancer_model if use_enhancer else "none",
        ]

        logger.info(f"Running SadTalker: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        logger.info(f"SadTalker output: {result.stdout}")
        return output_path
    except Exception as e:
        logger.error(f"SadTalker failed: {e}")
        return None


def run_wav2lip(
    image_path: str,
    audio_path: str,
    output_path: str,
    model_path: Optional[str] = None,
    use_gan: bool = True,
) -> Optional[str]:
    """Run Wav2Lip for lip-sync."""
    try:
        if not model_path:
            model_path = config.wav2lip.get("model_path", "./models/Wav2Lip")

        if not os.path.exists(model_path):
            logger.error(f"Wav2Lip model path not found: {model_path}")
            return None

        model_file = os.path.join(model_path, "wav2lip_gan.pth" if use_gan else "wav2lip.pth")
        if not os.path.exists(model_file):
            logger.warning(f"Model not found at {model_file}, using generic name")
            model_file = "wav2lip.pth"

        cmd = [
            sys.executable, "inference.py",
            "--checkpoint_path", model_file,
            "--face", image_path,
            "--audio", audio_path,
            "--outfile", output_path,
        ]

        logger.info(f"Running Wav2Lip: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        logger.info(f"Wav2Lip output: {result.stdout}")
        return output_path
    except Exception as e:
        logger.error(f"Wav2Lip failed: {e}")
        return None


def run_liveportrait(
    image_path: str,
    audio_path: str,
    output_path: str,
    model_path: Optional[str] = None,
) -> Optional[str]:
    """Run LivePortrait for portrait animation."""
    try:
        if not model_path:
            model_path = config.liveportrait.get("model_path", "./models/LivePortrait")

        if not os.path.exists(model_path):
            logger.error(f"LivePortrait model path not found: {model_path}")
            return None

        # Note: Actual LivePortrait command depends on its API/script
        cmd = [
            sys.executable, "inference.py",
            "--source", image_path,
            "--audio", audio_path,
            "--output", output_path,
        ]

        logger.info(f"Running LivePortrait: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        logger.info(f"LivePortrait output: {result.stdout}")
        return output_path
    except Exception as e:
        logger.error(f"LivePortrait failed: {e}")
        return None


def generate_talking_head(
    image_path: str,
    audio_path: str,
    output_path: str,
) -> Optional[str]:
    """Generate talking head with fallback orchestration."""
    # Fallback chain
    fallbacks = []
    if is_sadtalker_enabled():
        fallbacks.append(("SadTalker", lambda: run_sadtalker(image_path, audio_path, output_path)))
    if is_wav2lip_enabled():
        fallbacks.append(("Wav2Lip", lambda: run_wav2lip(image_path, audio_path, output_path)))
    if is_liveportrait_enabled():
        fallbacks.append(("LivePortrait", lambda: run_liveportrait(image_path, audio_path, output_path)))

    for name, func in fallbacks:
        try:
            logger.info(f"Trying {name} for talking head generation")
            result = func()
            if result and os.path.exists(result):
                logger.success(f"{name} succeeded")
                return result
        except Exception as e:
            logger.error(f"{name} failed: {e}")
            continue

    if not fallbacks:
        logger.error(
            "No open-source talking head model is enabled. "
            "Set enabled = true under [sadtalker], [wav2lip], or [liveportrait] "
            "in config.toml and download the model weights before using "
            "the open-source fallback path."
        )
    else:
        logger.error(
            f"All {len(fallbacks)} configured talking head model(s) failed. "
            "Check that model weights are downloaded to the configured model_path."
        )
    return None
