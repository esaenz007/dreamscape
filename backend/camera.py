from __future__ import annotations
import threading
import time
from dataclasses import dataclass
from typing import Generator, Optional

import cv2


@dataclass
class CameraConfig:
    source_type: str  # 'pi' | 'usb' | 'ip'
    device: Optional[str] = None  # '/dev/video0' | '0' | rtsp/http url
    width: int = 1920
    height: int = 1080
    fps: int = 30


class CameraManager:
    def __init__(self):
        self._cfg: Optional[CameraConfig] = None
        self._cap: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._last_jpg: Optional[bytes] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def current_config(self) -> Optional[CameraConfig]:
        return self._cfg

    def _start_loop(self):
        if self._thread and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

    def _stop_loop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1)
        self._thread = None

    def configure(self, cfg: CameraConfig):
        with self._lock:
            self._cfg = cfg
            # Close existing
            if self._cap is not None:
                try:
                    self._cap.release()
                except Exception:
                    pass
                self._cap = None
            # Open new
            if cfg.source_type == 'pi':
                # Prefer Picamera2 if available for Pi module
                try:
                    from picamera2 import Picamera2
                    self._cap = None  # We'll read via Picamera2
                    self._picam2 = Picamera2()
                    self._picam2.configure(self._picam2.create_video_configuration(
                        main={"size": (cfg.width, cfg.height)},
                        controls={"FrameDurationLimits": (int(1e6/cfg.fps), int(1e6/cfg.fps))}
                    ))
                    self._picam2.start()
                except Exception as e:
                    # Fallback to OpenCV device
                    self._picam2 = None
                    device = 0 if cfg.device is None else int(cfg.device) if cfg.device.isdigit() else cfg.device
                    self._cap = cv2.VideoCapture(device)
            elif cfg.source_type == 'usb':
                device = 0 if cfg.device is None else int(cfg.device) if cfg.device.isdigit() else cfg.device
                self._cap = cv2.VideoCapture(device)
            else:
                # IP camera URL (rtsp/http)
                self._cap = cv2.VideoCapture(cfg.device or 0)

            if self._cap is not None:
                self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.width)
                self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.height)
                self._cap.set(cv2.CAP_PROP_FPS, cfg.fps)

            self._start_loop()

    def _reader_loop(self):
        enc_params = [int(cv2.IMWRITE_JPEG_QUALITY), 85]
        while self._running:
            frame = None
            if getattr(self, "_picam2", None) is not None:
                try:
                    import numpy as np
                    arr = self._picam2.capture_array()
                    frame = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
                except Exception:
                    frame = None
            elif self._cap is not None:
                ok, frame = self._cap.read()
                if not ok:
                    frame = None

            if frame is not None:
                ok, buf = cv2.imencode('.jpg', frame, enc_params)
                if ok:
                    self._last_jpg = bytes(buf)
            time.sleep(0.001)

    def frames(self) -> Generator[Optional[bytes], None, None]:
        while True:
            yield self._last_jpg
            time.sleep(1.0 / (self._cfg.fps if self._cfg else 15))

    def snapshot(self) -> Optional[bytes]:
        return self._last_jpg

