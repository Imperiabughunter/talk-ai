"""
Open-source video understanding service using CLIP and BLIP-2.
This replaces TwelveLabs.
"""

import os
from typing import List, Optional
from loguru import logger
import numpy as np
from app.config import config


# Lazy import to avoid dependency issues if models are not installed
_clip_model = None
_clip_processor = None
_blip_model = None
_blip_processor = None


def is_enabled() -> bool:
    """Check if video understanding is enabled in config."""
    return config.video_understanding.get("enabled", False)


def get_models():
    """Lazy load CLIP and BLIP-2 models."""
    global _clip_model, _clip_processor, _blip_model, _blip_processor
    
    device = config.video_understanding.get("device", "cpu")
    clip_model_name = config.video_understanding.get("clip_model", "openai/clip-vit-base-patch32")
    blip_model_name = config.video_understanding.get("blip2_model", "Salesforce/blip2-opt-2.7b")
    
    if _clip_model is None or _clip_processor is None:
        try:
            from transformers import CLIPProcessor, CLIPModel
            logger.info(f"Loading CLIP model {clip_model_name}...")
            _clip_model = CLIPModel.from_pretrained(clip_model_name).to(device)
            _clip_processor = CLIPProcessor.from_pretrained(clip_model_name)
        except Exception as e:
            logger.error(f"Failed to load CLIP: {e}")
            return None, None, None, None
    
    if _blip_model is None or _blip_processor is None:
        try:
            from transformers import Blip2Processor, Blip2ForConditionalGeneration
            logger.info(f"Loading BLIP-2 model {blip_model_name}...")
            _blip_processor = Blip2Processor.from_pretrained(blip_model_name)
            _blip_model = Blip2ForConditionalGeneration.from_pretrained(blip_model_name).to(device)
        except Exception as e:
            logger.error(f"Failed to load BLIP-2: {e}")
            return _clip_model, _clip_processor, None, None
    
    return _clip_model, _clip_processor, _blip_model, _blip_processor


def embed_text(text: str, model: Optional[str] = None) -> Optional[List[float]]:
    """
    Generate CLIP text embedding.
    Replacement for TwelveLabs embed_text.
    """
    if not is_enabled():
        return None
    
    try:
        clip_model, clip_processor, _, _ = get_models()
        if not clip_model or not clip_processor:
            return None
        
        device = config.video_understanding.get("device", "cpu")
        
        inputs = clip_processor(text=text, return_tensors="pt").to(device)
        text_embeds = clip_model.get_text_features(**inputs)
        return text_embeds.detach().cpu().numpy().flatten().tolist()
    except Exception as e:
        logger.warning(f"CLIP embedding failed: {e}")
        return None


def rerank_terms_by_subject(
    video_subject: str,
    search_terms: List[str],
    model: Optional[str] = None,
) -> List[str]:
    """
    Rerank search terms using CLIP embeddings.
    Replacement for TwelveLabs rerank_terms_by_subject.
    """
    if not is_enabled():
        return search_terms
    if not video_subject or len(search_terms) < 2:
        return search_terms
    
    subject_vec = embed_text(video_subject, model)
    if subject_vec is None:
        return search_terms
    
    term_vectors = []
    for term in search_terms:
        vec = embed_text(term, model)
        if vec is None:
            return search_terms
        term_vectors.append((term, vec))
    
    # Calculate cosine similarity
    def cosine_similarity(a, b):
        a = np.array(a)
        b = np.array(b)
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
    
    scored = [(term, cosine_similarity(subject_vec, vec)) for term, vec in term_vectors]
    ranked = [term for term, score in sorted(scored, key=lambda x: x[1], reverse=True)]
    logger.info(f"CLIP reranked terms: {ranked}")
    return ranked


def analyze_clip(
    image_path: str,  # Local image/frame
    prompt: str = "Describe what is in this image.",
    model: Optional[str] = None,
    max_tokens: int = 512,
) -> Optional[str]:
    """
    Analyze an image/frame with BLIP-2.
    Replacement for TwelveLabs analyze_clip (video to image first).
    """
    if not is_enabled():
        return None
    if not image_path:
        return None
    
    try:
        _, _, blip_model, blip_processor = get_models()
        if not blip_model or not blip_processor:
            return None
        
        from PIL import Image
        device = config.video_understanding.get("device", "cpu")
        
        image = Image.open(image_path).convert("RGB")
        inputs = blip_processor(image, prompt, return_tensors="pt").to(device)
        out = blip_model.generate(**inputs, max_new_tokens=max_tokens)
        return blip_processor.decode(out[0], skip_special_tokens=True)
    except Exception as e:
        logger.warning(f"BLIP-2 analysis failed: {e}")
        return None
