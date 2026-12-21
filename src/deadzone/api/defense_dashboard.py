from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from src.deadzone.research.tap_v2 import (
    V2Event,
    TAPDTNSchedulerV2,
    ReceiverInbox,
)

router = APIRouter(tags=["defense-dashboard"])
_lock = threading.RLock()

OUTCOME_TO_STATUS = {
    "ACKNOWLEDGED": "DELIVERED",
    "DROPPED_NOISE": "DROPPED",
    "DEFERRED_BUDGET": "QUEUED",
    "DEFERRED_NO_LINK": "QUEUED",
    "DUPLICATE_BLOCKED": "DUPLICATE",
    "REJECTED_INTEGRITY": "REJECTED",
    "EXPIRED": "EXPIRED",
    "RETRY_PENDING": "RETRY",
}

_state = {
    "primary_up": True,
    "secondary_up": True,
    "events": [],
    "statuses": {},
    "logs": [],
    "last_result": "Primary link healthy. Awaiting simulated detection.",
    "inbox": ReceiverInbox(":memory:"),
    "camera_on": False,
    "last_face_detect_ts": 0.0,
    "detected_faces": 0,
}

# Load OpenCV built-in Haar face cascade once
_CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_FACE_CASCADE = cv2.CascadeClassifier(_CASCADE_PATH)


def _now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _log(msg: str) -> None:
    _state["logs"].append(f"[{_now()}] {msg}")
    _state["logs"] = _state["logs"][-40:]


def _active_link_name() -> str:
    if _state["primary_up"]:
        return "PRIMARY"
    if _state["secondary_up"]:
        return "SECONDARY"
    return "NO_LINK"


def _priority_label(p: int) -> str:
    if p >= 9:
        return "HIGH"
    if p >= 6:
        return "MEDIUM"
    return "LOW"


def _make_event(label: str, priority: int, size_kb: float = 15.0) -> V2Event:
    eid = f"EVT-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    return V2Event(
        event_id=eid,
        event_type=label,
        priority=priority,
        size_kb=size_kb,
        age_min=0.0,
        remaining_s=300.0,
        payload_text=label,
    )


def _event_view(ev: V2Event) -> dict:
    return {
        "event_id": ev.event_id,
        "event_type": ev.event_type,
        "priority": ev.priority,
        "priority_label": _priority_label(ev.priority),
        "status": _state["statuses"].get(ev.event_id, "QUEUED"),
        "size_kb": ev.size_kb,
        "remaining_s": ev.remaining_s,
    }


class LinkToggle(BaseModel):
    primary_up: bool = True
    secondary_up: bool = True


@router.get("/defense", response_class=HTMLResponse)
def defense_page():
    html_path = Path(__file__).resolve().parents[3] / "docs" / "defense_dashboard.html"
    if not html_path.exists():
        return HTMLResponse(
            "<h1>docs/defense_dashboard.html not found</h1>", status_code=404
        )
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@router.get("/defense/status")
def defense_status():
    with _lock:
        return {
            "primary_up": _state["primary_up"],
            "secondary_up": _state["secondary_up"],
            "active_link": _active_link_name(),
            "event_count": len(_state["events"]),
            "logs": _state["logs"][-20:],
            "last_result": _state["last_result"],
            "camera_on": _state["camera_on"],
            "detected_faces": _state["detected_faces"],
        }


@router.post("/defense/links")
def defense_links(cfg: LinkToggle):
    with _lock:
        _state["primary_up"] = bool(cfg.primary_up)
        _state["secondary_up"] = bool(cfg.secondary_up)
        if not _state["primary_up"] and _state["secondary_up"]:
            _log("Primary link (VHF): No signal / Possible jamming")
            _log("Switching to Secondary link (LoRa)....")
        elif _state["primary_up"]:
            _log("Primary link (VHF) restored.")
        elif not _state["secondary_up"]:
            _log("Both links unavailable. Events will stay queued.")
        return defense_status()


@router.post("/defense/simulate")
def defense_simulate():
    with _lock:
        batch = [
            ("Suspicious Movement", 10, 15.0),
            ("Border Breach Alert", 10, 18.0),
            ("Motion Detected", 7, 12.0),
            ("Routine Patrol", 1, 10.0),
        ]
        created = []
        for label, prio, size in batch:
            ev = _make_event(label, prio, size)
            _state["events"].append(ev)
            _state["statuses"][ev.event_id] = "QUEUED"
            created.append(ev)
            _log(f"Event detected: {label} ({ev.event_id})")

        _state["last_result"] = "Detection events queued. Run TAP-DTN v2 delivery."
        return {
            "created": len(created),
            "event_ids": [e.event_id for e in created],
            "events": [_event_view(e) for e in _state["events"]],
            "status": defense_status(),
        }


@router.post("/defense/deliver")
def defense_deliver():
    with _lock:
        if not _state["events"]:
            raise HTTPException(status_code=400, detail="No events to deliver")

        link_state = _active_link_name()
        jamming_cycles = 0 if _state["primary_up"] else 4

        scheduler = TAPDTNSchedulerV2()
        report = scheduler.run(
            _state["events"],
            link_state=link_state,
            jamming_cycles=jamming_cycles,
            receiver_inbox=_state["inbox"],
        )

        for eid, outcome in report["outcomes"].items():
            _state["statuses"][eid] = OUTCOME_TO_STATUS.get(outcome, "QUEUED")
            if outcome == "ACKNOWLEDGED":
                _log(f"ACK received ({eid}): Delivered ✓")
            elif outcome == "DROPPED_NOISE":
                _log(f"Noise dropped under jamming ({eid})")
            elif outcome in ("DEFERRED_NO_LINK", "DEFERRED_BUDGET"):
                _log(f"Event queued / deferred ({eid})")

        if not _state["primary_up"] and _state["secondary_up"]:
            _state["last_result"] = (
                "Primary link jammed → Data automatically sent via Secondary link "
                "using TAP-DTN v2 (Priority-based)."
            )
        elif not _state["secondary_up"] and not _state["primary_up"]:
            _state["last_result"] = "No link available. Events remain safely queued."
        else:
            _state["last_result"] = "Events delivered via Primary link using TAP-DTN v2."

        return {
            "report": report,
            "events": [_event_view(e) for e in _state["events"]],
            "status": defense_status(),
        }


@router.get("/defense/events")
def defense_events():
    with _lock:
        return {"events": [_event_view(e) for e in _state["events"]]}


@router.post("/defense/reset")
def defense_reset():
    with _lock:
        _state["events"] = []
        _state["statuses"] = {}
        _state["logs"] = []
        _state["last_result"] = "Primary link healthy. Awaiting simulated detection."
        _state["inbox"] = ReceiverInbox(":memory:")
        _state["detected_faces"] = 0
        _state["last_face_detect_ts"] = 0.0
        _log("Demo reset. System ready.")
        return defense_status()


@router.post("/defense/camera/toggle")
def defense_camera_toggle():
    with _lock:
        _state["camera_on"] = not _state["camera_on"]
        if _state["camera_on"]:
            _log("Webcam face tracking ON.")
        else:
            _log("Webcam face tracking OFF.")
        return defense_status()


def _gen_webcam_frames():
    backend = cv2.CAP_DSHOW
    cap = cv2.VideoCapture(0, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0)

    try:
        while _state["camera_on"] and cap.isOpened():
            ret, frame = cap.read()
            if not ret or frame is None:
                time.sleep(0.05)
                continue

            frame = cv2.resize(frame, (640, 360))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)

            faces = _FACE_CASCADE.detectMultiScale(
                gray, scaleFactor=1.15, minNeighbors=5, minSize=(45, 45)
            )

            now = time.time()
            face_count = len(faces) if faces is not None else 0
            with _lock:
                _state["detected_faces"] = face_count

            for (x, y, w, h) in faces:
                cv2.rectangle(frame, (x, y), (x + w, y + h), (44, 255, 98), 2)
                conf = min(0.99, 0.90 + (w * h) / 120000.0)
                label = f"Person ({conf:.2f})"
                cv2.rectangle(frame, (x, y - 22), (x + max(110, w), y), (44, 255, 98), -1)
                cv2.putText(
                    frame, label, (x + 4, y - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (5, 15, 8), 1, cv2.LINE_AA
                )

            if face_count > 0 and (now - _state["last_face_detect_ts"] > 4.0):
                with _lock:
                    _state["last_face_detect_ts"] = now
                    ev = _make_event("Suspicious Movement", 10, 15.0)
                    _state["events"].append(ev)
                    _state["statuses"][ev.event_id] = "QUEUED"
                    _log(f"Webcam face detected: {face_count} person(s) -> {ev.event_id}")

            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            if not ok:
                continue
            jpg = buf.tobytes()
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            )
            time.sleep(0.033)
    finally:
        cap.release()


@router.get("/defense/camera_feed")
def defense_camera_feed():
    return StreamingResponse(
        _gen_webcam_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )