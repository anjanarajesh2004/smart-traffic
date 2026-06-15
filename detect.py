import cv2
from ultralytics import YOLO
import math

# ================= CONFIGURATION =================
# Path to your trained model (ensure best.pt is in the same folder)
MODEL_PATH = "best.pt" 

# Confidence threshold (0.5 means 50% sure)
CONF_THRESHOLD = 0.5

# Your specific class names (must match your dataset)
CLASS_NAMES = [
    'Emergency Vehicle', # Class 0
    'Vehicle 1',         # Class 1
    'Vehicle 2',         # Class 2
    'Vehicle 3',         # Class 3
    'Vehicle 4',         # Class 4
    'Vehicle 5',         # Class 5
    'Vehicle 6',         # Class 6
    'Vehicle 7',         # Class 7
    'Vehicle 8'          # Class 8
]
# =================================================

def main():
    # 1. Load the Model
    print(f"Loading model from {MODEL_PATH}...")
    try:
        model = YOLO(MODEL_PATH)
    except Exception as e:
        print(f"Error loading model: {e}")
        print("Make sure 'best.pt' is in the same folder as this script!")
        return

    # 2. Open Webcam (Use 0 for default webcam, 1 for external USB)
    cap = cv2.VideoCapture(0)
    
    # Set resolution (optional, helps with speed)
    cap.set(3, 1280) # Width
    cap.set(4, 720)  # Height

    if not cap.isOpened():
        print("Error: Could not open webcam.")
        return

    print("Starting detection... Press 'q' to quit.")

    while True:
        success, frame = cap.read()
        if not success:
            break

        # 3. Run YOLOv8 Inference
        results = model(frame, stream=True, conf=CONF_THRESHOLD)

        emergency_detected = False
        normal_count = 0
        emergency_count = 0

        # 4. Process Results
        for r in results:
            boxes = r.boxes
            for box in boxes:
                # Bounding Box Coordinates
                x1, y1, x2, y2 = box.xyxy[0]
                x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)

                # Class ID and Confidence
                cls = int(box.cls[0])
                conf = math.ceil((box.conf[0] * 100)) / 100
                
                # Safety check for class index
                if cls < len(CLASS_NAMES):
                    label = CLASS_NAMES[cls]
                else:
                    label = f"Unknown Class {cls}"

                # Color Logic: RED for Emergency, GREEN for Normal
                if cls == 0:  # Assuming Class 0 is Emergency
                    color = (0, 0, 255) # Red
                    emergency_detected = True
                    emergency_count += 1
                    label_text = f"ALERT: {label} {conf}"
                else:
                    color = (0, 255, 0) # Green
                    normal_count += 1
                    label_text = f"{label} {conf}"

                # Draw Box
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
                
                # Draw Label Background
                # FIX: Using FONT_HERSHEY_SIMPLEX
                (w, h), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                cv2.rectangle(frame, (x1, y1 - 25), (x1 + w, y1), color, -1)
                cv2.putText(frame, label_text, (x1, y1 - 5), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # 5. Dashboard Overlay (Top Left)
        # Background box for text
        cv2.rectangle(frame, (0, 0), (300, 100), (0, 0, 0), -1)
        
        # Title
        # FIX: Replaced FONT_HERSHEY_BOLD with FONT_HERSHEY_SIMPLEX
        cv2.putText(frame, "TRAFFIC MONITOR", (10, 30), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        
        # Counts
        cv2.putText(frame, f"Normal Vehicles: {normal_count}", (10, 60), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        
        if emergency_detected:
            cv2.putText(frame, f"EMERGENCY: {emergency_count}", (10, 85), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        else:
            cv2.putText(frame, "Emergency: None", (10, 85), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

        # Show the Frame
        cv2.imshow('YOLOv8 Local Detection', frame)

        # Press 'q' to Quit
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()