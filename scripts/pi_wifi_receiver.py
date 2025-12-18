#!/usr/bin/env python3
"""
Raspberry Pi 5 WiFi Receiver - FIXED JSON SPACING & STATUS
"""

import serial
import json
import subprocess
import time
import glob
import sys
import os

BAUD = 115200
# ✅ PATHS
BASE_DIR = "/home/yohan/rat_detection/scripts"
STREAM_PATH = os.path.join(BASE_DIR, "stream_final_1.py")
PYTHON_EXE = "/home/yohan/yolo_object/bin/python3"

def find_serial_port():
    candidates = glob.glob('/dev/ttyUSB*') + glob.glob('/dev/ttyACM*')
    if candidates:
        print(f"✓ Found: {candidates[0]}")
    return candidates[0] if candidates else None

def open_serial():
    print("=" * 60)
    print("🐀 WiFi Receiver - Ready")
    print("=" * 60)
    while True:
        port = find_serial_port()
        if port:
            try:
                print(f'📡 Opening: {port}')
                ser = serial.Serial(port, BAUD, timeout=1)
                ser.reset_input_buffer()
                ser.reset_output_buffer()
                time.sleep(2)
                print('✓ Connected')
                return ser
            except Exception as e:
                print(f'✗ Failed: {e}')
        else:
            print('⏳ Waiting for ESP32...')
        time.sleep(2)

def send(ser, obj):
    try:
        # ⭐ CRITICAL FIX: separators=(',', ':') removes spaces
        # This ensures ESP32 sees {"status":"connected"} not {"status": "connected"}
        msg = json.dumps(obj, separators=(',', ':')) 
        ser.write((msg + '\n').encode())
        ser.flush()
        print(f'📤 TX: {msg}')
        return True
    except Exception as e:
        print(f'✗ TX fail: {e}')
        return False

def nmcli_list_saved():
    try:
        out = subprocess.check_output(['nmcli', '-t', '-f', 'NAME,TYPE', 'connection'], stderr=subprocess.DEVNULL).decode()
        saved = []
        for line in out.splitlines():
            if ':802-11-wireless' in line or ':wifi' in line:
                name = line.split(':')[0]
                if name:
                    saved.append(name)
        return saved
    except:
        return []

def nmcli_connected_ssid():
    try:
        out = subprocess.check_output(['nmcli', '-t', '-f', 'ACTIVE,SSID', 'dev', 'wifi'], stderr=subprocess.DEVNULL).decode()
        for line in out.splitlines():
            if line.startswith('yes:'):
                return line.split(':', 1)[1].strip()
    except:
        pass
    return ''

def nmcli_scan_available(limit=30):
    try:
        subprocess.run(['sudo', 'nmcli', 'dev', 'wifi', 'rescan'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        time.sleep(1)
        out = subprocess.check_output(['nmcli', '-t', '-f', 'SSID,SECURITY,SIGNAL', 'dev', 'wifi'], stderr=subprocess.DEVNULL).decode()
        nets = []
        seen = set()
        for line in out.splitlines():
            parts = line.split(':')
            if len(parts) >= 3 and parts[0] and parts[0] not in seen:
                nets.append({'ssid': parts[0], 'sec': parts[1] or 'OPEN', 'str': parts[2] or '0'})
                seen.add(parts[0])
                if len(nets) >= limit:
                    break
        return nets
    except:
        return []

def get_ip_address():
    try:
        return subprocess.check_output(['hostname', '-I']).decode().strip().split()[0]
    except:
        return 'No IP'

def try_connect_network(ssid, pwd):
    print(f'\n🔄 Connecting to: {ssid}')
    try:
        subprocess.run(['sudo', 'nmcli', 'connection', 'delete', ssid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except:
        pass
    cmd = ['sudo', 'nmcli', 'dev', 'wifi', 'connect', ssid] + (['password', pwd] if pwd else [])
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode == 0 or 'successfully activated' in result.stdout.decode().lower():
            print(f'✓ Connected')
            time.sleep(2)
            return True, f'Connected! IP: {get_ip_address()}'
        else:
            err = result.stderr.decode().strip() or result.stdout.decode().strip()
            if 'Secrets were required' in err:
                return False, 'Wrong password'
            elif 'No network with SSID' in err:
                return False, 'Network not found'
            else:
                return False, 'Connection failed'
    except subprocess.TimeoutExpired:
        return False, 'Timeout'
    except Exception as e:
        return False, str(e)

def handle_forget(ser, ssid):
    print(f'\n🗑️  Forget: {ssid}')
    try:
        out = subprocess.check_output(['nmcli', '-t', '-f', 'NAME,UUID,TYPE', 'connection', 'show'], stderr=subprocess.DEVNULL).decode()
        deleted = []
        for line in out.splitlines():
            parts = line.split(':')
            if len(parts) >= 3 and ('802-11-wireless' in parts[2] or 'wifi' in parts[2]) and parts[0] == ssid:
                subprocess.run(['sudo', 'nmcli', 'connection', 'delete', parts[1]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                deleted.append(parts[0])
        if deleted:
            send(ser, {'status': 'forget_ok', 'ssid': ssid})
        else:
            send(ser, {'status': 'forget_fail', 'ssid': ssid, 'reason': 'Not found'})
    except Exception as e:
        send(ser, {'status': 'forget_fail', 'ssid': ssid, 'reason': str(e)})

# ⭐ UPDATED STATUS HANDLER
def handle_status_request(ser):
    # Don't print here to keep logs clean, or print only if needed
    ssid = nmcli_connected_ssid()
    
    if ssid:
        ip = get_ip_address()
        # This sends {"status":"connected","ssid":"...","ip":"..."}
        send(ser, {'status': 'connected', 'ssid': ssid, 'ip': ip})
    else:
        send(ser, {'status': 'disconnected'})

def is_stream_running():
    try:
        return subprocess.run(['pgrep', '-f', 'stream_final_1.py'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).returncode == 0
    except:
        return False

def start_stream():
    if not os.path.exists(STREAM_PATH):
        return False
    if is_stream_running():
        return True
    try:
        subprocess.Popen([PYTHON_EXE, STREAM_PATH], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=BASE_DIR)
        time.sleep(5)
        return is_stream_running()
    except Exception as e:
        print(f"❌ Start failed: {e}")
        return False

def handle_credentials(ser, ssid, pwd):
    print(f'\n🔐 Creds: {ssid}')
    send(ser, {'status': 'configuring'})
    success, info = try_connect_network(ssid, pwd)
    if success:
        ip = get_ip_address()
        send(ser, {'status': 'connected', 'ssid': ssid, 'ip': ip})
        time.sleep(3)
        if start_stream():
            send(ser, {'status': 'streaming', 'ssid': ssid, 'ip': ip})
            print(f'✅ Done: {ssid} @ {ip}')
        else:
            send(ser, {'status': 'warning', 'ssid': ssid, 'ip': ip})
    else:
        send(ser, {'status': 'failed', 'ssid': ssid, 'reason': info})

def main():
    ser = open_serial()
    print('\n✓ Ready\n')
    buf = ""
    err_count = 0
    
    while True:
        try:
            try:
                has_data = ser.in_waiting > 0
            except (OSError, serial.SerialException) as e:
                print(f'\n⚠ USB Error: {e}')
                try:
                    ser.close()
                except:
                    pass
                time.sleep(3)
                ser = open_serial()
                buf = ""
                continue
            
            if has_data:
                try:
                    chunk = ser.read(ser.in_waiting).decode(errors='ignore')
                    buf += chunk
                    while '\n' in buf:
                        line, buf = buf.split('\n', 1)
                        line = line.strip()
                        if line:
                            try:
                                data = json.loads(line)
                                t = data.get('type', '')
                                if t == 'cred':
                                    handle_credentials(ser, data.get('ssid', ''), data.get('pass', ''))
                                elif t == 'forget':
                                    handle_forget(ser, data.get('ssid', ''))
                                elif t == 'status_request':
                                    handle_status_request(ser)
                            except:
                                pass
                    err_count = 0
                except Exception:
                    err_count += 1
            time.sleep(0.1)
        except KeyboardInterrupt:
            sys.exit(0)
        except Exception:
            time.sleep(1)

if __name__ == '__main__':
    main()
