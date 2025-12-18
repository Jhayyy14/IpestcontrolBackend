# rat_detection_browser.py
import asyncio
import websockets
import json
import numpy as np
import time
import cv2
from picamera2 import Picamera2
from ultralytics import YOLO
import socket
from datetime import datetime
import argparse
import os
from pathlib import Path

print("🌐 Starting Browser-Based Rat Detection Server...")

# Configuration
HOSTNAME = "ipestcontrol"

# Force listening on all interfaces
IP_ADDRESS = "0.0.0.0"

CONFIG = {
    'hostname': HOSTNAME,
    'ip_address': IP_ADDRESS,
    'port': 8765,
    'http_port': 8080,
    'resolution': (640, 480),
    'model_path': '/home/yohan/rat_detection/best.torchscript',
    'confidence_day': 0.6,
    'confidence_night': 0.4,
    'fps_target': 10,
    'brightness_threshold': 100,
    'screenshot_dir': 'detections',
    'enable_screenshots': True,
}

# Create screenshot directory
if CONFIG['enable_screenshots']:
    os.makedirs(CONFIG['screenshot_dir'], exist_ok=True)

# Camera initialization
picam2 = Picamera2()
config = picam2.create_video_configuration(
    main={"size": CONFIG['resolution'], "format": "RGB888"}
)
picam2.configure(config)
picam2.start()
time.sleep(2)

# Model loading
try:
    model = YOLO(CONFIG['model_path'])
    print(f"✅ Model loaded: {CONFIG['model_path']}")
except Exception as e:
    print(f"❌ Model error: {e}")
    model = YOLO('yolov8n.pt')

# Global statistics
detection_stats = {
    'total_frames': 0,
    'total_rats': 0,
    'start_time': time.time(),
    'detection_history': [],
}

def save_screenshot(frame, detections):
    """Save screenshot when rats are detected"""
    if not CONFIG['enable_screenshots'] or not detections:
        return
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{CONFIG['screenshot_dir']}/rat_{timestamp}_{len(detections)}.jpg"
    cv2.imwrite(filename, frame)
    print(f"📸 Screenshot saved: {filename}")

def get_html_interface():
    """Return HTML interface for browser"""
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Rat Detection System - {hostname}</title>
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body { 
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                color: #333;
            }
            .container {
                max-width: 1200px;
                margin: 0 auto;
                padding: 20px;
            }
            header {
                background: rgba(255, 255, 255, 0.95);
                padding: 20px;
                border-radius: 15px;
                margin-bottom: 20px;
                box-shadow: 0 10px 30px rgba(0,0,0,0.1);
            }
            .logo {
                display: flex;
                align-items: center;
                gap: 15px;
                margin-bottom: 15px;
            }
            .logo h1 {
                color: #4a5568;
                font-size: 28px;
            }
            .logo span {
                background: #48bb78;
                color: white;
                padding: 5px 15px;
                border-radius: 20px;
                font-size: 14px;
                font-weight: bold;
            }
            .status-bar {
                display: flex;
                gap: 20px;
                flex-wrap: wrap;
                margin-top: 10px;
            }
            .status-item {
                background: #edf2f7;
                padding: 10px 20px;
                border-radius: 10px;
                display: flex;
                align-items: center;
                gap: 10px;
            }
            .status-dot {
                width: 12px;
                height: 12px;
                border-radius: 50%;
                background: #48bb78;
                animation: pulse 2s infinite;
            }
            @keyframes pulse {
                0% { opacity: 1; }
                50% { opacity: 0.5; }
                100% { opacity: 1; }
            }
            .main-content {
                display: grid;
                grid-template-columns: 2fr 1fr;
                gap: 20px;
            }
            @media (max-width: 900px) {
                .main-content { grid-template-columns: 1fr; }
            }
            .video-panel {
                background: rgba(255, 255, 255, 0.95);
                border-radius: 15px;
                padding: 20px;
                box-shadow: 0 10px 30px rgba(0,0,0,0.1);
            }
            .video-container {
                position: relative;
                background: #2d3748;
                border-radius: 10px;
                overflow: hidden;
                margin-bottom: 20px;
            }
            #video-stream {
                width: 100%;
                display: block;
                background: #000;
            }
            .video-overlay {
                position: absolute;
                top: 10px;
                left: 10px;
                right: 10px;
                background: rgba(0, 0, 0, 0.7);
                color: white;
                padding: 10px;
                border-radius: 5px;
                display: flex;
                justify-content: space-between;
                font-size: 14px;
            }
            .controls {
                display: flex;
                gap: 10px;
                margin-top: 10px;
            }
            button {
                padding: 10px 20px;
                border: none;
                border-radius: 8px;
                cursor: pointer;
                font-weight: bold;
                transition: all 0.3s;
            }
            .btn-primary {
                background: #4299e1;
                color: white;
            }
            .btn-primary:hover { background: #3182ce; }
            .btn-success {
                background: #48bb78;
                color: white;
            }
            .btn-success:hover { background: #38a169; }
            .btn-danger {
                background: #f56565;
                color: white;
            }
            .btn-danger:hover { background: #e53e3e; }
            .stats-panel {
                background: rgba(255, 255, 255, 0.95);
                border-radius: 15px;
                padding: 20px;
                box-shadow: 0 10px 30px rgba(0,0,0,0.1);
            }
            .stats-grid {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 15px;
                margin: 20px 0;
            }
            .stat-card {
                background: #f7fafc;
                padding: 15px;
                border-radius: 10px;
                text-align: center;
            }
            .stat-value {
                font-size: 28px;
                font-weight: bold;
                color: #2d3748;
                margin: 10px 0;
            }
            .stat-label {
                color: #718096;
                font-size: 14px;
            }
            .detections-log {
                background: #f7fafc;
                border-radius: 10px;
                padding: 15px;
                margin-top: 20px;
                max-height: 300px;
                overflow-y: auto;
            }
            .detection-item {
                background: white;
                padding: 10px;
                margin-bottom: 10px;
                border-radius: 8px;
                border-left: 4px solid #48bb78;
                display: flex;
                justify-content: space-between;
                align-items: center;
            }
            .detection-time { color: #718096; font-size: 12px; }
            footer {
                text-align: center;
                margin-top: 30px;
                color: rgba(255, 255, 255, 0.8);
                font-size: 14px;
            }
            .loading {
                display: flex;
                justify-content: center;
                align-items: center;
                height: 400px;
                font-size: 18px;
                color: #718096;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <header>
                <div class="logo">
                    <h1>🐀 Rat Detection System</h1>
                    <span>LIVE</span>
                </div>
                <div class="status-bar">
                    <div class="status-item">
                        <div class="status-dot"></div>
                        <div>Connected to: <strong>{hostname}</strong></div>
                    </div>
                    <div class="status-item">
                        <div>📷 Camera: Ready</div>
                    </div>
                    <div class="status-item">
                        <div>🤖 AI Model: Active</div>
                    </div>
                </div>
            </header>

            <div class="main-content">
                <div class="video-panel">
                    <h2>Live Detection Stream</h2>
                    <div class="video-container">
                        <div class="video-overlay">
                            <div>Mode: <span id="mode">Day</span></div>
                            <div>FPS: <span id="fps">--</span></div>
                            <div>Rats: <span id="rat-count">0</span></div>
                        </div>
                        <img id="video-stream" src="" alt="Live Stream">
                        <div class="loading" id="loading">Connecting to stream...</div>
                    </div>
                    <div class="controls">
                        <button class="btn-primary" onclick="takeScreenshot()">📸 Screenshot</button>
                        <button class="btn-success" onclick="toggleDetection()">⏸️ Pause Detection</button>
                        <button class="btn-danger" onclick="emergencyStop()">🛑 Emergency Stop</button>
                    </div>
                </div>

                <div class="stats-panel">
                    <h2>System Statistics</h2>
                    <div class="stats-grid">
                        <div class="stat-card">
                            <div class="stat-value" id="total-frames">0</div>
                            <div class="stat-label">Total Frames</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-value" id="total-rats">0</div>
                            <div class="stat-label">Total Rats Detected</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-value" id="uptime">00:00:00</div>
                            <div class="stat-label">System Uptime</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-value" id="confidence">0.6</div>
                            <div class="stat-label">Confidence</div>
                        </div>
                    </div>
                    
                    <h3>Recent Detections</h3>
                    <div class="detections-log" id="detections-log">
                        <div class="detection-item">
                            <div>Waiting for detections...</div>
                            <div class="detection-time">--:--:--</div>
                        </div>
                    </div>
                </div>
            </div>

            <footer>
                <p>Rat Detection System | Hostname: {hostname} | IP: {ip_address} | Port: {port}</p>
                <p>Powered by Raspberry Pi 5 + YOLO</p>
            </footer>
        </div>

        <script>
            const hostname = '{hostname}';
            const ipAddress = '{ip_address}';
            const port = {port};
            
            let ws;
            let isConnected = false;
            let detectionEnabled = true;
            let lastDetectionTime = null;

            function connectWebSocket() {
                // Try hostname first, then IP as fallback
                let url = `ws://${hostname}:${port}`;
                
                ws = new WebSocket(url);
                
                ws.onopen = function() {
                    console.log('✅ Connected to:', url);
                    isConnected = true;
                    document.getElementById('loading').style.display = 'none';
                    document.getElementById('video-stream').style.display = 'block';
                };
                
                ws.onmessage = function(event) {
                    if (typeof event.data === 'string') {
                        const data = JSON.parse(event.data);
                        updateUI(data);
                    } else {
                        // Binary data (image)
                        const blob = new Blob([event.data], {type: 'image/jpeg'});
                        const url = URL.createObjectURL(blob);
                        document.getElementById('video-stream').src = url;
                    }
                };
                
                ws.onerror = function(error) {
                    console.error('❌ WebSocket error:', error);
                    if (!isConnected) {
                        // Try IP address as fallback
                        setTimeout(() => {
                            console.log('🔄 Trying IP address...');
                            url = `ws://${ipAddress}:${port}`;
                            ws = new WebSocket(url);
                        }, 2000);
                    }
                };
                
                ws.onclose = function() {
                    console.log('🔌 Connection closed');
                    isConnected = false;
                    document.getElementById('loading').style.display = 'flex';
                    document.getElementById('video-stream').style.display = 'none';
                    
                    // Attempt reconnect after 3 seconds
                    setTimeout(connectWebSocket, 3000);
                };
            }
            
            function updateUI(data) {
                if (data.type === 'detection_data') {
                    // Update statistics
                    document.getElementById('total-frames').textContent = data.frame_count.toLocaleString();
                    document.getElementById('total-rats').textContent = data.total_rat_detections.toLocaleString();
                    document.getElementById('fps').textContent = data.fps || '--';
                    document.getElementById('mode').textContent = data.mode.charAt(0).toUpperCase() + data.mode.slice(1);
                    document.getElementById('rat-count').textContent = data.detections.length;
                    document.getElementById('confidence').textContent = data.confidence_threshold.toFixed(2);
                    
                    // Update detection log
                    if (data.detections.length > 0) {
                        const log = document.getElementById('detections-log');
                        const time = new Date().toLocaleTimeString();
                        
                        const detectionItem = document.createElement('div');
                        detectionItem.className = 'detection-item';
                        detectionItem.innerHTML = `
                            <div>🐀 ${data.detections.length} rat(s) detected (${data.detections[0].confidence.toFixed(2)} conf)</div>
                            <div class="detection-time">${time}</div>
                        `;
                        
                        log.insertBefore(detectionItem, log.firstChild);
                        
                        // Keep only last 10 items
                        while (log.children.length > 10) {
                            log.removeChild(log.lastChild);
                        }
                        
                        // Flash notification
                        document.title = `⚠️ ${data.detections.length} RAT(S) DETECTED!`;
                        setTimeout(() => {
                            document.title = 'Rat Detection System';
                        }, 2000);
                    }
                    
                    // Update uptime
                    const uptime = Math.floor((Date.now() / 1000) - data.timestamp);
                    const hours = Math.floor(uptime / 3600).toString().padStart(2, '0');
                    const minutes = Math.floor((uptime % 3600) / 60).toString().padStart(2, '0');
                    const seconds = (uptime % 60).toString().padStart(2, '0');
                    document.getElementById('uptime').textContent = `${hours}:${minutes}:${seconds}`;
                }
            }
            
            function takeScreenshot() {
                const video = document.getElementById('video-stream');
                const canvas = document.createElement('canvas');
                canvas.width = video.videoWidth || 640;
                canvas.height = video.videoHeight || 480;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(video, 0, 0);
                
                const link = document.createElement('a');
                link.download = `rat_detection_${new Date().toISOString().replace(/[:.]/g, '-')}.png`;
                link.href = canvas.toDataURL('image/png');
                link.click();
                
                alert('📸 Screenshot saved!');
            }
            
            function toggleDetection() {
                detectionEnabled = !detectionEnabled;
                const btn = document.querySelector('.btn-success');
                if (detectionEnabled) {
                    btn.textContent = '⏸️ Pause Detection';
                    btn.classList.remove('btn-danger');
                    btn.classList.add('btn-success');
                } else {
                    btn.textContent = '▶️ Resume Detection';
                    btn.classList.remove('btn-success');
                    btn.classList.add('btn-danger');
                }
                
                if (ws && ws.readyState === WebSocket.OPEN) {
                    ws.send(JSON.stringify({
                        type: 'control',
                        command: detectionEnabled ? 'enable_detection' : 'disable_detection'
                    }));
                }
            }
            
            function emergencyStop() {
                if (confirm('🛑 Are you sure you want to stop the detection system?')) {
                    if (ws && ws.readyState === WebSocket.OPEN) {
                        ws.send(JSON.stringify({
                            type: 'control',
                            command: 'emergency_stop'
                        }));
                    }
                    alert('System stopped. Refresh page to restart.');
                }
            }
            
            // Auto-connect on page load
            window.addEventListener('load', connectWebSocket);
            
            // Keep connection alive
            setInterval(() => {
                if (ws && ws.readyState === WebSocket.OPEN) {
                    ws.send(JSON.stringify({type: 'ping'}));
                }
            }, 30000);
        </script>
    </body>
    </html>
    """.format(
        hostname=HOSTNAME,
        ip_address=IP_ADDRESS,
        port=CONFIG['port']
    )

async def handle_websocket(websocket, path):
    """Handle WebSocket connections"""
    client_ip = websocket.remote_address[0] if websocket.remote_address else "Unknown"
    print(f"🌐 Browser connected: {client_ip}")
    
    frame_count = 0
    fps_timer = time.time()
    fps_counter = 0
    
    try:
        # Send initial connection info
        await websocket.send(json.dumps({
            'type': 'connection_info',
            'hostname': HOSTNAME,
            'ip': IP_ADDRESS,
            'message': f'Connected to {HOSTNAME}',
            'timestamp': time.time()
        }))
        
        while True:
            frame_count += 1
            fps_counter += 1
            
            # Calculate FPS
            current_time = time.time()
            current_fps = None
            if current_time - fps_timer >= 1.0:
                current_fps = fps_counter
                fps_counter = 0
                fps_timer = current_time
            
            # Capture frame
            frame = picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            
            # Brightness detection
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            brightness = np.mean(gray)
            
            # Day/night mode
            current_mode = "day" if brightness > CONFIG['brightness_threshold'] else "night"
            current_confidence = CONFIG['confidence_day'] if current_mode == "day" else CONFIG['confidence_night']
            
            # Run detection
            current_detections = []
            if model is not None:
                try:
                    results = model(frame, imgsz=320, conf=current_confidence, verbose=False)
                    
                    if results[0].boxes is not None:
                        for box in results[0].boxes:
                            if box.conf[0] >= current_confidence:
                                x1, y1, x2, y2 = map(int, box.xyxy[0])
                                
                                current_detections.append({
                                    'class': "rat",
                                    'confidence': float(box.conf[0]),
                                    'bbox': [x1, y1, x2, y2],
                                    'area': (x2 - x1) * (y2 - y1)
                                })
                                
                                # Draw bounding box
                                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                                label = f"RAT {box.conf[0]:.2f}"
                                label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                                cv2.rectangle(frame, (x1, y1-label_size[1]-10), 
                                            (x1+label_size[0], y1), (0, 255, 0), -1)
                                cv2.putText(frame, label, (x1, y1-5), 
                                          cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                                
                                # Update stats
                                detection_stats['total_rats'] += 1
                                
                        # Save screenshot if detections found
                        if current_detections:
                            save_screenshot(frame, current_detections)
                            detection_stats['detection_history'].append({
                                'timestamp': time.time(),
                                'count': len(current_detections),
                                'confidence': current_detections[0]['confidence']
                            })
                            
                except Exception as e:
                    print(f"❌ Detection error: {e}")
            
            # Add overlay text
            overlay_color = (255, 255, 0) if current_mode == "day" else (0, 255, 255)
            cv2.putText(frame, f"MODE: {current_mode.upper()}", (10, 30), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, overlay_color, 2)
            cv2.putText(frame, f"RATS: {len(current_detections)}", (10, 60), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0) if current_detections else (255, 255, 255), 2)
            cv2.putText(frame, f"FPS: {current_fps if current_fps else '--'}", (10, 90), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.putText(frame, f"HOST: {HOSTNAME}", (10, 120), 
                      cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 255), 1)
            
            # Encode frame
            _, jpeg_data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            
            # Update stats
            detection_stats['total_frames'] = frame_count
            
            # Send detection data
            await websocket.send(json.dumps({
                'type': 'detection_data',
                'detections': current_detections,
                'frame_count': frame_count,
                'fps': current_fps,
                'mode': current_mode,
                'brightness': float(brightness),
                'confidence_threshold': current_confidence,
                'total_rat_detections': detection_stats['total_rats'],
                'timestamp': time.time(),
            }))
            
            # Send image
            await websocket.send(jpeg_data.tobytes())
            
            # Check for incoming messages
            try:
                message = await asyncio.wait_for(websocket.recv(), timeout=0.001)
                if message:
                    data = json.loads(message)
                    if data.get('type') == 'control':
                        if data.get('command') == 'take_screenshot':
                            save_screenshot(frame, current_detections)
                        elif data.get('command') == 'emergency_stop':
                            print("🛑 Emergency stop requested")
                            break
            except asyncio.TimeoutError:
                pass
            except Exception as e:
                print(f"❌ Message error: {e}")
                
    except websockets.exceptions.ConnectionClosed:
        print(f"🔌 Browser disconnected: {client_ip}")
    except Exception as e:
        print(f"❌ Error with browser {client_ip}: {e}")

async def handle_http(request):
    """Handle HTTP requests (serve HTML interface)"""
    if request.path == '/':
        return websockets.http.Response(
            200,
            body=get_html_interface(),
            headers={'Content-Type': 'text/html'}
        )
    elif request.path == '/stats':
        return websockets.http.Response(
            200,
            body=json.dumps(detection_stats),
            headers={'Content-Type': 'application/json'}
        )
    elif request.path == '/screenshots':
        # Serve list of screenshots
        screenshots = []
        if CONFIG['enable_screenshots']:
            for file in os.listdir(CONFIG['screenshot_dir']):
                if file.endswith('.jpg'):
                    screenshots.append(file)
        return websockets.http.Response(
            200,
            body=json.dumps({'screenshots': screenshots}),
            headers={'Content-Type': 'application/json'}
        )
    else:
        return websockets.http.Response(404, body='Not Found')

async def main():
    """Start both HTTP and WebSocket servers"""
    print("\n" + "="*50)
    print("🌐 RAT DETECTION BROWSER INTERFACE")
    print("="*50)
    print(f"Hostname: {HOSTNAME}")
    print(f"IP Address: {IP_ADDRESS}")
    print(f"WebSocket Port: {CONFIG['port']}")
    print(f"HTTP Interface: http://{HOSTNAME}:8080")
    print(f"HTTP Interface: http://{IP_ADDRESS}:8080")
    print(f"Resolution: {CONFIG['resolution'][0]}x{CONFIG['resolution'][1]}")
    print("="*50)
    print("\n📡 Open your browser and navigate to:")
    print(f"   http://{HOSTNAME}:8080")
    print(f"   or http://{IP_ADDRESS}:8080")
    print("\n🚀 Server running. Press Ctrl+C to stop.\n")
    
    # Start WebSocket server
    ws_server = await websockets.serve(
        handle_websocket,
        IP_ADDRESS,
        CONFIG['port'],
        ping_interval=20,
        ping_timeout=40
    )
    
    # Start HTTP server
    http_server = await websockets.serve(
        handle_http,
        IP_ADDRESS,
        CONFIG['http_port']
    )
    
    # Wait for servers to close
    await asyncio.gather(
        ws_server.wait_closed(),
        http_server.wait_closed()
    )

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n🛑 Server stopped by user")
    except Exception as e:
        print(f"\n❌ Server error: {e}")
    finally:
        print("🔧 Cleaning up...")
        picam2.stop()
        print("✅ Cleanup complete")
