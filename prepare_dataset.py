import cv2
import os
import glob

# ================= USER CONFIGURATION =================
# Create these folders and put your raw files inside them before running
VIDEO_INPUT_DIR = r"E:\ignite projects 2025\traffic_detection\new_dataset\raw\Car1-20260123T050631Z-1-001\Car1\vid"
IMAGE_INPUT_DIR = r"E:\ignite projects 2025\traffic_detection\new_dataset\raw\Car1-20260123T050631Z-1-001\Car1\img"

# Where the final clean images will be saved
OUTPUT_DIR = "dataset_ready_for_upload"

# Video Settings:
# Save 1 frame every 30 frames. (If video is 30fps, this = 1 image per second)
FRAME_INTERVAL = 30 

# Image Settings:
# Resize all output to 640x640 (Standard for YOLO). Set to None to keep original size.
TARGET_SIZE = (640, 640) 
# ======================================================

def create_dirs():
    """Creates the output directory if it doesn't exist."""
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
        print(f"Created output directory: {OUTPUT_DIR}")

def process_videos():
    """Extracts frames from videos."""
    video_files = glob.glob(os.path.join(VIDEO_INPUT_DIR, "*"))
    print(f"Found {len(video_files)} videos.")

    for video_path in video_files:
        filename = os.path.basename(video_path)
        name_only, ext = os.path.splitext(filename)
        
        # Skip non-video files
        if ext.lower() not in ['.mp4', '.avi', '.mov', '.mkv']:
            continue

        print(f"Processing video: {filename}...")
        
        cap = cv2.VideoCapture(video_path)
        frame_count = 0
        saved_count = 0
        
        while True:
            success, frame = cap.read()
            if not success:
                break
            
            # Save only every X frames
            if frame_count % FRAME_INTERVAL == 0:
                if TARGET_SIZE:
                    frame = cv2.resize(frame, TARGET_SIZE)
                
                # Naming format: videoName_frameNumber.jpg
                # e.g., emergency_toy_frame30.jpg
                save_name = f"{name_only}_frame{frame_count}.jpg"
                save_path = os.path.join(OUTPUT_DIR, save_name)
                
                cv2.imwrite(save_path, frame)
                saved_count += 1
            
            frame_count += 1
            
        cap.release()
        print(f"  -> Extracted {saved_count} images from {filename}")

def process_images():
    """Standardizes existing static images."""
    image_files = glob.glob(os.path.join(IMAGE_INPUT_DIR, "*"))
    print(f"Found {len(image_files)} static images.")
    
    count = 0
    for img_path in image_files:
        filename = os.path.basename(img_path)
        name_only, ext = os.path.splitext(filename)
        
        if ext.lower() not in ['.jpg', '.jpeg', '.png', '.bmp']:
            continue
            
        img = cv2.imread(img_path)
        if img is None:
            print(f"Warning: Could not read {filename}")
            continue

        if TARGET_SIZE:
            img = cv2.resize(img, TARGET_SIZE)
            
        # Naming format: originalName_processed.jpg
        save_name = f"{name_only}_processed.jpg"
        save_path = os.path.join(OUTPUT_DIR, save_name)
        
        cv2.imwrite(save_path, img)
        count += 1

    print(f"Processed {count} static images.")

if __name__ == "__main__":
    create_dirs()
    
    # Check if input folders exist before processing
    if os.path.exists(VIDEO_INPUT_DIR):
        process_videos()
    else:
        print(f"NOTE: Folder '{VIDEO_INPUT_DIR}' not found. Please create it and add videos.")

    if os.path.exists(IMAGE_INPUT_DIR):
        process_images()
    else:
        print(f"NOTE: Folder '{IMAGE_INPUT_DIR}' not found. Please create it and add images.")

    print("\n--- Done! Check the folder: " + OUTPUT_DIR + " ---")