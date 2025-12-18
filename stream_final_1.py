#!/usr/bin/env python3

import asyncio
import cv2
import json
import time
import requests
import threading
import sys
from pathlib import Path
from picamera2 import Picamera2
from ultralytics import YOLO
from aiohttp import web

# ======================== CONFIGURATION ========================
BASE_DIR = Path("/home/yohan/rat_detection")
CONFIG_FILE = BASE_DIR / "config/model_config.json"
HTTP_HOST = "0.0.0.0"
HTTP_PORT = 5000

# ESP32 Integration
ESP32_IP = "http://10.42.0.50"
ESP32_TRIGGER_URL = f"{ESP32_IP}/trigger"
ESP32_UPDATE_URL = f"{ESP32_IP}/update_mode"

# ======================== GLOBAL STATE ========================
system_modes = {"pest_mode": False, "insect_mode": False}
last_trigger_time = 0
frame_count = 0

def log(msg):
    # Force flush ensures messages appear in tail -f immediately
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

# ======================== HELPERS ========================
def send_to_esp32(url, data=None):
    try:
        if data:
            requests.post(url, json=data, timeout=0.5)
        else:
            requests.get(url, timeout=0.5)
    except Exception:
        pass

def load_config():
    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Config Load Error: {e}")
        sys.exit(1)

# ======================== CORE SETUP ========================
cfg = load_config()
settings = cfg.get("settings", {})
RESOLUTION = tuple(settings.get('resolution', [640, 480]))

log("📸 Starting Picamera2 Hardware...")
picam2 = Picamera2()
config = picam2.create_video_configuration(main={"size": RESOLUTION, "format": "RGB888"})
picam2.configure(config)
picam2.start()

# Load YOLO Model
active_id = cfg.get('active_model_id')
model_cfg = next((m for m in cfg.get("models", []) if m["id"] == active_id), None)
if model_cfg:
    model = YOLO(model_cfg['path'])
    log(f"🧠 YOLO Model Loaded: {active_id}")
else:
    model = None
    log("⚠️ No Model Loaded - Running stream only")

# ======================== HTTP HANDLERS ========================
async def handle_set_mode(request):
    global system_modes
    data = await request.json()
    system_modes.update(data)
    log(f"⚙️ Mode Updated: {system_modes}")
    threading.Thread(target=send_to_esp32, args=(ESP32_UPDATE_URL, system_modes)).start()
    return web.json_response({"status": "ok"})

async def handle_stream(request):
    global last_trigger_time, frame_count
    log("🌐 New client connected to stream")
    response = web.StreamResponse()
    response.content_type = 'multipart/x-mixed-replace; boundary=frame'
    await response.prepare(request)

    try:
        while True:
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame_count += 1
            
            # Activity Heartbeat (Log every 100 frames)
            if frame_count % 100 == 0:
                log(f"⚡ Streaming Active: Processed {frame_count} frames...")

            results = model(frame_bgr, conf=0.5, verbose=False) if model else []
            target_detected = False
            
            for result in results:
                for box in result.boxes:
                    label = model.names[int(box.cls[0])]
                    if label in ['rat', 'mouse']:
                        target_detected = True
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (0, 0, 255), 2)

            if system_modes['pest_mode'] and target_detected:
                if time.time() - last_trigger_time > 10:
                    last_trigger_time = time.time()
                    log("🚨 DETECTION: Triggering ESP32")
                    threading.Thread(target=send_to_esp32, args=(ESP32_TRIGGER_URL,)).start()

            _, jpeg = cv2.imencode('.jpg', frame_bgr)
            await response.write(b'--frame\r\n'
                                 b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            await asyncio.sleep(0.01)
    except Exception as e:
        log(f"🔌 Client disconnected or error: {e}")
    return response

# ======================== MAIN ========================
async def main():
    log("🚀 IPESTCONTROL System Initializing...")
    
    # Force ESP32 to safety
    threading.Thread(target=send_to_esp32, args=(ESP32_UPDATE_URL, system_modes)).start()
    
    app = web.Application()
    app.router.add_get('/video_feed', handle_stream)
    app.router.add_post('/set_mode', handle_set_mode)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, HTTP_HOST, HTTP_PORT)
    await site.start()
    
    log(f"✅ SERVER LIVE at http://{HTTP_HOST}:{HTTP_PORT}/video_feed")
    await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
