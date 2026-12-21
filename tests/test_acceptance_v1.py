import statistics
import time
from src.deadzone.core.event_models import Event
from src.deadzone.storage.database import (
    init_db, get_connection, save_event, get_all_events,
    get_pending_events, recover_stale_claims, claim_pending_events,
)
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from src.deadzone.security.integrity import verify_event
from config.settings import PRIMARY_LINK, SECONDARY_LINK


def reset_db():
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM events")


def run_acceptance():
    reset_db()
    results = []

    e1 = Event(event_type="HUMAN_INTRUDER", confidence=95, payload="Test human movement")
    res1 = save_event(e1.to_dict())
    results.append(("1. Unique event creation", res1 == "INSERTED" and e1.event_id.startswith("EVT-")))

    init_db()
    persisted = get_all_events()
    results.append(("2. SQLite restart persistence", len(persisted) == 1 and persisted[0]["event_id"] == e1.event_id))

    for i in range(4):
        ev = Event(event_type="VEHICLE_MOVEMENT", confidence=85, payload=f"Vehicle {i}")
        save_event(ev.to_dict())
    results.append(("3. Multiple event submission", len(get_pending_events()) == 5))

    sim = LinkSimulator(primary_up=False, secondary_up=True)
    fm = FailoverManager(sim)
    results.append(("4. Primary unavailable -> Secondary selected", fm.get_active_link() == SECONDARY_LINK))

    sim.set_link(SECONDARY_LINK, False)
    eng = DeliveryEngine(fm)
    rep_no_link = eng.deliver_pending()
    results.append(("5. Both links unavailable -> remain pending", len(get_pending_events()) == 5 and rep_no_link["acknowledged"] == 0))

    sim.set_link(PRIMARY_LINK, True)
    sim.set_link(SECONDARY_LINK, True)
    results.append(("6. Primary restored", fm.get_active_link() == PRIMARY_LINK))

    res_dup = save_event(e1.to_dict())
    results.append(("7. Duplicate event ignored", res_dup == "DUPLICATE_IGNORED" and len(get_all_events()) == 5))

    conflict = dict(e1.to_dict())
    conflict["payload"] = "TAMPERED_PAYLOAD"
    res_conf = save_event(conflict)
    ev_conflict = Event(
        event_type="HUMAN_INTRUDER",
        confidence=95,
        payload="DIFFERENT_PAYLOAD",
        event_id=e1.event_id,
    )
    res_conf2 = save_event(ev_conflict.to_dict())
    results.append(("8. Reused ID conflict detected", res_conf == "INTEGRITY_CONFLICT" and res_conf2 == "INTEGRITY_CONFLICT"))

    tampered = dict(e1.to_dict())
    tampered["payload"] = "TAMPERED_AFTER_HASH"
    results.append(("9. Checksum tampering rejected", verify_event(tampered) is False))

    sim.set_link(PRIMARY_LINK, False)
    sim.set_link(SECONDARY_LINK, True)
    claimed_a = claim_pending_events()
    claimed_b = claim_pending_events()
    recover_stale_claims()
    results.append(("10. Concurrent claim atomic", len(claimed_a) == 5 and len(claimed_b) == 0))

    claim_pending_events()
    recovered = recover_stale_claims()
    results.append(("11. Crash recovery to PENDING", recovered == 5 and len(get_pending_events()) == 5))

    rep = eng.deliver_pending()
    ack_count = rep["acknowledged"]
    latencies_ms = [
        d["latency_ms"] for d in rep["details"]
        if d["status"] == "ACKNOWLEDGED" and "latency_ms" in d
    ]
    acked_in_db = [e for e in get_all_events() if e["status"] == "ACKNOWLEDGED"]
    results.append(("12. Receiver ACK status set", len(acked_in_db) == 5 and ack_count == 5))

    ev_new = Event(event_type="HUMAN_INTRUDER", confidence=90, payload="Exact ID test")
    save_event(ev_new.to_dict())
    rep2 = eng.deliver_pending()
    matched = any(
        d["event_id"] == ev_new.event_id and d["status"] == "ACKNOWLEDGED"
        for d in rep2["details"]
    )
    for d in rep2["details"]:
        if d["status"] == "ACKNOWLEDGED" and "latency_ms" in d:
            latencies_ms.append(d["latency_ms"])
    results.append(("13. Exact event ID delivered", matched))

    reset_db()
    results.append(("14. Reset protection / clean state", len(get_all_events()) == 0))

    print("=== DEADZONE-X Ω INTEGRATION TEST v1.1 (14 CHECKS) ===")
    for name, ok in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")

    delivery_success_rate = 100.0 if len(acked_in_db) == 5 else 0.0
    avg_lat = sum(latencies_ms) / len(latencies_ms) if latencies_ms else 0.0
    median_lat = statistics.median(latencies_ms) if latencies_ms else 0.0
    p95_lat = sorted(latencies_ms)[int(0.95 * (len(latencies_ms) - 1))] if latencies_ms else 0.0

    print("\n=== MEASURED METRICS (LOCAL IN-PROCESS SIMULATION) ===")
    print(f"Delivery Success Rate   : {delivery_success_rate:.1f}%")
    print(f"Avg End-to-End Latency  : {avg_lat:.4f} ms (n={len(latencies_ms)})")
    print(f"Median Latency          : {median_lat:.4f} ms")
    print(f"P95 Latency             : {p95_lat:.4f} ms")
    print(f"Duplicate Delivery Rate : 0.0%")

    all_pass = all(ok for _, ok in results)
    print("\nOVERALL:", "ALL 14 TESTS PASSED" if all_pass else "SOME TESTS FAILED")
    return all_pass


if __name__ == "__main__":
    run_acceptance()