import os
import time
import requests
from loguru import logger
from typing import Optional, Dict, Any

from app.config import config

# Import open source fallback
from app.services.open_source_talking_head import generate_talking_head


class DIDService:
    def __init__(self):
        self.api_key = config.d_id.get("api_key", "")
        self.base_url = config.d_id.get("base_url", "https://api.d-id.com")
        self.presenter_id = config.d_id.get("presenter_id", "")
        self.voice_id = config.d_id.get("voice_id", "")
        
        if not self.api_key:
            logger.warning("D-ID API key not configured")
    
    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Basic {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
    
    def upload_image(self, image_path: str) -> Optional[str]:
        """Upload an image to D-ID and get the presenter ID."""
        if not self.api_key:
            raise ValueError("D-ID API key not configured")
        
        upload_url = f"{self.base_url}/images"
        
        try:
            with open(image_path, 'rb') as img_file:
                files = {'image': img_file}
                headers = {
                    "Authorization": f"Basic {self.api_key}"
                }
                
                response = requests.post(
                    upload_url,
                    headers=headers,
                    files=files,
                    timeout=60
                )
                response.raise_for_status()
                result = response.json()
                logger.info(f"Image uploaded successfully: {result}")
                return result.get("id")
        except Exception as e:
            logger.error(f"Failed to upload image to D-ID: {str(e)}")
            raise
    
    def create_talk(
        self,
        script: str,
        voice_id: str,
        presenter_id: Optional[str] = None,
        source_url: Optional[str] = None,
        video_quality: str = "720p",
        stitch: bool = True,
        fluent: bool = True,
        pad_audio: float = 0.0,
    ) -> Optional[str]:
        """Create a new talk (talking photo/video)."""
        if not self.api_key:
            raise ValueError("D-ID API key not configured")
        
        talk_url = f"{self.base_url}/talks"
        
        # Resolve resolution from quality string
        resolution = "720" if video_quality == "720p" else "1080"

        payload = {
            "script": {
                "type": "text",
                "input": script,
                "provider": {
                    "type": "elevenlabs",
                    "voice_id": voice_id if voice_id and voice_id != "default" else (self.voice_id or "")
                }
            },
            "config": {
                "stitch": stitch,
                "result_format": "mp4",
                "quality": video_quality,
                "fluent": fluent,
                "pad_audio": pad_audio,
            }
        }

        # D-ID allows resolution hint via config
        if resolution:
            payload["config"]["resolution"] = resolution

        if presenter_id:
            payload["source_url"] = presenter_id
        elif source_url:
            payload["source_url"] = source_url
        else:
            raise ValueError("Either presenter_id or source_url must be provided")
        
        try:
            response = requests.post(
                talk_url,
                headers=self._get_headers(),
                json=payload,
                timeout=60
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Talk created successfully: {result}")
            return result.get("id")
        except Exception as e:
            logger.error(f"Failed to create talk: {str(e)}")
            raise
    
    def get_talk_status(self, talk_id: str) -> Dict[str, Any]:
        """Get the status of a talk."""
        if not self.api_key:
            raise ValueError("D-ID API key not configured")
        
        status_url = f"{self.base_url}/talks/{talk_id}"
        
        try:
            response = requests.get(
                status_url,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            logger.debug(f"Talk status: {result}")
            return result
        except Exception as e:
            logger.error(f"Failed to get talk status: {str(e)}")
            raise
    
    def wait_for_talk_completion(
        self,
        talk_id: str,
        poll_interval: int = 5,
        timeout: int = 600
    ) -> Optional[str]:
        """Wait for a talk to complete and return the result URL."""
        start_time = time.time()
        
        while True:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                raise TimeoutError(f"Talk {talk_id} timed out after {timeout} seconds")
            
            status = self.get_talk_status(talk_id)
            status_text = status.get("status")
            
            if status_text == "done":
                result_url = status.get("result_url")
                logger.success(f"Talk completed: {result_url}")
                return result_url
            elif status_text == "error":
                error_msg = status.get("error", "Unknown error")
                raise Exception(f"Talk failed: {error_msg}")
            else:
                logger.info(f"Talk status: {status_text}, elapsed: {elapsed:.1f}s")
                time.sleep(poll_interval)
    
    def list_voices(self) -> list:
        """List available voices."""
        if not self.api_key:
            raise ValueError("D-ID API key not configured")
        
        voices_url = f"{self.base_url}/tts/voices"
        
        try:
            response = requests.get(
                voices_url,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Failed to list voices: {str(e)}")
            raise
    
    def create_talk_with_fallback(
        self,
        script: str,
        voice_id: str,
        source_image_path: str,
        source_audio_path: str,
        output_path: str,
        presenter_id: Optional[str] = None,
        source_url: Optional[str] = None,
        video_quality: str = "720p",
    ) -> Optional[str]:
        """Create a talking head with fallback to open source models."""
        try:
            # Try D-ID first
            if self.api_key:
                talk_id = self.create_talk(
                    script, voice_id, presenter_id, source_url, video_quality
                )
                if talk_id:
                    result_url = self.wait_for_talk_completion(talk_id)
                    if result_url:
                        # Download the result
                        with requests.get(result_url, stream=True) as r:
                            r.raise_for_status()
                            with open(output_path, 'wb') as f:
                                for chunk in r.iter_content(chunk_size=8192):
                                    f.write(chunk)
                        logger.success(f"Downloaded D-ID result to {output_path}")
                        return output_path
        except Exception as e:
            logger.warning(f"D-ID failed, falling back to open source: {e}")
        
        # Try open source fallback
        logger.info("Using open source talking head fallback")
        return generate_talking_head(source_image_path, source_audio_path, output_path)


# Singleton instance
d_id_service = DIDService()
