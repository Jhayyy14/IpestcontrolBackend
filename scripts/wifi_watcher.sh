#!/bin/bash

VENV_PATH="/home/yohan/yolo_object"
STREAM_SCRIPT="/home/yohan/rat_detection/scripts/stream_final_1.py"
LOG_FILE="/home/yohan/rat_detection/logs/wifi_watcher.log"
CHECK_INTERVAL=10

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

is_online() {
    if ping -c 1 -W 2 8.8.8.8 >/dev/null 2>&1; then
        return 0
    else
        return 1
    fi
}

is_stream_running() {
    pgrep -f "stream_final_1.py" >/dev/null 2>&1
}

start_stream() {
    if is_stream_running; then
        log "✓ Stream already running"
        return 0
    fi
    
    log "🚀 Starting stream_final_1.py with virtual environment..."
    log "   Using Python: $VENV_PATH/bin/python3"
    cd /home/yohan/rat_detection/scripts
    
    # ✅ CRITICAL: Use virtual environment Python
    nohup "$VENV_PATH/bin/python3" "$STREAM_SCRIPT" >> "$LOG_FILE" 2>&1 &
    sleep 3
    
    if is_stream_running; then
        log "✅ Stream started successfully (PID: $(pgrep -f stream_final_1.py))"
        return 0
    else
        log "❌ Failed to start stream"
        return 1
    fi
}

stop_stream() {
    if ! is_stream_running; then
        log "✓ Stream already stopped"
        return 0
    fi
    
    log "⏹️  Stopping stream..."
    pkill -f "stream_final_1.py"
    sleep 2
    
    if ! is_stream_running; then
        log "✅ Stream stopped"
        return 0
    else
        log "⚠️  Force killing stream..."
        pkill -9 -f "stream_final_1.py"
        sleep 1
        log "✅ Stream force stopped"
        return 0
    fi
}

log "=============================================="
log "🐀 WiFi Watcher Started"
log "=============================================="
log "📍 Virtual env: $VENV_PATH"
log "📍 Python: $VENV_PATH/bin/python3"
log "📍 Stream script: $STREAM_SCRIPT"
log "🕐 Check interval: ${CHECK_INTERVAL}s"
log "=============================================="

# Check prerequisites
if [ ! -d "$VENV_PATH" ]; then
    log "❌ Virtual environment not found: $VENV_PATH"
    exit 1
fi

if [ ! -f "$VENV_PATH/bin/python3" ]; then
    log "❌ Python not found: $VENV_PATH/bin/python3"
    exit 1
fi

if [ ! -f "$STREAM_SCRIPT" ]; then
    log "❌ Stream script not found: $STREAM_SCRIPT"
    exit 1
fi

log "✅ All prerequisites OK"

WAS_ONLINE=false

while true; do
    if is_online; then
        if [ "$WAS_ONLINE" = false ]; then
            log "🌐 Internet connected!"
            WAS_ONLINE=true
        fi
        
        if ! is_stream_running; then
            log "⚠️  Stream not running, starting..."
            start_stream
        fi
    else
        if [ "$WAS_ONLINE" = true ]; then
            log "📡 Internet lost!"
            WAS_ONLINE=false
            stop_stream
        fi
    fi
    
    sleep "$CHECK_INTERVAL"
done
