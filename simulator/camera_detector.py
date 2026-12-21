import sys
import time
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from src.deadzone.core.event_models import Event
from src.deadzone.storage.database import init_db, save_event


def run_camera_detection(camera_index: int = 0, cooldown_sec: float = 4.0):
    init_db()
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        print("[CAM ERROR] Camera open aagala. Index check pannu.")
        return

    # MOG2 background subtractor for motion detection
    bg_sub = cv2.createBackgroundSubtractorMOG2(
        history=300, varThreshold=40, detectShadows=False
    )

    last_event_time = 0.0
    print("[CAM] DEADZONE-X Real Camera Surveillance Started. Press 'q' to quit.")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.resize(frame, (640, 480))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        fg_mask = bg_sub.apply(blurred)
        _, thresh = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)

        # Morphological cleanup to remove small noise
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)
        thresh = cv2.dilate(thresh, kernel, iterations=2)

        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest)

            if area > 1500:  # Ignore tiny noise
                x, y, w, h = cv2.boundingRect(largest)
                aspect = h / max(1, w)

                if aspect >= 1.3:
                    etype, prio, conf, color = "HUMAN_INTRUDER", 10, 92, (0, 0, 255)
                    msg = f"Camera detected human movement (area={int(area)})"
                else:
                    etype, prio, conf, color = "VEHICLE_MOVEMENT", 7, 85, (0, 165, 255)
                    msg = f"Camera detected vehicle/wide movement (area={int(area)})"

                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                cv2.putText(frame, f"{etype} P{prio}", (x, max(20, y - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

                now = time.time()
                if now - last_event_time >= cooldown_sec:
                    ev = Event(event_type=etype, confidence=conf, payload=msg)
                    save_event(ev.to_dict())
                    last_event_time = now
                    print(f"[CAM EVENT] {ev.event_id} | {etype} | Priority {prio} | Saved to SQLite")

        cv2.putText(frame, "DEADZONE-X CAM | Press Q to exit", (12, 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 0), 2)
        cv2.imshow("DEADZONE-X Camera Detector", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    run_camera_detection(0)