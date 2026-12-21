import concurrent.futures
import random
import statistics
import time
from src.deadzone.core.event_models import Event
from src.deadzone.storage.database import (
    init_db,
    get_connection,
    save_event,
    get_all_events,
    get_pending_events,
    claim_pending_events,
    recover_stale_claims,
)
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from src.deadzone.research.baseline_scheduler import SimEvent, FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler
from config.settings import PRIMARY_LINK, SECONDARY_LINK


def reset_db():
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM events")


def gen_events(n: int):
    types = [
        ("HUMAN_INTRUDER", 10),
        ("VEHICLE_MOVEMENT", 7),
        ("SENSOR_FAULT", 5),
        ("WIND_NOISE", 1),
    ]
    created = []
    for i in range(n):
        et, pr = random.choice(types)
        ev = Event(event_type=et, confidence=random.randint(70, 98), payload=f"Reliability test {i}")
        save_event(ev.to_dict())
        created.append(ev)
    return created


# 1. Lost Acknowledgement Test
def test_lost_ack():
    reset_db()
    sim = LinkSimulator(primary_up=True, secondary_up=True)
    fm = FailoverManager(sim)
    eng = DeliveryEngine(fm)

    # Create 1 event and claim manually to simulate lost ACK
    ev = Event(event_type="HUMAN_INTRUDER", confidence=95, payload="Lost ACK test")
    save_event(ev.to_dict())
    claimed = claim_pending_events()
    assert len(claimed) == 1

    # Simulate crash before ACK -> status remains CLAIMED
    # Then recovery run
    recovered = recover_stale_claims()
    pending_after = get_pending_events()
    return {
        "lost_ack_claimed": len(claimed),
        "recovered_to_pending": recovered,
        "pending_after_recovery": len(pending_after),
        "pass": len(pending_after) == 1,
    }


# 2. Crash Recovery during delivery
def test_crash_recovery():
    reset_db()
    gen_events(10)
    claimed = claim_pending_events()
    recovered = recover_stale_claims()
    pending = get_pending_events()
    return {
        "claimed_before_crash": len(claimed),
        "recovered_to_pending": recovered,
        "pending_after_recovery": len(pending),
        "pass": recovered == 10 and len(pending) == 10,
    }


# 3. Concurrent Delivery Safety
def test_concurrent_delivery():
    reset_db()
    gen_events(50)
    sim = LinkSimulator(primary_up=False, secondary_up=True)
    fm = FailoverManager(sim)
    eng = DeliveryEngine(fm)

    def worker():
        return eng.deliver_pending()

    total_ack = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futures = [ex.submit(worker) for _ in range(5)]
        for f in futures:
            rep = f.result()
            total_ack += rep["acknowledged"]

    all_ev = get_all_events()
    acked = [e for e in all_ev if e["status"] == "ACKNOWLEDGED"]
    return {
        "total_events": 50,
        "threads": 5,
        "total_acknowledged": total_ack,
        "acked_in_db": len(acked),
        "pass": total_ack == 50 and len(acked) == 50,
    }


# 4. Large-Scale Testing (200 events for local speed)
def test_large_scale(n=200):
    reset_db()
    t0 = time.perf_counter()
    gen_events(n)
    sim = LinkSimulator(primary_up=False, secondary_up=True)
    fm = FailoverManager(sim)
    eng = DeliveryEngine(fm)
    rep = eng.deliver_pending()
    t1 = time.perf_counter()

    latencies = [d["latency_ms"] for d in rep["details"] if "latency_ms" in d]
    avg_lat = sum(latencies) / len(latencies) if latencies else 0.0
    total_time_ms = (t1 - t0) * 1000.0
    return {
        "events": n,
        "acknowledged": rep["acknowledged"],
        "failed": rep["failed"],
        "total_time_ms": round(total_time_ms, 2),
        "avg_per_event_latency_ms": round(avg_lat, 4),
        "pass": rep["acknowledged"] == n and rep["failed"] == 0,
    }


# 5. Baseline Comparison: FIFO vs TAP-DTN
def test_baseline_comparison(n=200):
    random.seed(42)
    types = [("HUMAN_INTRUDER", 10, 50), ("VEHICLE_MOVEMENT", 7, 50), ("SENSOR_FAULT", 5, 50), ("WIND_NOISE", 1, 50)]
    events = []
    idx = 1
    for et, pr, cnt in types:
        for _ in range(cnt):
            events.append(SimEvent(event_id=f"EVT-{idx:04d}", event_type=et, priority=pr, size_kb=random.uniform(8, 25), age_min=random.uniform(0, 8)))
            idx += 1
    random.shuffle(events)

    fifo = FIFOBaseline().run_under_jamming(events, jamming_cycles=4)
    tap = TAPDTNScheduler().run_under_jamming(events, jamming_cycles=4)
    return {"fifo": fifo, "tap_dtn": tap, "pass": tap["high_threat_loss_rate"] <= fifo["high_threat_loss_rate"]}


if __name__ == "__main__":
    print("=== DEADZONE-X Ω — RELIABILITY EVALUATION v1.2 ===")
    r1 = test_lost_ack()
    print(f"\n[1] Lost ACK Recovery : {'PASS' if r1['pass'] else 'FAIL'} | {r1}")

    r2 = test_crash_recovery()
    print(f"[2] Crash Recovery    : {'PASS' if r2['pass'] else 'FAIL'} | {r2}")

    r3 = test_concurrent_delivery()
    print(f"[3] Concurrent Delivery: {'PASS' if r3['pass'] else 'FAIL'} | {r3}")

    r4 = test_large_scale(200)
    print(f"[4] Large-Scale (200) : {'PASS' if r4['pass'] else 'FAIL'} | {r4}")

    r5 = test_baseline_comparison(200)
    print(f"[5] Baseline Comparison: {'PASS' if r5['pass'] else 'FAIL'}")
    print("    FIFO    :", r5["fifo"])
    print("    TAP-DTN :", r5["tap_dtn"])

    all_ok = all(x["pass"] for x in (r1, r2, r3, r4, r5))
    print("\nOVERALL v1.2:", "ALL RELIABILITY CHECKS PASSED" if all_ok else "SOME CHECKS FAILED")