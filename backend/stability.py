import os
from typing import Optional
import httpx
from fastapi import HTTPException


API_URL = "https://api.stability.ai/v2beta/stable-image/control"


async def stability_transform(
    image_bytes: bytes,
    control_type: str,
    control_strength: float,
    prompt: str,
    seed: Optional[int],
    aspect_ratio: str,
    fidelity: Optional[str],
) -> bytes:
    key = os.getenv("STABILITY_API_KEY")
    if not key:
        raise HTTPException(status_code=400, detail="Missing STABILITY_API_KEY env var")

    data = {
        "control_strength": str(control_strength),
        "control": control_type,
        "prompt": prompt,
        "output_format": "jpeg",
        "aspect_ratio": aspect_ratio,
    }
    if seed is not None:
        data["seed"] = str(seed)
    if fidelity:
        data["fidelity"] = fidelity

    files = {
        "image": ("input.jpg", image_bytes, "image/jpeg"),
    }

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            API_URL,
            headers={"Authorization": f"Bearer {key}"},
            data=data,
            files=files,
        )
        if resp.status_code != 200:
            try:
                msg = resp.json()
            except Exception:
                msg = resp.text
            raise HTTPException(status_code=resp.status_code, detail=str(msg))
        # The API returns image bytes (jpeg)
        return resp.content

