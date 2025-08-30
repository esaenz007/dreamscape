Dreamscape (Raspberry Pi Projector Alignment & Gallery)

Overview
- Web UI hosted on Raspberry Pi 4 to capture, align (homography), transform (Stability AI), preview, and project media.
- Supports Pi camera module (Picamera2), USB webcam, or IP camera (RTSP/HTTP).
- Includes gallery (images, video, audio), projector web client, and a two‑track slideshow (media + audio).

Quick Start (Raspberry Pi 4)
1) System prep
   - sudo apt update && sudo apt install -y python3-pip python3-opencv libatlas-base-dev libjpeg-dev ffmpeg
   - For Pi camera: sudo apt install -y python3-picamera2 libcamera0
   - Optional: sudo apt install -y chromium-browser

2) Clone and install
   - python3 -m venv .venv && source .venv/bin/activate
   - pip install -r requirements.txt

3) Configure environment
   - export STABILITY_API_KEY=sk-... (if you plan to use Stability AI)
   - Default media root is ./media and database is ./data/app.db

4) Run
   - uvicorn backend.app:app --host 0.0.0.0 --port 8080 --reload
   - Open http://<raspberrypi-ip>:8080
   - For the projector, open http://<raspberrypi-ip>:8080/projector in Chromium and set to full screen (F11)

Notes
- Live camera preview is provided as MJPEG at /api/stream and via WebSocket updates.
- If Picamera2 is unavailable, the Pi camera source will be disabled; use USB or IP camera.
- Homography uses OpenCV with RANSAC; tweak tolerance (pixels) in the UI.
- Stability AI image control uses v2beta/stable-image/control; requires an API key and internet connectivity.
- Slideshow runs in the projector client using timers; configure in the UI and save for reuse.

