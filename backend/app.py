import os
import base64
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, HTTPException
from fastapi import Depends
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.websockets import WebSocketState

from .camera import CameraManager, CameraConfig
from .homography import compute_and_warp
from .gallery import Gallery, init_db, MediaType
from .projector import ProjectorHub
from .stability import stability_transform
from .slideshow import SlideshowManager

MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "media"))
DATA_ROOT = Path(os.getenv("DATA_ROOT", "data"))
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
DATA_ROOT.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Dreamscape")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(MEDIA_ROOT)), name="media")

camera_manager = CameraManager()
gallery = Gallery(db_path=DATA_ROOT / "app.db", media_root=MEDIA_ROOT)
projector_hub = ProjectorHub()
slideshow_mgr = SlideshowManager(gallery=gallery)


@app.on_event("startup")
async def _startup():
    await init_db(gallery.db_path)


@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = Path(__file__).resolve().parent.parent / "static" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/gallery", response_class=HTMLResponse)
async def gallery_page():
    html_path = Path(__file__).resolve().parent.parent / "static" / "gallery.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/ai", response_class=HTMLResponse)
async def ai_page():
    html_path = Path(__file__).resolve().parent.parent / "static" / "ai.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/slideshow", response_class=HTMLResponse)
async def slideshow_page():
    html_path = Path(__file__).resolve().parent.parent / "static" / "slideshow.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/projector", response_class=HTMLResponse)
async def projector_page():
    html_path = Path(__file__).resolve().parent.parent / "static" / "projector.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


# Camera endpoints
@app.get("/api/camera/config")
async def get_camera_config():
    return camera_manager.current_config().__dict__ if camera_manager.current_config() else None


@app.post("/api/camera/config")
async def set_camera_config(
    source_type: str = Form(..., description="pi|usb|ip"),
    device: Optional[str] = Form(None, description="/dev/video0 or rtsp/http url or index as string"),
    width: int = Form(1920),
    height: int = Form(1080),
    fps: int = Form(30),
):
    cfg = CameraConfig(source_type=source_type, device=device, width=width, height=height, fps=fps)
    camera_manager.configure(cfg)
    return {"ok": True}


@app.get("/api/stream")
def stream():
    def mjpeg_generator():
        for frame in camera_manager.frames():
            if frame is None:
                continue
            yield (b"--frame\r\n"
                   b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n")

    return StreamingResponse(mjpeg_generator(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/snapshot")
def snapshot():
    img = camera_manager.snapshot()
    if img is None:
        raise HTTPException(status_code=400, detail="Camera not configured or no frame available")
    return StreamingResponse(iter([img]), media_type="image/jpeg")


# Homography
@app.post("/api/homography/warp")
async def homography_warp(
    image: UploadFile = File(...),
    src_points: str = Form(..., description="JSON list of [x,y] from captured image"),
    dst_points: str = Form(..., description="JSON list of [x,y] on projector plane"),
    out_width: int = Form(1920),
    out_height: int = Form(1080),
    tolerance: float = Form(3.0),
):
    try:
        import json
        src = json.loads(src_points)
        dst = json.loads(dst_points)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid points JSON")

    content = await image.read()
    warped_jpg = compute_and_warp(content, src, dst, (out_width, out_height), tolerance)
    return StreamingResponse(iter([warped_jpg]), media_type="image/jpeg")


# Projector controls
@app.websocket("/ws/projector")
async def ws_projector(ws: WebSocket):
    await ws.accept()
    projector_hub.register(ws)
    try:
        while True:
            msg = await ws.receive_text()
            # simple ping/pong or client-initiated controls; relay JSON payloads to projector(s)
            if msg == "ping":
                await ws.send_text("pong")
                continue
            try:
                import json
                payload = json.loads(msg)
                # Broadcast arbitrary payloads, e.g., {type:'slideshow', payload:{...}}
                await projector_hub.broadcast(payload)
            except Exception:
                # ignore non-JSON
                pass
    except WebSocketDisconnect:
        pass
    finally:
        projector_hub.unregister(ws)


@app.post("/api/projector/show")
async def projector_show(
    image: Optional[UploadFile] = File(None),
    content_type: Optional[str] = Form("image"),
    url: Optional[str] = Form(None),
):
    payload = {"type": content_type}
    if image is not None:
        data = await image.read()
        payload["data_url"] = "data:image/jpeg;base64," + base64.b64encode(data).decode("utf-8")
    elif url:
        payload["url"] = url
    else:
        raise HTTPException(status_code=400, detail="Provide image file or url")
    await projector_hub.broadcast(payload)
    return {"ok": True}


# Gallery
@app.get("/api/gallery")
async def list_gallery():
    return await gallery.list_media()


@app.post("/api/gallery/upload")
async def upload_media(
    file: UploadFile = File(...),
    media_type: str = Form("image"),
    title: Optional[str] = Form(None),
):
    path, item = await gallery.save_upload(file, MediaType(media_type), title)
    return item


@app.get("/api/gallery/{item_id}")
async def get_media(item_id: int):
    item = await gallery.get_media(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Not found")
    return item


# Projects and base images
@app.post("/api/project/create")
async def create_project(name: str = Form(...)):
    pid = await gallery.create_project(name)
    return {"id": pid, "name": name}


@app.post("/api/project/{project_id}/add_base")
async def add_base_image(project_id: int, file: UploadFile = File(...), title: Optional[str] = Form(None)):
    if not await gallery.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    path, item = await gallery.save_upload(file, MediaType.image, title)
    await gallery.add_base_image(project_id, item["id"])
    return item


# Stability AI transform
@app.post("/api/ai/transform")
async def ai_transform(
    base_image: UploadFile = File(...),
    control_type: str = Form(...),
    control_strength: float = Form(0.65),
    prompt: str = Form(""),
    seed: Optional[int] = Form(None),
    aspect_ratio: str = Form("16:9"),
    fidelity: Optional[str] = Form(None),
    save: bool = Form(True),
):
    try:
        result_jpg = await stability_transform(
            image_bytes=await base_image.read(),
            control_type=control_type,
            control_strength=control_strength,
            prompt=prompt,
            seed=seed,
            aspect_ratio=aspect_ratio,
            fidelity=fidelity,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    item = None
    if save:
        from io import BytesIO
        from starlette.datastructures import UploadFile as DSUploadFile
        up = DSUploadFile(filename="ai_result.jpg", file=BytesIO(result_jpg))
        _, item = await gallery.save_upload(up, MediaType.image, title=f"AI {control_type}")
    return StreamingResponse(iter([result_jpg]), media_type="image/jpeg") if not save else item


# Slideshow
@app.post("/api/slideshow")
async def create_slideshow(data: str = Form(...)):
    import json
    payload = json.loads(data)
    sid = await slideshow_mgr.create(payload)
    return {"id": sid}


@app.get("/api/slideshow/{sid}")
async def get_slideshow(sid: int):
    s = await slideshow_mgr.get(sid)
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    return s
