import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO

print("🐀 Starting Continuous Detection Rat Detection Server...")

CONFIG = {
    'resolution': (640, 480),
    'model': '/home/yohan/rat_detection/best.torchscript',
    'confidence': 0.6,
    'fps_target': 10,
    'detection_interval': 1,
}

# Camera initialization
picam2 = Picamera2()
config = picam2.create_video_configuration(
    main={"size": CONFIG['resolution'], "format": "RGB888"}
)
picam2.configure(config)
picam2.start()
time.sleep(2)

# Model loading
model = YOLO(CONFIG['model'])

async def handle_client(websocket):
    frame_count = 0
    rat_detection_count = 0
    last_boxes = []
    
    while True:
        frame_count += 1
        
        # Capture frame
        frame = picam2.capture_array()
        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        
        # Auto day/night mode detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = np.mean(gray)
        current_mode = "day" if brightness > 100 else "night"
        current_confidence = 0.6 if current_mode == "day" else 0.4
        
        # Run detection every frame
        current_detections = []
        if model is not None:
            results = model(frame, imgsz=320, conf=current_confidence, verbose=False)
            
            if results[0].boxes is not None:
                last_boxes = []
                for box in results[0].boxes:
                    if box.conf[0] >= current_confidence:
                        current_detections.append({
                            'class': "rat",
                            'confidence': float(box.conf[0])
                        })
                        rat_detection_count += 1
                        
                        # Store box coordinates
                        x1, y1, x2, y2 = map(int, box.xyxy[0])
                        last_boxes.append({
                            'coords': (x1, y1, x2, y2),
                            'confidence': float(box.conf[0])
                        })
        
        # Draw persistent bounding boxes
        for box_info in last_boxes:
            x1, y1, x2, y2 = box_info['coords']
            confidence = box_info['confidence']
            
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            label = f"RAT {confidence:.2f}"
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0]
            cv2.rectangle(frame, (x1, y1-label_size[1]-10), 
                        (x1+label_size[0], y1), (0, 255, 0), -1)
            cv2.putText(frame, label, (x1, y1-5), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Add status overlay
        mode_color = (255, 255, 0) if current_mode == "day" else (0, 255, 255)
        cv2.putText(frame, f"MODE: {current_mode.upper()}", (10, 30), 
                  cv2.FONT_HERSHEY_SIMPLEX, 0.7, mode_color, 2)
        cv2.putText(frame, f"Brightness: {brightness:.0f}", (10, 60), 
                  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        if current_detections:
            cv2.putText(frame, f"RATS: {len(current_detections)}", (10, 90), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Encode and stream
        _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        
        await websocket.send(json.dumps({
            'detections': current_detections,
            'frame_count': frame_count,
            'fps': CONFIG['fps_target'],
            'mode': current_mode,
            'total_rat_detections': rat_detection_count,
            'brightness': brightness
        }))
        
        await websocket.send(jpeg_data.tobytes())
        
        if frame_count % 30 == 0:
            status = f"🐀 {len(current_detections)} rats" if current_detections else "No rats"
            print(f"📹 Frame {frame_count} | Mode: {current_mode} | Brightness: {brightness:.0f} | {status}")

async def main():
    async with websockets.serve(handle_client, "0.0.0.0", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())