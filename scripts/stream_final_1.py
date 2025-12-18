#!/usr/bin/env python3
"""
IPESTCONTROL Final Streaming Server v1.6 (Safe Start)
- Forces ESP32 OFF on Startup
- Threaded Triggers (No Video Lag)
- High Confidence Filtering
"""

import asyncio
import websockets
import json
import time
import cv2
import sys
import requests 
import threading 
from pathlib import Path
from picamera2 import Picamera2
from ultralytics import YOLO
from aiohttp import web

# Battery check
try:
    import smbus
    BATTERY_AVAILABLE = True
except ImportError:
    BATTERY_AVAILABLE = False

# ======================== CONFIG ========================
BASE_DIR = Path("/home/yohan/rat_detection")
CONFIG_FILE = BASE_DIR / "config" / "model_config.json"
WS_HOST = "0.0.0.0"
WS_PORT = 8765
HTTP_PORT = 5000

# ESP32 Communication
ESP32_IP = "http://10.42.0.50"
ESP32_TRIGGER_URL = f"{ESP32_IP}/trigger"
ESP32_UPDATE_MODE_URL = f"{ESP32_IP}/update_mode"

# ======================== LOGGING ========================
def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")

# ======================== BACKGROUND TASKS ========================
def send_trigger_background():
    """Send trigger without freezing video"""
    try: requests.get(ESP32_TRIGGER_URL, timeout=0.5)
    except: pass

def send_mode_background(modes):
    """Sync modes without freezing video"""
    try: requests.post(ESP32_UPDATE_MODE_URL, json=modes, timeout=1.0)
    except: pass

# ======================== GLOBAL STATE ========================
# DEFAULT MODES MUST BE FALSE
system_modes = { "pest_mode": False, "insect_mode": False }
last_trigger_time = 0
detection_state = {'total_detections': 0}
battery_cache = {'percentage': 0, 'voltage': 0.0, 'available': False}
external_battery_cache = {'voltage': 0.0, 'percent': 0, 'available': False}

# ======================== SETUP ========================
def load_config():
    try:
        with open(CONFIG_FILE, 'r') as f: return json.load(f)
    except: sys.exit(1)

cfg = load_config()
settings = cfg.get("settings", {})
RESOLUTION = tuple(settings.get('resolution', [640, 480]))
FLIP_MODE = settings.get('flip', 'both').lower()

log("📷 Init Camera...")
picam2 = Picamera2()
config_cam = picam2.create_video_configuration(main={"size": RESOLUTION, "format": "RGB888"}, buffer_count=2)
picam2.configure(config_cam)
picam2.start()

# Load Model
active_id = cfg.get('active_model_id')
mcfg = next((m for m in cfg.get("models", []) if m["id"] == active_id), None)
model = YOLO(mcfg['path']) if mcfg else None

# ======================== HTTP API ========================
async def http_set_mode(request):
    global system_modes
    try:
        data = await request.json()
        system_modes['pest_mode'] = bool(data.get('pest_mode', False))
        system_modes['insect_mode'] = bool(data.get('insect_mode', False))
        log(f"⚙️ Modes: Pest={system_modes['pest_mode']}, Insect={system_modes['insect_mode']}")
        threading.Thread(target=send_mode_background, args=(system_modes,)).start()
        return web.json_response({"status": "success", "modes": system_modes})
    except: return web.json_response({"status": "error"}, status=400)

async def http_update_external_battery(request):
    global external_battery_cache
    try:
        data = await request.json()
        external_battery_cache.update(data)
        external_battery_cache['available'] = True
        return web.json_response({"status": "success"})
    except: return web.json_response({"status": "error"}, status=400)

async def http_video_feed(request):
    global last_trigger_time
    response = web.StreamResponse()
    response.content_type = 'multipart/x-mixed-replace; boundary=frame'
    await response.prepare(request)

    try:
        while True:
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            if FLIP_MODE != 'none':
                frame_bgr = cv2.flip(frame_bgr, -1 if FLIP_MODE == 'both' else (0 if FLIP_MODE == 'v' else 1))

            target_found = False
            valid_detections = 0

            if model:
                # CONFIDENCE THRESHOLD 50%
                results = model(frame_bgr, verbose=False, device='cpu', conf=0.50)
                if results and results[0].boxes:
                    for box in results[0].boxes:
                        if float(box.conf[0]) < 0.50: continue
                        
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        label = model.names[int(box.cls[0])]
                        valid_detections += 1

                        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        cv2.putText(frame_bgr, f"{label}", (x1, y1-10), 0, 0.5, (0, 255, 0), 2)

                        if label in ['rat', 'mouse', 'person']:
                            target_found = True

            # === TRIGGER LOGIC ===
            if system_modes['pest_mode'] and target_found:
                if time.time() - last_trigger_time > 15:
                    last_trigger_time = time.time()
                    log("🚨 Target Found. Triggering ESP32...")
                    threading.Thread(target=send_trigger_background).start()

            status = f"Pest Mode: {'ON' if system_modes['pest_mode'] else 'OFF'} | Detections: {valid_detections}"
            cv2.putText(frame_bgr, status, (10, 30), 0, 0.6, (0, 255, 255), 2)

            _, jpeg = cv2.imencode('.jpg', frame_bgr)
            await response.write(b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            await asyncio.sleep(0.01)

    except: pass
    return response

# ======================== MAIN ========================
async def main():
    log("🚀 Server v1.6 STARTED")
    
    # 🔒 FORCE OFF ON STARTUP
    log("🔒 Sending Force OFF to ESP32...")
    threading.Thread(target=send_mode_background, args=({"pest_mode": False, "insect_mode": False},)).start()

    app = web.Application()
    app.router.add_get('/video_feed', http_video_feed)
    app.router.add_post('/set_mode', http_set_mode)
    app.router.add_post('/external_battery', http_update_external_battery)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WS_HOST, HTTP_PORT)
    await site.start()
    await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
