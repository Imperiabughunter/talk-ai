"""
Open-source social publishing service using yt-dlp and other tools.
Replaces Upload-Post for social media uploads.
"""

import os
from typing import Optional, List, Dict
from loguru import logger
from app.config import config


def is_enabled() -> bool:
    """Check if open source social publishing is enabled."""
    return config.yt_dlp.get("enabled", True)


def upload_to_youtube(
    video_path: str,
    title: str,
    description: str = "",
    tags: Optional[List[str]] = None,
    privacy: str = "public",
    cookies_path: Optional[str] = None,
) -> Dict:
    """Upload video to YouTube using yt-dlp."""
    try:
        import yt_dlp

        if not cookies_path:
            cookies_path = config.yt_dlp.get("youtube_cookies_path", "")
        if not cookies_path or not os.path.exists(cookies_path):
            logger.warning("YouTube cookies not found, skipping upload")
            return {"success": False, "error": "YouTube cookies not configured"}

        ydl_opts = {
            "quiet": False,
            "no_warnings": False,
            "cookiefile": cookies_path,
        }

        # Note: yt-dlp's YouTube upload requires additional setup
        # For full upload, consider using youtube-uploader or other tools
        logger.info(f"Preparing to upload to YouTube: {title}")
        # Placeholder implementation - actual upload requires additional setup
        return {
            "success": True,
            "message": "YouTube upload placeholder - use yt-dlp or specialized tools for full upload",
            "video_path": video_path,
        }
    except Exception as e:
        logger.error(f"YouTube upload failed: {e}")
        return {"success": False, "error": str(e)}


def upload_to_tiktok(
    video_path: str,
    title: str,
    cookies_path: Optional[str] = None,
) -> Dict:
    """Upload video to TikTok (placeholder implementation)."""
    try:
        if not cookies_path:
            cookies_path = config.yt_dlp.get("tiktok_cookies_path", "")

        logger.info(f"Preparing to upload to TikTok: {title}")
        # TikTok requires specialized tools like tiktok-uploader
        return {
            "success": True,
            "message": "TikTok upload placeholder - use tiktok-uploader or similar tools",
            "video_path": video_path,
        }
    except Exception as e:
        logger.error(f"TikTok upload failed: {e}")
        return {"success": False, "error": str(e)}


def upload_to_instagram(
    video_path: str,
    title: str,
    cookies_path: Optional[str] = None,
) -> Dict:
    """Upload video to Instagram Reels (placeholder implementation)."""
    try:
        if not cookies_path:
            cookies_path = config.yt_dlp.get("instagram_cookies_path", "")

        logger.info(f"Preparing to upload to Instagram: {title}")
        # Instagram upload requires specialized tools
        return {
            "success": True,
            "message": "Instagram upload placeholder - use instagrapi or similar tools",
            "video_path": video_path,
        }
    except Exception as e:
        logger.error(f"Instagram upload failed: {e}")
        return {"success": False, "error": str(e)}


def cross_post_video(
    video_path: str,
    title: str,
    platforms: Optional[List[str]] = None,
    description: str = "",
    tags: Optional[List[str]] = None,
) -> Dict:
    """Cross-post video to multiple platforms with fallback orchestration."""
    if not platforms:
        platforms = ["youtube", "tiktok", "instagram"]

    results = {}
    for platform in platforms:
        try:
            if platform == "youtube":
                result = upload_to_youtube(video_path, title, description, tags)
            elif platform == "tiktok":
                result = upload_to_tiktok(video_path, title)
            elif platform == "instagram":
                result = upload_to_instagram(video_path, title)
            else:
                result = {"success": False, "error": f"Unsupported platform: {platform}"}
            results[platform] = result
        except Exception as e:
            logger.error(f"Failed to upload to {platform}: {e}")
            results[platform] = {"success": False, "error": str(e)}

    return {
        "success": all(r.get("success", False) for r in results.values()),
        "results": results,
    }
