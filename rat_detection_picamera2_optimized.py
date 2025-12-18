import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO
import libcamera

print("🐀 Starting Night Vision Rat Detection Server...")

# Configuration optimized for low-light IR camera
CONFIG = {
    'resolution': (640, 480),
    'model': '/home/yohan/rat_detection/best.torchscript',
    'confidence': 0.4,  # Lower confidence for low-light conditions
    'fps_target': 10,   # Lower FPS for better exposure in dark
}

# Initialize camera with night vision settings
print("🔧 Initializing Night Vision Camera...")
picam2 = None
try:
    picam2 = Picamera2()
    
    # Night vision optimized configuration
    config = picam2.create_video_configuration(
        main={
            "size": CONFIG['resolution'], 
            "format": "RGB888"
        },
        controls={
            # Exposure settings for low light
            "ExposureTime": 30000,        # Longer exposure (microseconds)
            "AnalogueGain": 4.0,          # Higher gain for low light
            "AeEnable": False,            # Disable auto-exposure for consistent results
            "AwbEnable": False,           # Disable auto white balance (IR doesn't need color)
            "Brightness": 0.1,            # Slightly brighter
            "Contrast": 1.2,              # Higher contrast for better edge detection
            "NoiseReductionMode": libcamera.controls.draft.NoiseReductionModeEnum.HighQuality,
        },
        transform=libcamera.Transform(hflip=0, vflip=0)  # Adjust if camera is mounted upside down
    )
    
    picam2.configure(config)
    picam2.start()
    
    # Allow camera to adjust to low light
    time.sleep(2)
    print("✅ Night Vision Camera initialized successfully!")
    camera_type = "night_vision"
    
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

def enhance_night_vision(frame):
    """Enhance low-light IR images for better detection"""
    # Convert to grayscale for IR processing (IR cameras often work better in mono)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    
    # Apply contrast enhancement
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
    enhanced = clahe.apply(gray)
    
    # Convert back to BGR for YOLO
    enhanced_bgr = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
    
    return enhanced_bgr

def adjust_detection_confidence(frame):
    """Dynamically adjust confidence based on lighting conditions"""
    # Calculate image brightness
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = np.mean(gray)
    
    # Lower confidence threshold in darker conditions
    if brightness < 50:  # Very dark
        return 0.3
    elif brightness < 100:  # Dark
        return 0.4
    else:  # Normal light
        return CONFIG['confidence']

async def handle_client(websocket):
    print("🎥 Client connected - Night Vision Mode")
    frame_count = 0
    rat_detection_count = 0
    
    try:
        while True:
            start_time = time.time()
            frame_count += 1
            
            # Capture frame
            if picam2 is not None:
                frame = picam2.capture_array()
                
                # Convert RGB to BGR for OpenCV
                frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                
                # Enhance for night vision
                enhanced_frame = enhance_night_vision(frame)
            else:
                # Create test frame
                enhanced_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(enhanced_frame, "NIGHT VISION MODE", (50, 240), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            
            # Dynamic confidence adjustment
            current_confidence = adjust_detection_confidence(enhanced_frame)
            
            # Run detection every few frames
            detections = []
            if model is not None and frame_count % 2 == 0:  # More frequent detection
                results = model(enhanced_frame, imgsz=320, conf=current_confidence, verbose=False)
                
                if results[0].boxes is not None:
                    for box in results[0].boxes:
                        if box.conf[0] >= current_confidence:
                            detections.append({
                                'class': "rat",
                                'confidence': float(box.conf[0])
                            })
                            rat_detection_count += 1
                            
                            # Draw bounding box
                            x1, y1, x2, y2 = map(int, box.xyxy[0])
                            cv2.rectangle(enhanced_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                            label = f"RAT {box.conf[0]:.2f}"
                            cv2.putText(enhanced_frame, label, (x1, y1-10), 
                                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # Add night vision status text
            cv2.putText(enhanced_frame, f"NIGHT VISION - IR", (10, 30), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.putText(enhanced_frame, f"Conf: {current_confidence:.1f}", (10, 60), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            if detections:
                cv2.putText(enhanced_frame, f"RATS: {len(detections)}", (10, 90), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            
            # Encode and send
            _, jpeg_data = cv2.imencode('.jpg', enhanced_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            
            await websocket.send(json.dumps({
                'detections': detections,
                'frame_count': frame_count,
                'fps': 10.0,
                'mode': camera_type,
                'total_rat_detections': rat_detection_count,
                'confidence_threshold': current_confidence
            }))
            
            await websocket.send(jpeg_data.tobytes())
            
            # Print night vision stats
            if frame_count % 30 == 0:
                gray = cv2.cvtColor(enhanced_frame, cv2.COLOR_BGR2GRAY)
                brightness = np.mean(gray)
                status = f"🐀 {len(detections)} rats" if detections else "No rats"
                print(f"🌙 Frame {frame_count} | Brightness: {brightness:.0f} | {status} | Conf: {current_confidence:.1f}")
            
            # Control FPS for low light
            frame_time = time.time() - start_time
            await asyncio.sleep(max(0, 1/CONFIG['fps_target'] - frame_time))
            
    except Exception as e:
        print(f"❌ Client error: {e}")

async def main():
    print("🚀 Night Vision Server running on ws://0.0.0.0:8765")
    print("🌙 IR Camera Mode: Optimized for low-light rat detection")
    async with websockets.serve(handle_client, "0.0.0.0", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Night Vision Server stopped")
    finally:
        if picam2:
            picam2.stop()
