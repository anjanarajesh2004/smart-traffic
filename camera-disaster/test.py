import cv2
import socket
import numpy as np
import threading

# --- CONFIGURATION ---
# Replace with the IP address printed in your ESP32 Serial Monitor
ESP32_IP = "http://172.20.11.149/stream" 
UDP_PORT = 4210

# Global variable for distance
current_distance = "Searching..."

# --- UDP Listener Thread ---
def udp_listener():
    global current_distance
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", UDP_PORT))
    while True:
        data, addr = sock.recvfrom(1024)
        msg = data.decode('utf-8')
        if "DISTANCE:" in msg:
            current_distance = msg.split(":")[1] + " cm"

# Start the UDP thread
thread = threading.Thread(target=udp_listener, daemon=True)
thread.start()

# --- Video Stream Logic ---
cap = cv2.VideoCapture(ESP32_IP)

print("Starting Radar Dashboard...")
while True:
    ret, frame = cap.read()
    if not ret:
        print("Failed to fetch stream. Check ESP32 IP.")
        break

    # Overlay Distance Data on Video
    color = (0, 255, 0) # Green
    cv2.putText(frame, f"RADAR: {current_distance}", (20, 40), 
                cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)

    # Show the window
    cv2.imshow("ESP32-CAM Radar Feed", frame)

    # Press 'q' to quit
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()