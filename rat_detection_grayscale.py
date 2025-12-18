import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO

print("🐀 Starting IR-Optimized Rat Detection Server...")

# Configuration
CONFIG = {
    'resolution': (640, 480),
    'model': '/home/yohan/rat_detection/best.torchscript',
    'confidence': 0.65,  # Lowered for IR
    'fps_target': 10,
    'detection_interval': 1,
}

def is_likely_rat(box, frame_shape):
    """Filter detections to reduce false positives"""
    x1, y1, x2, y2 = map(int, box.xyxy[0])
    width = x2 - x1
    height = y2 - y1
    
    min_area = 500
    max_area = 20000
    
    area = width * height
    aspect_ratio = width / height if height > 0 else 0
    
    return (min_area <= area <= max_area and 
            0.5 <= aspect_ratio <= 2.0)

# Initialize camera
print("🔧 Initializing IR Camera...")
picam2 = None
try:
    picam2 = Picamera2()
    config = picam2.create_video_configuration(
        main={"size": CONFIG['resolution'], "format": "RGB888"}
    )
    picam2.configure(config)
    picam2.start()
    time.sleep(2)
    print("✅ IR Camera initialized!")
except Exception as e:
    print(f"❌ Camera error: {e}")
    exit(1)

# Load model
print("🐀 Loading model...")
try:
    model = YOLO(CONFIG['model'])
    print("✅ Model loaded!")
except Exception as e:
    print(f"❌ Model error: {e}")
    model = None

async def handle_client(websocket):
    print("🎥 Client connected")
    frame_count = 0
    rat_detection_count = 0
    last_boxes = []
    
    try:
        while True:
            start_time = time.time()
            frame_count += 1
            
            # Capture frame from IR camera
            frame = picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            
            # Convert to grayscale to match IR characteristics
            gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Convert back to 3-channel for model compatibility
            detection_frame = cv2.cvtColor(gray_frame, cv2.COLOR_GRAY2BGR)
            
            # Detect current mode
            brightness = np.mean(gray_frame)
            current_mode = "day" if brightness > 100 else "night"
            current_confidence = 0.65  # Same for both modes with IR
            
            # Run detection on grayscale-converted frame
            current_detections = []
            if model is not None and frame_count % CONFIG['detection_interval'] == 0:
                # Use the grayscale-converted frame for detection
                results = model(detection_frame, imgsz=320, conf=current_confidence, verbose=False)
                
                if results[0].boxes is not None:
                    last_boxes = []
                    for box in results[0].boxes:
                        if box.conf[0] >= current_confidence and is_likely_rat(box, frame.shape):
                            current_detections.append({
                                'class': "rat",
                                'confidence': float(box.conf[0])
                            })
                            rat_detection_count += 1
                            
                            x1, y1, x2, y2 = map(int, box.xyxy[0])
                            last_boxes.append({
                                'coords': (x1, y1, x2, y2),
                                'confidence': float(box.conf[0])
                            })
                            print(f"✅ Rat detected! Confidence: {box.conf[0]:.2f}")
            
            # Draw on original color frame for display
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
            
            # Add IR-specific status
            mode_color = (255, 255, 0) if current_mode == "day" else (0, 255, 255)
            cv2.putText(frame, f"IR MODE: {current_mode.upper()}", (10, 30), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, mode_color, 2)
            cv2.putText(frame, f"Brightness: {brightness:.0f}", (10, 60), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.putText(frame, "Grayscale Detection", (10, 90), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            if current_detections:
                cv2.putText(frame, f"RATS: {len(current_detections)}", (10, 120), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Encode and send
            _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            
            await websocket.send(json.dumps({
                'detections': current_detections,
                'frame_count': frame_count,
                'fps': CONFIG['fps_target'],
                'mode': f"ir_{current_mode}",
                'total_rat_detections': rat_detection_count,
                'brightness': brightness
            }))
            
            await websocket.send(jpeg_data.tobytes())
            
            if frame_count % 30 == 0:
                status = f"🐀 {len(current_detections)} rats" if current_detections else "No rats"
                print(f"📹 Frame {frame_count} | IR Mode: {current_mode} | Brightness: {brightness:.0f} | {status}")
            
            frame_time = time.time() - start_time
            await asyncio.sleep(max(0, 1/CONFIG['fps_target'] - frame_time))
            
    except Exception as e:
        print(f"❌ Client error: {e}")

async def main():
    print("🚀 IR-Optimized Detection Server running on ws://0.0.0.0:8765")
    print("🎯 Using grayscale conversion for IR camera compatibility")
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
