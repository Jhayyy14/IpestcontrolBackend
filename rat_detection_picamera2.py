import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO

print("🐀 Starting Raspberry Pi Camera Rat Detection Server...")

# Configuration
CONFIG = {
    'resolution': (640, 480),
    'model': '/home/yohan/rat_detection/best.torchscript',
    'confidence': 0.6,
    'fps_target': 15
}

# Initialize camera
print("🔧 Initializing Raspberry Pi Camera...")
picam2 = None
try:
    picam2 = Picamera2()
    config = picam2.create_video_configuration(
        main={"size": CONFIG['resolution'], "format": "RGB888"}
    )
    picam2.configure(config)
    picam2.start()
    print("✅ Raspberry Pi Camera initialized successfully!")
    camera_type = "picamera2"
except Exception as e:
    print(f"❌ Camera initialization failed: {e}")
    picam2 = None
    camera_type = "no_camera"

# Load model
print("🐀 Loading rat detection model...")
try:
    model = YOLO(CONFIG['model'])
    print("✅ Model loaded successfully!")
except Exception as e:
    print(f"❌ Model error: {e}")
    model = None

async def handle_client(websocket):
    print("🎥 Client connected")
    frame_count = 0
    rat_detection_count = 0
    
    try:
        while True:
            start_time = time.time()
            frame_count += 1
            
            # Capture frame
            if picam2 is not None:
                frame = picam2.capture_array()
                # Convert BGR to RGB if needed
                if frame.shape[2] == 3:
                    frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            else:
                # Create test frame
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(frame, "Raspberry Pi Camera Active", (50, 240), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            
            # Run detection every few frames
            detections = []
            if model is not None and frame_count % 3 == 0:
                results = model(frame, imgsz=320, conf=CONFIG['confidence'], verbose=False)
                
                if results[0].boxes is not None:
                    for box in results[0].boxes:
                        if box.conf[0] >= CONFIG['confidence']:
                            detections.append({
                                'class': "rat",
                                'confidence': float(box.conf[0])
                            })
                            rat_detection_count += 1
                            
                            # Draw bounding box
                            x1, y1, x2, y2 = map(int, box.xyxy[0])
                            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                            label = f"RAT {box.conf[0]:.2f}"
                            cv2.putText(frame, label, (x1, y1-10), 
                                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # Add status text
            cv2.putText(frame, f"Mode: {camera_type.upper()}", (10, 30), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            if detections:
                cv2.putText(frame, f"Rats: {len(detections)}", (10, 60), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Encode and send
            _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            
            await websocket.send(json.dumps({
                'detections': detections,
                'frame_count': frame_count,
                'fps': 15.0,
                'mode': camera_type,
                'total_rat_detections': rat_detection_count
            }))
            
            await websocket.send(jpeg_data.tobytes())
            
            # Control FPS
            frame_time = time.time() - start_time
            await asyncio.sleep(max(0, 1/CONFIG['fps_target'] - frame_time))
            
    except Exception as e:
        print(f"❌ Client error: {e}")

async def main():
    print("🚀 Server running on ws://0.0.0.0:8765")
    async with websockets.serve(handle_client, "0.0.0.0", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Server stopped")
    finally:
        if picam2:
            picam2.stop()
