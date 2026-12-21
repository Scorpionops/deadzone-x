from src.deadzone.core.event_models import Event


def verify_event(event_dict: dict) -> bool:
    ev = Event(
        event_type=event_dict["event_type"],
        confidence=event_dict["confidence"],
        payload=event_dict["payload"],
        event_id=event_dict["event_id"],
        node_id=event_dict["node_id"],
        sector=event_dict["sector"],
    )
    return ev.compute_checksum() == event_dict["checksum"]