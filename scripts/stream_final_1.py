#!/usr/bin/env python3
import sys
import time
import os
import asyncio
import json
import cv2
from pathlib import Path
from picamera2 import Picamera2
from ultralytics import YOLO
from aiohttp import web

print(f"STARTING IPESTCONTROL v1.14... (Python: {sys.executable})", flush=True)

BASE_DIR = Path("/home/yohan/rat_detection")
CONFIG_FILE = BASE_DIR / "config/model_config.json"
MODEL_PATH = BASE_DIR / "models/yolov8n-pose.onnx"

def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

try:
    with open(CONFIG_FILE, 'r') as f:
        cfg = json.load(f)
    settings = cfg.get("settings", {})
    RESOLUTION = tuple(settings.get('resolution', [640, 480]))
except Exception as e:
    log(f"❌ Config Error: {e}")
    sys.exit(1)

log("📷 Initializing Camera...")
try:
    picam2 = Picamera2()
    config_cam = picam2.create_video_configuration(main={"size": RESOLUTION, "format": "RGB888"})
    picam2.configure(config_cam)
    picam2.start()
    log("✅ Camera Hardware Active")
except Exception as e:
    log(f"❌ FATAL: Camera failed: {e}")
    sys.exit(1)

log("🧠 Loading YOLO...")
try:
    model = YOLO(str(MODEL_PATH)) if os.path.exists(MODEL_PATH) else None
    log("✅ Model Ready" if model else "⚠️ Running without YOLO")
except:
    model = None

async def http_video_feed(request):
    response = web.StreamResponse()
    response.content_type = 'multipart/x-mixed-replace; boundary=frame'
    await response.prepare(request)
    try:
        while True:
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            if model:
                model(frame_bgr, verbose=False, conf=0.50)
            _, jpeg = cv2.imencode('.jpg', frame_bgr)
            await response.write(b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            await asyncio.sleep(0.01)
    except: pass
    return response

async def main():
    app = web.Application()
    app.router.add_get('/video_feed', http_video_feed)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 5000).start()
    log("🚀 SERVER LIVE: Port 5000")
    await asyncio.Future()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        if 'picam2' in locals(): picam2.stop()
