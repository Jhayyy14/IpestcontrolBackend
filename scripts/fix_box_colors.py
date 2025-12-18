#!/usr/bin/env python3
"""
Fix bounding box colors in stream_final_1.py
Changes from confidence-based to class-based colors
"""

import re

script_path = "/home/yohan/rat_detection/scripts/stream_final_1.py"

print("🔧 Updating bounding box color logic...")

with open(script_path, 'r') as f:
    content = f.read()

# Find the box drawing section
old_pattern = r"color = \(0, 0, 255\) if is_high else \(0, 255, 0\)  # RED/GREEN"

new_code = """# Class-based color logic
    RAT_CLASSES = ['rat', 'mouse', 'rodent', 'item']
    PERSON_CLASS = ['person', 'human']
    
    class_name_lower = class_name.lower()
    
    if any(rat in class_name_lower for rat in RAT_CLASSES):
        # RAT - RED (intensity based on confidence)
        if is_high:
            color = (0, 0, 255)      # Bright RED
            thickness = 4
        else:
            color = (0, 0, 200)      # Dark RED
            thickness = 3
    elif any(person in class_name_lower for person in PERSON_CLASS):
        # PERSON - YELLOW
        color = (0, 255, 255)        # YELLOW
        thickness = 2
    else:
        # OTHER - GREEN
        color = (0, 255, 0)          # GREEN
        thickness = 2"""

if old_pattern in content:
    content = re.sub(
        r"color = \(0, 0, 255\) if is_high else \(0, 255, 0\).*",
        new_code,
        content
    )
    
    # Also update the rectangle drawing to use variable thickness
    content = re.sub(
        r"cv2\.rectangle\(frame_bgr, \(x1, y1\), \(x2, y2\), color, 3\)",
        "cv2.rectangle(frame_bgr, (x1, y1), (x2, y2), color, thickness)",
        content
    )
    
    with open(script_path, 'w') as f:
        f.write(content)
    
    print("✅ Updated successfully!")
    print("\n🎨 New color scheme:")
    print("  🔴 RED (bright)    = Rat/Mouse/Item (high confidence)")
    print("  🔴 RED (dark)      = Rat/Mouse/Item (low confidence)")
    print("  🟡 YELLOW          = Person")
    print("  🟢 GREEN           = Other objects")
else:
    print("⚠️  Pattern not found. Manual edit required.")

print("\n🔄 Restart stream to apply changes:")
print("   sudo systemctl restart wifi-watcher. service")
