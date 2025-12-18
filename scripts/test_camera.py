#!/usr/bin/env python3
"""Quick camera test"""

import time
import cv2
from picamera2 import Picamera2

print("Testing camera...")

picam2 = Picamera2()
config = picam2.create_video_configuration(main={"size": (640, 480), "format": "RGB888"})
picam2.configure(config)
picam2.start()

print("✅ Camera started. Capturing 5 frames...")

for i in range(5):
    frame = picam2.capture_array()
    print(f"Frame {i+1}: shape={frame.shape}, dtype={frame.dtype}")
    time.sleep(0.5)

picam2.stop()
print("✅ Camera test complete!")
