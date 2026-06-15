from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO
import cv2
import numpy as np
import threading
import time
import serial
import math

# --- FastAPI App Initialization ---
app = FastAPI()

# --- Model Loading ---
try:
    model = YOLO("best.pt")
except Exception as e:
    print(f"Error loading YOLO model: {e}")
    model = None

# Class labels matching the Phase 2 model
CLASS_NAMES = [
    'Emergency Vehicle',  # Class 0
    'Vehicle 1',          # Class 1
    'Vehicle 2',          # Class 2
    'Vehicle 3',          # Class 3
    'Vehicle 4',          # Class 4
    'Vehicle 5',          # Class 5
    'Vehicle 6',          # Class 6
    'Vehicle 7',          # Class 7
    'Vehicle 8'           # Class 8
]

CONF_THRESHOLD = 0.5

# Serve static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Serial Communication (ESP32 Traffic Controller on COM7) ---
COM_PORT = "COM7"
BAUD_RATE = 115200
ser = None


def connect_serial():
    """Connect to ESP32 traffic controller on COM7."""
    global ser
    try:
        ser = serial.Serial(COM_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)
        print(f"[SERIAL] Connected to {COM_PORT} at {BAUD_RATE} baud")
        return True
    except Exception as e:
        print(f"[SERIAL] Failed to connect to {COM_PORT}: {e}")
        print("[SERIAL] Running without hardware.")
        ser = None
    return False


def send_command(command_str):
    """Sends a command to the ESP32 over serial."""
    global ser
    if ser and ser.is_open:
        try:
            print(f"[SERIAL TX] {command_str}")  # Added logging for outgoing commands
            ser.write((command_str + '\n').encode('utf-8'))
        except Exception as e:
            print(f"[SERIAL TX ERROR] Failed to send {command_str}: {e}")
    else:
        print(f"[SERIAL OFFLINE] Would send: {command_str}")


# --- ESP32-CAM Configuration ---
# Update this IP to match your ESP32-CAM's IP (printed on its Serial Monitor at boot)
ESP32_CAM_IP ="192.168.4.1"
ESP32_CAM_URL = f"http://{ESP32_CAM_IP}/stream"

# --- Global State ---
lock = threading.Lock()

vehicle_counts = {}
emergency_active = False
emergency_message = ""
last_density_sent = 10
last_emergency_trigger = 0  # Cooldown timer to prevent serial spam
camera_connected = False

# Signal state parsed from ESP32 SYNC messages
# Format: SYNC|A:GREEN|B:RED|C:RED|TIME:12
signal_a = "RED"
signal_b = "RED"
signal_c = "RED"
signal_countdown = 0
current_lane = "A"

# Latest annotated frame for streaming to browser
latest_frame = None
frame_lock = threading.Lock()


def parse_sync_message(line):
    """Parse SYNC|A:GREEN|B:RED|C:RED|TIME:12 from ESP32."""
    global signal_a, signal_b, signal_c, signal_countdown, current_lane
    try:
        parts = line.split('|')
        for part in parts:
            if part.startswith('A:'):
                signal_a = part.split(':')[1]
            elif part.startswith('B:'):
                signal_b = part.split(':')[1]
            elif part.startswith('C:'):
                signal_c = part.split(':')[1]
            elif part.startswith('TIME:'):
                signal_countdown = int(part.split(':')[1])
        # Determine current active lane
        if signal_a in ('GREEN', 'YELLOW', 'PRE_GREEN'):
            current_lane = 'A'
        elif signal_b in ('GREEN', 'YELLOW', 'PRE_GREEN'):
            current_lane = 'B'
        elif signal_c in ('GREEN', 'YELLOW', 'PRE_GREEN'):
            current_lane = 'C'
        elif signal_a == 'RED' and signal_b == 'RED' and signal_c == 'RED':
            current_lane = 'EMG_WARN'
    except Exception as e:
        print(f"[SYNC PARSE ERROR] {e}")


class CameraReader:
    def __init__(self, src):
        self.src = src
        self.cap = cv2.VideoCapture(self.src)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Minimize buffer
        self.grabbed, self.frame = self.cap.read()
        self.started = False
        self.read_lock = threading.Lock()

    def start(self):
        if self.started:
            return self
        self.started = True
        self.thread = threading.Thread(target=self.update, daemon=True)
        self.thread.start()
        return self

    def update(self):
        while self.started:
            grabbed, frame = self.cap.read()
            with self.read_lock:
                self.grabbed = grabbed
                self.frame = frame
            time.sleep(0.01)  # Yield CPU so YOLO thread doesn't choke

    def read(self):
        with self.read_lock:
            if self.frame is not None:
                return self.grabbed, self.frame.copy()
            return self.grabbed, None

    def release(self):
        self.started = False
        if hasattr(self, 'thread'):
            self.thread.join()
        self.cap.release()

    def is_opened(self):
        return self.cap.isOpened()


def detection_loop():
    """
    Background thread: captures frames from ESP32-CAM using a dedicated reader thread,
    runs YOLO, sends serial commands, and stores annotated frames for streaming.
    """
    global vehicle_counts, emergency_active, emergency_message
    global last_density_sent, inferred_density_time, lane_start_time
    global latest_frame, camera_connected, last_emergency_trigger

    last_emergency_trigger = 0  # Cooldown timer to prevent serial spam

    while True:
        cam_reader = CameraReader(ESP32_CAM_URL)
        if not cam_reader.is_opened():
            print(f"[CAM] Cannot connect to {ESP32_CAM_URL}. Retrying in 5s...")
            camera_connected = False
            time.sleep(5)
            continue

        camera_connected = True
        cam_reader.start()
        print(f"[CAM] Connected to ESP32-CAM at {ESP32_CAM_URL} (Threaded Read)")

        while True:
            success, frame = cam_reader.read()
            if not success or frame is None:
                print("[CAM] Lost connection. Reconnecting...")
                camera_connected = False
                cam_reader.release()
                break

            if not model:
                # No model — just serve raw frame
                with frame_lock:
                    _, buf = cv2.imencode('.jpg', frame)
                    latest_frame = buf.tobytes()
                time.sleep(0.1)
                continue

            # --- Run YOLOv8 Detection ---
            results = model(frame, conf=CONF_THRESHOLD, verbose=False)

            per_class_counts = {}
            has_emergency = False
            emergency_count = 0
            normal_count = 0

            for r in results:
                boxes = r.boxes
                for box in boxes:
                    x1, y1, x2, y2 = box.xyxy[0]
                    x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
                    cls = int(box.cls[0])
                    conf = math.ceil((box.conf[0] * 100)) / 100

                    if cls < len(CLASS_NAMES):
                        label = CLASS_NAMES[cls]
                    else:
                        label = f"Unknown Class {cls}"

                    per_class_counts[label] = per_class_counts.get(label, 0) + 1

                    # Draw bounding box
                    if cls == 0:  # Emergency Vehicle
                        color = (0, 0, 255)  # Red
                        has_emergency = True
                        emergency_count += 1
                        label_text = f"ALERT: {label} {conf}"
                    else:
                        color = (0, 255, 0)  # Green
                        normal_count += 1
                        label_text = f"{label} {conf}"

                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
                    (w, h), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                    cv2.rectangle(frame, (x1, y1 - 25), (x1 + w, y1), color, -1)
                    cv2.putText(frame, label_text, (x1, y1 - 5),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

            # Store annotated frame
            with frame_lock:
                _, buf = cv2.imencode('.jpg', frame)
                latest_frame = buf.tobytes()

            # Update global counts
            total_vehicles = sum(per_class_counts.values())
            with lock:
                vehicle_counts = per_class_counts

            # --- Send serial commands to ESP32 ---
            
            current_time = time.time()

            # Emergency logic with 40-second debouncing cooldown
            if has_emergency and (current_time - last_emergency_trigger > 40):
                emergency_active = True
                last_emergency_trigger = current_time
                emergency_message = "ALERT..! Emergency Vehicle Approaching"
                send_command("EMB_B_ON")

            # Clear the UI alert only if the ambulance is gone and 15 seconds have passed
            if not has_emergency and emergency_active and (current_time - last_emergency_trigger > 15):
                emergency_active = False
                emergency_message = ""

            # Density command
            if not emergency_active:
                new_density = 20 if total_vehicles >= 5 else 10
                if new_density != last_density_sent:
                    send_command(f"DENSITY:{new_density}")
                    last_density_sent = new_density

            # Small delay to avoid hammering CPU
            time.sleep(0.1)

        time.sleep(2)  # Brief pause before reconnect attempt


def serial_reader_thread():
    """Background thread that reads and parses serial output from ESP32."""
    global ser
    while True:
        if ser and ser.is_open:
            try:
                if ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        # Parse SYNC messages for signal state
                        if line.startswith('SYNC|'):
                            parse_sync_message(line)
            except (PermissionError, OSError):
                # Serial port lost — try to reconnect
                print("[SERIAL] Connection lost. Reconnecting in 3s...")
                ser = None
                time.sleep(3)
                connect_serial()
            except Exception as e:
                print(f"[SERIAL RX ERROR] {e}")
        time.sleep(0.05)


def generate_mjpeg():
    """Generator that yields MJPEG frames for the browser."""
    while True:
        with frame_lock:
            frame_data = latest_frame
        if frame_data is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_data + b'\r\n')
        time.sleep(0.05)


# --- Startup ---
connect_serial()
threading.Thread(target=detection_loop, daemon=True).start()
threading.Thread(target=serial_reader_thread, daemon=True).start()


# --- API Endpoints ---
@app.get("/", response_class=HTMLResponse)
def index():
    """Serves the main HTML page."""
    with open("index.html") as f:
        return HTMLResponse(content=f.read())


@app.get("/video_feed")
def video_feed():
    """Serves the annotated MJPEG stream from ESP32-CAM."""
    return StreamingResponse(
        generate_mjpeg(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.get("/signal_status")
def get_signal_status():
    """Provides signal state parsed from ESP32 SYNC messages, with Yellow light inference."""
    with lock:
        counts_copy = vehicle_counts.copy()

    total = sum(counts_copy.values())

    return {
        "vehicle_counts": counts_copy,
        "total_vehicles": total,
        "signal_1": {"color": signal_a.capitalize(), "state": signal_a.lower()},
        "signal_2": {"color": signal_b.capitalize(), "state": signal_b.lower()},
        "signal_3": {"color": signal_c.capitalize(), "state": signal_c.lower()},
        "current_lane": current_lane,
        "countdown": signal_countdown,
        "emergency_active": emergency_active,
        "emergency_message": emergency_message,
        "serial_connected": ser is not None and ser.is_open,
        "camera_connected": camera_connected,
        "last_density": last_density_sent
    }


# --- Main Execution ---
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
