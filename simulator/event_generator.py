import random
from src.deadzone.core.event_models import Event
from src.deadzone.storage.database import save_event, init_db

SAMPLE_EVENTS = [
    ("HUMAN_INTRUDER", 92, "Dead-zone perimeter-la human movement detected"),
    ("VEHICLE_MOVEMENT", 86, "Unidentified light vehicle approaching sector"),
    ("SENSOR_FAULT", 70, "PIR sensor battery low / calibration drift"),
    ("WIND_NOISE", 60, "High wind foliage disturbance (false alarm test)"),
]

def generate_batch(count: int = 5) -> list[dict]:
    init_db()
    created = []
    for _ in range(count):
        etype, conf, msg = random.choice(SAMPLE_EVENTS)
        conf = max(50, min(99, conf + random.randint(-5, 5)))
        ev = Event(event_type=etype, confidence=conf, payload=msg)
        save_event(ev.to_dict())
        created.append(ev.to_dict())
    return created

if __name__ == "__main__":
    batch = generate_batch(5)
    for b in batch:
        print(f"[SIM] Created {b['event_id']} | {b['event_type']} | Priority {b['priority']}")