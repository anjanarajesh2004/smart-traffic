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
# Make sure you have the 'traffic_best.pt' file in the same directory
try:
    model = YOLO("traffic_best.pt")
except Exception as e:
    print(f"Error loading YOLO model: {e}")
    # You might want to exit or handle this more gracefully
    model = None

# Serve static files (like CSS) from the 'static' directory
app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Global State & Configuration ---
# Using a lock to prevent race conditions when multiple threads access shared data
lock = threading.Lock()

# Shared state variables
vehicle_counts = {}
signal_state = 'red'  # Initial state
signal_color = "Red"
countdown = 0

# Signal timing constants
YELLOW_DURATION = 3
RED_COUNTING_DURATION = 10


def signal_cycle():
    """
    A background thread that runs the new traffic signal logic in a continuous loop.
    """
    global signal_state, signal_color, countdown, vehicle_counts
    while True:
        # --- Red Phase (for counting vehicles) ---
        # The signal is red for a fixed duration to allow for vehicle detection.
        signal_state = 'red'
        signal_color = "Red"
        for i in range(RED_COUNTING_DURATION, 0, -1):
            countdown = i
            time.sleep(1)

        # Safely get the current vehicle count after the red phase
        with lock:
            total_vehicles = sum(vehicle_counts.values())

        # Decide green duration based on traffic volume
        green_duration = 0
        if total_vehicles > 0:  # Proceed only if there's traffic
            if total_vehicles < 5:
                green_duration = 10  # Shorter green for light traffic
            else:  # 5 or more vehicles
                green_duration = 20  # Longer green for heavy traffic

        # --- Green & Yellow Phases (only if vehicles were detected) ---
        if green_duration > 0:
            # --- Green Phase ---
            signal_state = 'green'
            signal_color = "Green"
            for i in range(green_duration, 0, -1):
                countdown = i
                time.sleep(1)

            # --- Yellow Phase ---
            signal_state = 'yellow'
            signal_color = "Yellow"
            for i in range(YELLOW_DURATION, 0, -1):
                countdown = i
                time.sleep(1)

        # The loop then repeats, starting with the 10-second red counting phase.


# Start the signal control logic in a separate, non-blocking thread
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
    """Receives an image, performs vehicle detection, and updates counts."""
    if not model:
        return {"error": "Model not loaded"}
        
    img_bytes = base64.b64decode(data.image)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    
    # Perform detection
    results = model(np.array(img))
    
    # Process detections
    per_class_counts = {}
    output_predictions = []
    for *box, conf, cls_idx in results[0].boxes.data.cpu().numpy():
        class_id = int(cls_idx)
        class_name = model.names[class_id]
        per_class_counts[class_name] = per_class_counts.get(class_name, 0) + 1
        output_predictions.append({
            "x1": float(box[0]), "y1": float(box[1]),
            "x2": float(box[2]), "y2": float(box[3]),
            "confidence": float(conf), "class_id": class_id, "class_name": class_name
        })

    # Safely update the global vehicle counts
    with lock:
        global vehicle_counts
        vehicle_counts = per_class_counts

    return {
        "predictions": output_predictions,
        "counts": per_class_counts,
        "total_vehicles": sum(per_class_counts.values())
    }

@app.get("/signal_status")
def get_signal_status():
    """Provides the current status of the traffic signal and vehicle counts."""
    with lock:
        # Create a copy to ensure thread safety
        counts_copy = vehicle_counts.copy()
        
    total = sum(counts_copy.values())

    return {
        "vehicle_counts": counts_copy,
        "total_vehicles": total,
        "signal_color": signal_color,
        "state": signal_state,
        "countdown": countdown
    }

# --- Main Execution ---
if __name__ == "__main__":
    import uvicorn
    # To run, execute 'uvicorn app:app --reload' in your terminal
    uvicorn.run(app, host="0.0.0.0", port=8000)
