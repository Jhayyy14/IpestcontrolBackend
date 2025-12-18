#!/usr/bin/env python3
"""
IPESTCONTROL Multi-Model Streaming Server
- WebSocket video streaming with detection
- HTTP REST API for status/battery
- UPS HAT (E) battery monitoring (correct I2C address 0x2d)
- Hot-reload YOLO model switching
Author: Jhayyy14
Date: 2025-01-24
"""

import asyncio
import websockets
import json
import time
import cv2
import numpy as np
import sys
import os
from pathlib import Path
from picamera2 import Picamera2
from ultralytics import YOLO
from aiohttp import web

# Try to import battery monitoring (optional)
try:
    import smbus
    BATTERY_AVAILABLE = True
except ImportError:
    BATTERY_AVAILABLE = False
    print("⚠️  smbus not installed - battery monitoring disabled")

# ======================== CONFIGURATION ========================
CONFIG_FILE = "/home/yohan/rat_detection/model_config.json"
WS_HOST = "0.0.0.0"
WS_PORT = 8765
HTTP_PORT = 5000

# ======================== UPS HAT (E) BATTERY CLASS ========================
class UPSHAT:
    """
    UPS HAT (E) battery monitor for Raspberry Pi 5
    Based on Waveshare official code - I2C address 0x2d
    """
    
    def __init__(self):
        self.available = False
        if not BATTERY_AVAILABLE:
            print("⚠️  Battery monitoring unavailable (missing smbus)")
            return
        
        try:
            self.bus = smbus.SMBus(1)  # I2C bus 1
            self.addr = 0x2d  # ✅ Correct address for UPS HAT (E)
            
            # Test read to verify connection
            data = self.bus.read_i2c_block_data(self.addr, 0x02, 0x02)
            self.available = True
            print("✅ UPS HAT (E) initialized successfully at address 0x2d")
        except Exception as e:
            print(f"⚠️  UPS HAT not detected: {e}")
            self.available = False
    
    def read_raw_data(self):
        """Read all raw data from UPS HAT (E) registers"""
        if not self.available:
            return None
        
        try:
            # Read state register (0x02, 2 bytes)
            state_data = self.bus.read_i2c_block_data(self.addr, 0x02, 0x02)
            
            # Read voltage/current (0x10, 6 bytes)
            # [VBUS_V_L, VBUS_V_H, VBUS_C_L, VBUS_C_H, VBUS_P_L, VBUS_P_H]
            vbus_data = self.bus.read_i2c_block_data(self.addr, 0x10, 0x06)
            
            # Read battery data (0x20, 12 bytes)
            # [BAT_V_L, BAT_V_H, BAT_C_L, BAT_C_H, BAT_P_L, BAT_P_H, 
            #  CAP_L, CAP_H, TTE_L, TTE_H, TTF_L, TTF_H]
            bat_data = self.bus.read_i2c_block_data(self.addr, 0x20, 0x0C)
            
            # Read cell voltages (0x30, 8 bytes)
            # [CELL1_L, CELL1_H, CELL2_L, CELL2_H, CELL3_L, CELL3_H, CELL4_L, CELL4_H]
            cell_data = self.bus.read_i2c_block_data(self.addr, 0x30, 0x08)
            
            return {
                'state': state_data,
                'vbus': vbus_data,
                'battery': bat_data,
                'cells': cell_data
            }
        except Exception as e:
            print(f"❌ Error reading UPS HAT data: {e}")
            return None
    
    def get_battery_data(self):
        """
        Get processed battery status
        Returns dict with percentage, voltage, current, charging status
        """
        raw = self.read_raw_data()
        
        if raw is None:
            return {
                'percentage': 0,
                'voltage': 0.0,
                'current': 0.0,
                'is_charging': False,
                'power_connected': True,
                'capacity': 0,
                'time_to_empty': 0,
                'time_to_full': 0,
                'cell_voltages': [0, 0, 0, 0],
                'timestamp': time.time(),
                'available': False
            }
        
        try:
            # Parse state (register 0x02)
            state = raw['state'][0]
            is_charging = bool(state & 0x80)  # Bit 7: Charging
            is_fast_charging = bool(state & 0x40)  # Bit 6: Fast charging
            is_discharging = bool(state & 0x20)  # Bit 5: Discharging
            
            # Parse battery data (register 0x20)
            bat = raw['battery']
            battery_voltage = (bat[0] | (bat[1] << 8)) / 1000.0  # mV to V
            battery_current = (bat[2] | (bat[3] << 8))
            # Handle signed current (negative when discharging)
            if battery_current > 0x7FFF:
                battery_current -= 0xFFFF
            battery_current = battery_current / 1000.0  # mA to A
            
            battery_percentage = bat[4] | (bat[5] << 8)  # 0-100%
            battery_capacity = bat[6] | (bat[7] << 8)  # mAh
            time_to_empty = bat[8] | (bat[9] << 8)  # minutes
            time_to_full = bat[10] | (bat[11] << 8)  # minutes
            
            # Parse cell voltages (register 0x30)
            cells = raw['cells']
            cell_voltages = [
                cells[0] | (cells[1] << 8),  # Cell 1 (mV)
                cells[2] | (cells[3] << 8),  # Cell 2 (mV)
                cells[4] | (cells[5] << 8),  # Cell 3 (mV)
                cells[6] | (cells[7] << 8),  # Cell 4 (mV)
            ]
            
            # Determine power status
            power_connected = is_charging or battery_current >= 0
            
            return {
                'percentage': min(100, max(0, battery_percentage)),
                'voltage': round(battery_voltage, 2),
                'current': round(battery_current, 2),
                'is_charging': is_charging,
                'is_fast_charging': is_fast_charging,
                'is_discharging': is_discharging,
                'power_connected': power_connected,
                'capacity': battery_capacity,
                'time_to_empty': time_to_empty,
                'time_to_full': time_to_full,
                'cell_voltages': cell_voltages,
                'timestamp': time.time(),
                'available': True
            }
            
        except Exception as e:
            print(f"❌ Error parsing battery data: {e}")
            return {
                'percentage': 0,
                'voltage': 0.0,
                'current': 0.0,
                'is_charging': False,
                'power_connected': True,
                'timestamp': time.time(),
                'available': False
            }

# ======================== GLOBAL STATE ========================
ups_hat = UPSHAT()
battery_cache = ups_hat.get_battery_data()
battery_last_update = time.time()

model = None
current_model_cfg = None
model_lock = asyncio.Lock()
loading = False

# ======================== CONFIG LOADER ========================
def load_config():
    """Load model configuration from JSON file"""
    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"❌ Config file not found: {CONFIG_FILE}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON: {e}")
        sys.exit(1)

def get_model_by_id(cfg, model_id):
    """Find model config by ID"""
    for m in cfg.get("models", []):
        if m.get("id") == model_id:
            return m
    return None

# Load initial config
cfg = load_config()
settings = cfg.get("settings", {})
RESOLUTION = tuple(settings.get('resolution', [640, 480]))
FPS = settings.get('fps', 5)
JPEG_QUALITY = settings.get('jpeg_quality', 70)
BRIGHTNESS_THRESHOLD = settings.get('brightness_threshold', 100)
FLIP_MODE = settings.get('flip', 'none').lower()

# ======================== CAMERA SETUP ========================
print("📷 Initializing Picamera2...")
picam2 = Picamera2()
config_cam = picam2.create_video_configuration(
    main={"size": RESOLUTION, "format": "RGB888"},
    buffer_count=2
)
picam2.configure(config_cam)
picam2.start()
time.sleep(1)
print("✅ Camera ready")

# ======================== MODEL MANAGEMENT ========================
def load_model_sync(path):
    """Synchronous model loading (runs in thread)"""
    print(f"🔄 Loading YOLO model: {path}")
    m = YOLO(path)
    try:
        m.fuse()  # Optimize model
    except:
        pass
    print(f"✅ Model loaded successfully")
    return m

async def try_load_model(path):
    """Async wrapper for model loading"""
    if os.path.isabs(path) and not os.path.exists(path):
        raise FileNotFoundError(f"Model not found: {path}")
    return await asyncio.to_thread(load_model_sync, path)

async def swap_model_safe(new_model_cfg):
    """Hot-swap model without dropping connections"""
    global model, current_model_cfg, loading
    
    async with model_lock:
        if loading:
            print("⚠️  Model load already in progress")
            return False
        loading = True

    try:
        new_path = new_model_cfg['path']
        print(f"🔁 Hot-swapping to model: {new_model_cfg.get('name')}")

        try:
            new_model = await try_load_model(new_path)
        except Exception as e:
            print(f"❌ Load failed: {e}")
            async with model_lock:
                loading = False
            return False

        async with model_lock:
            model = new_model
            current_model_cfg = new_model_cfg
            loading = False

        print(f"✅ Now using: {new_model_cfg.get('name')}")
        return True

    except Exception as e:
        print(f"❌ Swap error: {e}")
        async with model_lock:
            loading = False
        return False

def initial_model_setup():
    """Load initial model on startup"""
    global model, current_model_cfg
    
    active_id = cfg.get('active_model_id')
    if not active_id:
        print("❌ No active_model_id in config")
        sys.exit(1)
    
    mcfg = get_model_by_id(cfg, active_id)
    if not mcfg:
        print(f"❌ Model ID {active_id} not found")
        sys.exit(1)

    print(f"📋 Loading initial model: {mcfg.get('name')}")
    try:
        model = load_model_sync(mcfg['path'])
        current_model_cfg = mcfg
    except Exception as e:
        print(f"❌ Initial model load failed: {e}")
        sys.exit(1)

initial_model_setup()

# ======================== BACKGROUND TASKS ========================
async def config_watcher(poll_interval=2.0):
    """Watch config file for changes and hot-swap models"""
    last_mtime = 0.0
    last_active_id = current_model_cfg.get('id') if current_model_cfg else None
    
    while True:
        try:
            mtime = os.path.getmtime(CONFIG_FILE)
            if mtime != last_mtime:
                last_mtime = mtime
                new_cfg = load_config()
                active_id = new_cfg.get('active_model_id')
                
                if active_id != last_active_id:
                    new_model_cfg = get_model_by_id(new_cfg, active_id)
                    if new_model_cfg:
                        print(f"🔍 Config change detected: switching to {active_id}")
                        success = await swap_model_safe(new_model_cfg)
                        if success:
                            last_active_id = active_id
                    else:
                        print(f"❌ Model {active_id} not found in config")
        except FileNotFoundError:
            print("⚠️  Config file missing")
        except Exception as e:
            print(f"Config watcher error: {e}")
        
        await asyncio.sleep(poll_interval)

async def battery_updater(update_interval=30.0):
    """Update battery status every 30 seconds"""
    global battery_cache, battery_last_update
    
    while True:
        try:
            battery_cache = ups_hat.get_battery_data()
            battery_last_update = time.time()
            
            if battery_cache['available']:
                charge_status = "⚡Fast Charging" if battery_cache.get('is_fast_charging') else \
                               ("⚡Charging" if battery_cache['is_charging'] else "🔌Discharging")
                print(f"🔋 Battery: {battery_cache['percentage']}% "
                      f"{battery_cache['voltage']}V {battery_cache['current']:.2f}A {charge_status}")
        except Exception as e:
            print(f"Battery update error: {e}")
        
        await asyncio.sleep(update_interval)

# ======================== UTILITIES ========================
def apply_flip(frame_bgr, mode: str):
    """Apply frame flipping based on config"""
    if mode == 'none':
        return frame_bgr
    if mode == 'h':
        return cv2.flip(frame_bgr, 1)
    if mode == 'v':
        return cv2.flip(frame_bgr, 0)
    if mode in ('both', 'hv', 'vh'):
        return cv2.flip(frame_bgr, -1)
    return frame_bgr

# ======================== HTTP API ENDPOINTS ========================
async def http_status(request):
    """GET /status - Server health check"""
    return web.json_response({
        "status": "online",
        "model": current_model_cfg.get('name') if current_model_cfg else None,
        "model_id": current_model_cfg.get('id') if current_model_cfg else None,
        "loading": loading,
        "fps": FPS,
        "resolution": list(RESOLUTION),
        "battery_available": ups_hat.available,
        "timestamp": time.time()
    })

async def http_battery(request):
    """GET /battery - Battery status (cached, updates every 30s)"""
    return web.json_response(battery_cache)

async def http_metadata(request):
    """GET /metadata - Current detection metadata"""
    return web.json_response({
        "model_name": current_model_cfg.get('name') if current_model_cfg else None,
        "model_id": current_model_cfg.get('id') if current_model_cfg else None,
        "fps": FPS,
        "resolution": list(RESOLUTION),
        "flip_mode": FLIP_MODE,
        "loading": loading,
        "battery": battery_cache,
        "timestamp": time.time()
    })

async def http_video_feed(request):
    """GET /video_feed - MJPEG video stream"""
    response = web.StreamResponse()
    response.content_type = 'multipart/x-mixed-replace; boundary=frame'
    await response.prepare(request)

    try:
        while True:
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame_bgr = apply_flip(frame_bgr, FLIP_MODE)

            # Run detection if model available
            if model:
                try:
                    results = model(frame_bgr, 
                                    imgsz=current_model_cfg.get('img_size', 320),
                                    conf=0.5, verbose=False, device='cpu')
                    
                    if results and results[0].boxes is not None:
                        for box in results[0].boxes:
                            x1, y1, x2, y2 = map(int, box.xyxy[0])
                            conf = float(box.conf[0])
                            class_name = model.names.get(int(box.cls[0]), "object")
                            
                            cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), (0, 255, 0), 2)
                            cv2.putText(frame_bgr, f"{class_name} {conf:.2f}", 
                                        (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 
                                        0.5, (0, 255, 0), 2)
                except Exception as e:
                    print(f"Detection error: {e}")

            # Encode as JPEG
            _, jpeg = cv2.imencode('.jpg', frame_bgr, 
                                   [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            
            # Send frame
            await response.write(
                b'--frame\r\n'
                b'Content-Type: image/jpeg\r\n\r\n' + 
                jpeg.tobytes() + b'\r\n'
            )
            
            await asyncio.sleep(1.0 / FPS)

    except Exception as e:
        print(f"HTTP stream error: {e}")
    
    return response

# ======================== WEBSOCKET HANDLER ========================
async def websocket_handler(websocket):
    """WebSocket connection handler for real-time streaming"""
    client_addr = websocket.remote_address
    print(f"📡 WebSocket client connected: {client_addr}")

    frame_index = 0
    total_detections = 0
    last_frame_time = time.time()

    try:
        while True:
            # Frame rate limiting
            current_time = time.time()
            elapsed = current_time - last_frame_time
            target_delay = 1.0 / (FPS or 1)
            
            if elapsed < target_delay:
                await asyncio.sleep(target_delay - elapsed)
            
            last_frame_time = time.time()
            frame_index += 1

            # Capture frame
            frame = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame_bgr = apply_flip(frame_bgr, FLIP_MODE)

            # Wait for model if loading
            local_model = model
            if local_model is None:
                await asyncio.sleep(0.1)
                continue

            # Brightness detection for day/night mode
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            brightness = float(np.mean(gray))
            mode = "day" if brightness > BRIGHTNESS_THRESHOLD else "night"
            
            # Get confidence threshold for current mode
            conf_th = (current_model_cfg.get('confidence_day') if mode == "day" 
                       else current_model_cfg.get('confidence_night'))

            # Run YOLO detection
            detections = []
            try:
                results = local_model(frame_bgr, 
                                      imgsz=current_model_cfg.get('img_size', 320),
                                      conf=conf_th, verbose=False, 
                                      half=False, device='cpu')
            except Exception as e:
                print(f"Inference error: {e}")
                results = []

            # Process detections
            if results and results[0].boxes is not None:
                for box in results[0].boxes:
                    conf = float(box.conf[0])
                    if conf >= (conf_th or 0.0):
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        class_id = int(box.cls[0])
                        class_name = local_model.names.get(class_id, "object")
                        
                        detections.append({
                            "class": class_name,
                            "confidence": conf,
                            "bbox": [x1, y1, x2, y2]
                        })
                        total_detections += 1
                        
                        # Draw bounding box
                        color = (0, 255, 0) if mode == "day" else (0, 165, 255)
                        cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), color, 2)
                        label = f"{class_name} {conf:.2f}"
                        cv2.putText(frame_bgr, label, (x1, y1-10),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            # Encode frame as JPEG
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
            _, jpeg = cv2.imencode('.jpg', frame_bgr, encode_param)
            jpeg_bytes = jpeg.tobytes()

            # Prepare metadata
            metadata = {
                "frame": frame_index,
                "mode": mode,
                "brightness": round(brightness, 1),
                "detections": detections,
                "total_detections": total_detections,
                "timestamp": time.time(),
                "fps": round(1.0 / max(elapsed, 1e-3), 1),
                "model_name": current_model_cfg.get('name') if current_model_cfg else None,
                "model_id": current_model_cfg.get('id') if current_model_cfg else None,
                "flip_mode": FLIP_MODE,
                "loading_model": loading,
                "battery": battery_cache  # Include battery data
            }

            # Send metadata + frame
            try:
                await websocket.send(json.dumps(metadata))
                await websocket.send(jpeg_bytes)
            except Exception as e:
                print(f"Send error: {e}")
                break

    except websockets.ConnectionClosed:
        print(f"❌ WebSocket disconnected: {client_addr}")
    except Exception as e:
        print(f"❌ Handler error: {e}")
    finally:
        print(f"🔌 Connection closed: {client_addr}")

# ======================== MAIN SERVER ========================
async def main():
    """Start all servers and background tasks"""
    print("\n" + "=" * 70)
    print("🚀 IPESTCONTROL STREAMING SERVER")
    print("=" * 70)
    print(f"📍 WebSocket:  ws://{WS_HOST}:{WS_PORT}")
    print(f"📍 HTTP API:   http://{WS_HOST}:{HTTP_PORT}")
    print(f"🎯 Model:      {current_model_cfg.get('name')}")
    print(f"📺 Resolution: {RESOLUTION}  FPS: {FPS}  Quality: {JPEG_QUALITY}%")
    
    if battery_cache['available']:
        charge_status = "⚡Charging" if battery_cache['is_charging'] else "🔌Discharging"
        print(f"🔋 Battery:    {battery_cache['percentage']}% "
              f"{battery_cache['voltage']}V {charge_status}")
    else:
        print("🔋 Battery:    Not available")
    
    print(f"🔁 Flip:       {FLIP_MODE}")
    print("=" * 70 + "\n")

    # Start background tasks
    asyncio.create_task(config_watcher(poll_interval=2.0))
    asyncio.create_task(battery_updater(update_interval=30.0))

    # Setup HTTP server
    app = web.Application()
    app.router.add_get('/status', http_status)
    app.router.add_get('/battery', http_battery)
    app.router.add_get('/metadata', http_metadata)
    app.router.add_get('/video_feed', http_video_feed)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, WS_HOST, HTTP_PORT)
    await site.start()
    print(f"✅ HTTP server started on port {HTTP_PORT}")

    # Start WebSocket server
    async with websockets.serve(websocket_handler, WS_HOST, WS_PORT):
        print(f"✅ WebSocket server started on port {WS_PORT}")
        print("\n🟢 Server ready! Waiting for connections...\n")
        await asyncio.Future()  # Run forever

# ======================== ENTRY POINT ========================
if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user")
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        try:
            picam2.stop()
            print("✅ Camera stopped gracefully")
        except:
            pass
