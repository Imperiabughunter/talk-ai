"""
Open-source TTS service with fallback orchestration.
Supports: Edge TTS (free), Chatterbox, Coqui TTS/XTTS, Bark.
"""

import os
import numpy as np
from typing import Optional, Union, List
from loguru import logger
from edge_tts import SubMaker
from app.config import config
from app.utils import utils


# Lazy loaded models
_coqui_model = None
_bark_model = None
_bark_processor = None


def is_coqui_enabled() -> bool:
    return config.coqui_tts.get("enabled", False)


def is_bark_enabled() -> bool:
    return config.bark_tts.get("enabled", False)


def get_coqui_model():
    """Lazy load Coqui TTS model."""
    global _coqui_model
    if _coqui_model is None and is_coqui_enabled():
        try:
            from TTS.api import TTS
            model_name = config.coqui_tts.get("model_name", "tts_models/multilingual/multi-dataset/xtts_v2")
            logger.info(f"Loading Coqui TTS model: {model_name}")
            _coqui_model = TTS(model_name)
        except Exception as e:
            logger.error(f"Failed to load Coqui TTS: {e}")
            _coqui_model = None
    return _coqui_model


def get_bark_model():
    """Lazy load Bark TTS model."""
    global _bark_model, _bark_processor
    if _bark_model is None and is_bark_enabled():
        try:
            from transformers import AutoProcessor, BarkModel
            model_name = config.bark_tts.get("model_name", "suno/bark")
            use_small = config.bark_tts.get("use_small_models", True)
            if use_small and "small" not in model_name:
                model_name = "suno/bark-small"
            logger.info(f"Loading Bark TTS model: {model_name}")
            _bark_processor = AutoProcessor.from_pretrained(model_name)
            _bark_model = BarkModel.from_pretrained(model_name)
        except Exception as e:
            logger.error(f"Failed to load Bark TTS: {e}")
            _bark_model = None
            _bark_processor = None
    return _bark_model, _bark_processor


def coqui_tts(
    text: str,
    output_file: str,
    voice: Optional[str] = None,
    language: Optional[str] = None,
    reference_audio: Optional[str] = None,
    speaker_id: Optional[str] = None,
) -> Optional[SubMaker]:
    """Generate speech using Coqui TTS/XTTS."""
    try:
        tts = get_coqui_model()
        if not tts:
            return None

        if not language:
            language = config.coqui_tts.get("language", "en")
        if not speaker_id:
            speaker_id = config.coqui_tts.get("speaker_id", "")
        if not reference_audio:
            reference_audio = config.coqui_tts.get("reference_audio_path", "")

        if reference_audio and os.path.exists(reference_audio):
            tts.tts_to_file(
                text=text,
                file_path=output_file,
                speaker_wav=reference_audio,
                language=language,
            )
        else:
            tts.tts_to_file(
                text=text,
                file_path=output_file,
                language=language,
                speaker=speaker_id if speaker_id else None,
            )

        logger.success(f"Coqui TTS generated: {output_file}")
        # Return dummy SubMaker for compatibility
        sub_maker = SubMaker()
        # Populate with full text (no word-level timestamps)
        from datetime import timedelta
        # Estimate duration ~4 chars/sec
        duration = max(len(text) / 4, 1.0)
        sub_maker.subs = [text]
        sub_maker.offset = [(0, int(duration * 10_000_000))]  # 100ns units
        return sub_maker
    except Exception as e:
        logger.error(f"Coqui TTS failed: {e}")
        return None


def bark_tts(text: str, output_file: str, voice: Optional[str] = None) -> Optional[SubMaker]:
    """Generate speech using Bark TTS."""
    try:
        import soundfile as sf
        model, processor = get_bark_model()
        if not model or not processor:
            return None

        inputs = processor(text, return_tensors="pt")
        audio_array = model.generate(**inputs).cpu().numpy().squeeze()
        sf.write(output_file, audio_array, 24000)

        logger.success(f"Bark TTS generated: {output_file}")
        # Return dummy SubMaker for compatibility
        sub_maker = SubMaker()
        duration = max(len(text) / 4, 1.0)
        sub_maker.subs = [text]
        sub_maker.offset = [(0, int(duration * 10_000_000))]
        return sub_maker
    except Exception as e:
        logger.error(f"Bark TTS failed: {e}")
        return None
