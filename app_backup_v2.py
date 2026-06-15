from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ultralytics import YOLO
from PIL import Image
import io
import base64
import numpy as np
import threading
import time

# --- FastAPI App Initialization ---
app = FastAPI()

# --- Model Loading ---
# Phase 2 model (best.pt) with 9 classes including Emergency Vehicle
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

# Confidence threshold — detections below this are ignored (prevents misclassification)
CONF_THRESHOLD = 0.3

# Serve static files (like CSS) from the 'static' directory
app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Global State & Configuration ---
lock = threading.Lock()

# Vehicle counts (updated by /predict/ endpoint)
vehicle_counts = {}

# Signal states for 3 signals
# Signal 1 is the primary (camera-facing lane)
# Signals 2 & 3 are coordinated opposite to Signal 1
signal_1 = {"color": "Red", "state": "red", "countdown": 0}
signal_2 = {"color": "Green", "state": "green", "countdown": 0}
signal_3 = {"color": "Green", "state": "green", "countdown": 0}

# Emergency state
emergency_active = False
emergency_message = ""

# Signal timing constants
YELLOW_DURATION = 3
RED_COUNTING_DURATION = 10


def set_signal_1(color, state, cd):
    """Set Signal 1 state and coordinate Signals 2 & 3 as opposite."""
    global signal_1, signal_2, signal_3
    signal_1["color"] = color
    signal_1["state"] = state
    signal_1["countdown"] = cd

    # Signals 2 & 3 are opposite to Signal 1
    if state == "green":
        signal_2["color"] = "Red"
        signal_2["state"] = "red"
        signal_2["countdown"] = cd
        signal_3["color"] = "Red"
        signal_3["state"] = "red"
        signal_3["countdown"] = cd
    elif state == "yellow":
        signal_2["color"] = "Red"
        signal_2["state"] = "red"
        signal_2["countdown"] = cd
        signal_3["color"] = "Red"
        signal_3["state"] = "red"
        signal_3["countdown"] = cd
    else:  # red
        signal_2["color"] = "Green"
        signal_2["state"] = "green"
        signal_2["countdown"] = cd
        signal_3["color"] = "Green"
        signal_3["state"] = "green"
        signal_3["countdown"] = cd


def signal_cycle():
    """
    Background thread: runs the adaptive traffic signal logic in a continuous loop.
    Emergency override is checked at the top of each iteration and during the red phase.
    """
    global emergency_active, emergency_message

    while True:
        # ===== EMERGENCY CHECK =====
        # If emergency is active, override: Signal 1 GREEN, Signals 2 & 3 RED
        if emergency_active:
            with lock:
                set_signal_1("Green", "green", 0)
                signal_2["color"] = "Red"
                signal_2["state"] = "red"
                signal_2["countdown"] = 0
                signal_3["color"] = "Red"
                signal_3["state"] = "red"
                signal_3["countdown"] = 0
            # Stay in emergency mode until the /predict/ endpoint clears it
            while emergency_active:
                time.sleep(0.5)
            # Emergency ended — resume normal cycle from the top (RED counting)
            continue

        # ===== NORMAL SIGNAL CYCLE =====

        # --- Red Phase (Signal 1 RED, Signals 2 & 3 GREEN) — count vehicles ---
        for i in range(RED_COUNTING_DURATION, 0, -1):
            # Check for emergency during red countdown
            if emergency_active:
                break
            with lock:
                set_signal_1("Red", "red", i)
            time.sleep(1)

        # If emergency triggered during red, restart loop
        if emergency_active:
            continue

        # Get vehicle count after red phase
        with lock:
            total_vehicles = sum(vehicle_counts.values())

        # Decide green duration based on traffic density
        green_duration = 0
        if total_vehicles > 0:
            if total_vehicles < 5:
                green_duration = 10  # Light traffic
            else:
                green_duration = 20  # Heavy traffic

        # --- Green & Yellow Phases (only if vehicles detected) ---
        if green_duration > 0:
            # --- Green Phase (Signal 1 GREEN, Signals 2 & 3 RED) ---
            for i in range(green_duration, 0, -1):
                if emergency_active:
                    break
                with lock:
                    set_signal_1("Green", "green", i)
                time.sleep(1)

            if emergency_active:
                continue

            # --- Yellow Phase (Signal 1 YELLOW, Signals 2 & 3 RED) ---
            for i in range(YELLOW_DURATION, 0, -1):
                if emergency_active:
                    break
                with lock:
                    set_signal_1("Yellow", "yellow", i)
                time.sleep(1)

            if emergency_active:
                continue

        # Loop back to RED counting phase


# Start the signal control thread
threading.Thread(target=signal_cycle, daemon=True).start()


# --- API Data Models ---
class ImageData(BaseModel):
    image: str


# --- API Endpoints ---
@app.get("/", response_class=HTMLResponse)
def index():
    """Serves the main HTML page."""
    with open("index.html") as f:
        return HTMLResponse(content=f.read())


@app.post("/predict/")
async def predict(data: ImageData):
    """Receives an image, performs vehicle detection, updates counts and emergency state."""
    global emergency_active, emergency_message

    if not model:
        return {"error": "Model not loaded"}

    img_bytes = base64.b64decode(data.image)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")

    # Perform detection with confidence threshold
    results = model(np.array(img), conf=CONF_THRESHOLD)

    # Process detections
    per_class_counts = {}
    output_predictions = []
    has_emergency = False

    for *box, conf, cls_idx in results[0].boxes.data.cpu().numpy():
        class_id = int(cls_idx)
        if class_id < len(CLASS_NAMES):
            class_name = CLASS_NAMES[class_id]
        else:
            class_name = f"Unknown Class {class_id}"

        per_class_counts[class_name] = per_class_counts.get(class_name, 0) + 1
        output_predictions.append({
            "x1": float(box[0]), "y1": float(box[1]),
            "x2": float(box[2]), "y2": float(box[3]),
            "confidence": float(conf), "class_id": class_id, "class_name": class_name
        })

        # Check if Emergency Vehicle (Class 0) is detected
        if class_id == 0:
            has_emergency = True

    # Update emergency state
    with lock:
        global vehicle_counts
        vehicle_counts = per_class_counts

        if has_emergency:
            emergency_active = True
            emergency_message = "ALERT..! Emergency Vehicle Approaching"
        else:
            # Only clear emergency if it was previously active
            if emergency_active:
                emergency_active = False
                emergency_message = ""

    return {
        "predictions": output_predictions,
        "counts": per_class_counts,
        "total_vehicles": sum(per_class_counts.values()),
        "emergency": has_emergency
    }


@app.get("/signal_status")
def get_signal_status():
    """Provides the current status of all 3 traffic signals, vehicle counts, and emergency state."""
    with lock:
        counts_copy = vehicle_counts.copy()

    total = sum(counts_copy.values())

    return {
        "vehicle_counts": counts_copy,
        "total_vehicles": total,
        "signal_1": {
            "color": signal_1["color"],
            "state": signal_1["state"],
            "countdown": signal_1["countdown"]
        },
        "signal_2": {
            "color": signal_2["color"],
            "state": signal_2["state"],
            "countdown": signal_2["countdown"]
        },
        "signal_3": {
            "color": signal_3["color"],
            "state": signal_3["state"],
            "countdown": signal_3["countdown"]
        },
        "emergency_active": emergency_active,
        "emergency_message": emergency_message,
        # Backward compatibility
        "signal_color": signal_1["color"],
        "state": signal_1["state"],
        "countdown": signal_1["countdown"]
    }


# --- Main Execution ---
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
