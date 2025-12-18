#!/bin/bash
# Model Switcher - Changes active YOLO model
# Hot-reloads without restarting stream

CONFIG_FILE="/home/yohan/rat_detection/config/model_config.json"

if [ -z "$1" ]; then
    echo "Usage: switch_model.sh <model_id>"
    echo ""
    echo "Available models:"
    echo "  1 - Custom TorchScript (Best)"
    echo "  2 - YOLOv8m (Medium)"
    echo "  3 - YOLOv8n (Nano)"
    echo "  4 - YOLOv8s (Small)"
    echo "  5 - Vaxel Rat Detector"
    echo ""
    echo "Example: switch_model.sh 1"
    exit 1
fi

MODEL_ID=$1

# Validate model ID
if ! [[ "$MODEL_ID" =~ ^[1-5]$ ]]; then
    echo "❌ Invalid model ID. Must be 1-5."
    exit 1
fi

# Check if config exists
if [ ! -f "$CONFIG_FILE" ]; then
    echo "❌ Config file not found: $CONFIG_FILE"
    exit 1
fi

# Get current model
CURRENT_ID=$(jq -r '.active_model_id' "$CONFIG_FILE")
echo "Current model: $CURRENT_ID"

if [ "$MODEL_ID" == "$CURRENT_ID" ]; then
    echo "⚠️  Model $MODEL_ID is already active"
    exit 0
fi

# Update config file
echo "🔄 Switching to model $MODEL_ID..."
jq ".active_model_id = $MODEL_ID" "$CONFIG_FILE" > "${CONFIG_FILE}.tmp" && mv "${CONFIG_FILE}.tmp" "$CONFIG_FILE"

# Get model name
MODEL_NAME=$(jq -r ".models[] | select(.id==$MODEL_ID) | .name" "$CONFIG_FILE")

echo "✅ Switched to: $MODEL_NAME"
echo "⏳ Stream will hot-reload in ~2 seconds..."

# Log the change
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Model switched to ID $MODEL_ID ($MODEL_NAME)" >> /home/yohan/rat_detection/logs/model_switches.log

exit 0
