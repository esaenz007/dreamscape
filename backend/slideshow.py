from __future__ import annotations
import json
from typing import Dict, Any, Optional

from .gallery import Gallery


class SlideshowManager:
    def __init__(self, gallery: Gallery):
        self.gallery = gallery

    async def create(self, payload: Dict[str, Any]) -> int:
        # payload schema: { name, mediaTrack: [{mediaId, delaySec}], audioTrack: [{mediaId, startSec}] }
        return await self.gallery.save_slideshow(json.dumps(payload))

    async def get(self, sid: int) -> Optional[Dict[str, Any]]:
        s = await self.gallery.get_slideshow(sid)
        return json.loads(s) if s else None

