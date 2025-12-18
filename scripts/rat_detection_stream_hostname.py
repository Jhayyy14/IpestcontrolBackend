import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO
import socket

print("🐀 Starting Rat Detection Server with Hostname...")

# Get hostname and IP address
HOSTNAME = "ipestcontrol"
try:
    # Get IP address from hostname
    IP_ADDRESS = socket.gethostbyname(HOSTNAME)
    print(f"✅ Resolved hostname '{HOSTNAME}' to IP: {IP_ADDRESS}")
except socket.gaierror:
    print(f"⚠️  Could not resolve hostname '{HOSTNAME}', using default IP")
    IP_ADDRESS = "0.0.0.0"

CONFIG = {
    'hostname': HOSTNAME,
    'ip_address': IP_ADDRESS,
    'port': 8765,
    'resolution': (640, 480),
    'model_path': '/home/yohan/rat_detection/best.torchscript',
    'confidence_day': 0.6,
    'confidence_night': 0.4,
    'fps_target': 10,
    'brightness_threshold': 100,  # Day/Night threshold
}

# Camera initialization
print("📷 Initializing camera...")
picam2 = Picamera2()
config = picam2.create_video_configuration(
    main={"size": CONFIG['resolution'], "format": "RGB888"}
)
picam2.configure(config)
picam2.start()
time.sleep(2)  # Let camera warm up
print("✅ Camera ready!")

# Model loading
print("🤖 Loading YOLO model...")
try:
    model = YOLO(CONFIG['model_path'])
    print(f"✅ Model loaded from: {CONFIG['model_path']}")
except Exception as e:
    print(f"❌ Model loading failed: {e}")
    print("⚠️  Falling back to YOLOv8n...")
    model = YOLO('yolov8n.pt')

def get_system_info():
    """Get system information including IP addresses"""
    info = {
        'hostname': HOSTNAME,
        'ip_address': IP_ADDRESS,
        'port': CONFIG['port'],
        'model': CONFIG['model_path'].split('/')[-1],
        'resolution': CONFIG['resolution'],
    }
    
    # Try to get all network interfaces
    try:
        import netifaces
        interfaces = {}
        for interface in netifaces.interfaces():
            addrs = netifaces.ifaddresses(interface)
            if netifaces.AF_INET in addrs:
                interfaces[interface] = addrs[netifaces.AF_INET][0]['addr']
        info['network_interfaces'] = interfaces
    except ImportError:
        info['network_interfaces'] = {'primary': IP_ADDRESS}
    
    return info

# --- CHANGED: Removed 'path' argument below ---
async def handle_client(websocket):
    """Handle WebSocket client connection"""
    # Fix for accessing remote address in newer websockets versions
    try:
        client_ip = websocket.remote_address[0] if websocket.remote_address else "Unknown"
    except:
        client_ip = "Unknown"
        
    print(f"🔗 Client connected: {client_ip}")
    
    frame_count = 0
    rat_detection_count = 0
    last_boxes = []
    fps_timer = time.time()
    fps_counter = 0
    
    try:
        # Send system info to client
        system_info = get_system_info()
        await websocket.send(json.dumps({
            'type': 'system_info',
            'data': system_info,
            'message': f"Connected to {HOSTNAME} ({IP_ADDRESS})"
        }))
        
        while True:
            frame_count += 1
            fps_counter += 1
            
            # Calculate FPS every second
            current_time = time.time()
            if current_time - fps_timer >= 1.0:
                current_fps = fps_counter
                fps_counter = 0
                fps_timer = current_time
            else:
                current_fps = None
            
            # Capture frame
            frame = picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            
            # Convert to grayscale for brightness detection
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness = np.mean(gray)
            
            # Auto day/night mode
            current_mode = "day" if brightness > CONFIG['brightness_threshold'] else "night"
            current_confidence = CONFIG['confidence_day'] if current_mode == "day" else CONFIG['confidence_night']
            
            # Run detection
            current_detections = []
            if model is not None:
                try:
                    results = model(frame, imgsz=320, conf=current_confidence, verbose=False)
                    
                    if results[0].boxes is not None:
                        last_boxes = []
                        for box in results[0].boxes:
                            if box.conf[0] >= current_confidence:
                                # Get coordinates
                                x1, y1, x2, y2 = map(int, box.xyxy[0])
                                
                                current_detections.append({
                                    'class': "rat",
                                    'confidence': float(box.conf[0]),
                                    'bbox': [x1, y1, x2, y2],
                                    'area': (x2 - x1) * (y2 - y1)
                                })
                                rat_detection_count += 1
                                
                                last_boxes.append({
                                    'coords': (x1, y1, x2, y2),
                                    'confidence': float(box.conf[0])
                                })
                except Exception as e:
                    print(f"❌ Detection error: {e}")
            
            # Draw bounding boxes
            for box_info in last_boxes:
                x1, y1, x2, y2 = box_info['coords']
                confidence = box_info['confidence']
                
                # Draw rectangle
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                
                # Draw label
                label = f"RAT {confidence:.2f}"
                label_size, baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                cv2.rectangle(frame, (x1, y1-label_size[1]-10), 
                            (x1+label_size[0], y1), (0, 255, 0), -1)
                cv2.putText(frame, label, (x1, y1-5), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            # Add status overlay
            # Mode indicator
            mode_color = (255, 255, 0) if current_mode == "day" else (0, 255, 255)
            cv2.putText(frame, f"MODE: {current_mode.upper()}", (10, 30), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, mode_color, 2)
            
            # Brightness
            cv2.putText(frame, f"Brightness: {brightness:.0f}", (10, 60), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            # Hostname and IP
            cv2.putText(frame, f"Host: {HOSTNAME}", (10, 90), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 255), 1)
            cv2.putText(frame, f"IP: {IP_ADDRESS}", (10, 110), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 255), 1)
            
            # Detection info
            if current_detections:
                cv2.putText(frame, f"RATS: {len(current_detections)}", (10, 140), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # FPS counter
            if current_fps is not None:
                fps_color = (0, 255, 0) if current_fps >= 8 else (0, 165, 255) if current_fps >= 5 else (0, 0, 255)
                cv2.putText(frame, f"FPS: {current_fps}", (frame.shape[1] - 100, 30), 
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, fps_color, 2)
            
            # Frame counter
            cv2.putText(frame, f"Frame: {frame_count}", (frame.shape[1] - 120, 60), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            # Encode frame to JPEG
            _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            
            # Prepare data for client
            data_packet = {
                'type': 'detection_data',
                'detections': current_detections,
                'frame_count': frame_count,
                'fps': current_fps if current_fps else CONFIG['fps_target'],
                'mode': current_mode,
                'brightness': float(brightness),
                'confidence_threshold': current_confidence,
                'total_rat_detections': rat_detection_count,
                'timestamp': time.time(),
                'hostname': HOSTNAME,
                'ip_address': IP_ADDRESS,
            }
            
            # Send JSON data
            await websocket.send(json.dumps(data_packet))
            
            # Send JPEG frame
            await websocket.send(jpeg_data.tobytes())
            
            # Console logging every 30 frames
            if frame_count % 30 == 0:
                status = f"🐀 {len(current_detections)} rats" if current_detections else "No rats"
                print(f"📹 Frame {frame_count} | {status} | Mode: {current_mode} | Brightness: {brightness:.0f} | FPS: {current_fps if current_fps else '--'}")
                
    except websockets.exceptions.ConnectionClosed:
        print(f"🔌 Client disconnected: {client_ip}")
    except Exception as e:
        print(f"❌ Error with client {client_ip}: {e}")

async def main():
    """Main server function"""
    system_info = get_system_info()
    
    print("\n" + "="*50)
    print("🐀 RAT DETECTION SERVER STARTING")
    print("="*50)
    print(f"Hostname: {HOSTNAME}")
    print(f"IP Address: {IP_ADDRESS}")
    print(f"Port: {CONFIG['port']}")
    print(f"Resolution: {CONFIG['resolution'][0]}x{CONFIG['resolution'][1]}")
    print(f"FPS Target: {CONFIG['fps_target']}")
    print("\nNetwork Interfaces:")
    for interface, ip in system_info['network_interfaces'].items():
        print(f"  {interface}: {ip}")
    print("\n📡 WebSocket URLs:")
    print(f"  ws://{HOSTNAME}:{CONFIG['port']}")
    print(f"  ws://{IP_ADDRESS}:{CONFIG['port']}")
    print("="*50)
    print("\n🚀 Server running. Press Ctrl+C to stop.\n")
    
    # Start WebSocket server
    server = await websockets.serve(
        handle_client, 
        IP_ADDRESS,  # Bind to resolved IP
        CONFIG['port'],
        ping_interval=20,
        ping_timeout=40
    )
    
    await server.wait_closed()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n🛑 Server stopped by user")
    except Exception as e:
        print(f"\n❌ Server error: {e}")
    finally:
        print("🔧 Cleaning up...")
        if 'picam2' in locals():
            picam2.stop()
        print("✅ Cleanup complete")
