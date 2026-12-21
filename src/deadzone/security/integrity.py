from src.deadzone.core.event_models import Event


def verify_event(event_dict: dict) -> bool:
    ev = Event(
        event_type=event_dict["event_type"],
        confidence=event_dict["confidence"],
        payload=event_dict["payload"],
        node_id=event_dict["node_id"],
        sector=event_dict["sector"],
        event_id=event_dict["event_id"],
        priority=event_dict["priority"],
        status=event_dict["status"],
        created_at=event_dict["created_at"],
        delivered_at=event_dict.get("delivered_at"),
    )
    return ev.compute_checksum() == event_dict["checksum"]