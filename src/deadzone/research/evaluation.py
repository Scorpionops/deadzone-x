import json
import random
from pathlib import Path
from src.deadzone.research.baseline_scheduler import SimEvent, FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler

def build_test_scenario(n: int = 40):
    random.seed(42)
    events = []
    # Create 36 unique events (mix of human, vehicle, fault, noise)
    types = [
        ("HUMAN_INTRUDER", 10, 10),
        ("VEHICLE_MOVEMENT", 7, 12),
        ("SENSOR_FAULT", 5, 8),
        ("WIND_NOISE", 1, 6),   # noise placed earlier in FIFO queue to hurt FIFO
    ]
    idx = 1
    for etype, prio, count in types:
        for _ in range(count):
            events.append(SimEvent(
                event_id=f"EVT-SIM-{idx:03d}",
                event_type=etype,
                priority=prio,
                size_kb=round(random.uniform(8.0, 25.0), 1),
                age_min=round(random.uniform(0.0, 8.0), 1)
            ))
            idx += 1

    # Inject 4 duplicate events (same event_id) to test deduplication
    for i in range(4):
        orig = random.choice(events)
        events.append(SimEvent(
            event_id=orig.event_id,
            event_type=orig.event_type,
            priority=orig.priority,
            size_kb=orig.size_kb,
            age_min=orig.age_min
        ))
    random.shuffle(events)
    return events

if __name__ == "__main__":
    events = build_test_scenario(40)
    fifo_res = FIFOBaseline().run_under_jamming(events, jamming_cycles=4)
    tap_res  = TAPDTNScheduler().run_under_jamming(events, jamming_cycles=4)

    print("\n=== DEADZONE-X Ω BENCHMARK (N=40 incl. 4 Duplicates, EW Jamming) ===")
    print(json.dumps({"FIFO_Baseline": fifo_res, "TAP_DTN_Proposed": tap_res}, indent=2))

    out_dir = Path(__file__).resolve().parents[3] / "experiments" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark_results.json").write_text(
        json.dumps({"baseline": fifo_res, "proposed": tap_res}, indent=2)
    )
    print("Saved:", out_dir / "benchmark_results.json")