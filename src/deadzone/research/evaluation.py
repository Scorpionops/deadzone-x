import json
import random
import statistics
from pathlib import Path
from typing import List, Dict

from src.deadzone.research.baseline_scheduler import SimEvent, FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler


def build_test_scenario(n: int = 200, seed: int = 42) -> List[SimEvent]:
    """
    Fair shared scenario: exact same event list (IDs, sizes, priorities, ages)
    is passed to every algorithm variant.
    Mix: 25% HUMAN(10), 25% VEHICLE(7), 25% SENSOR(5), 25% WIND_NOISE(1).
    """
    rng = random.Random(seed)
    types = [
        ("HUMAN_INTRUDER", 10, n // 4),
        ("VEHICLE_MOVEMENT", 7, n // 4),
        ("SENSOR_FAULT", 5, n // 4),
        ("WIND_NOISE", 1, n - 3 * (n // 4)),
    ]
    events = []
    idx = 1
    for etype, prio, count in types:
        for _ in range(count):
            events.append(
                SimEvent(
                    event_id=f"EVT-{idx:04d}",
                    event_type=etype,
                    priority=prio,
                    size_kb=round(rng.uniform(8.0, 25.0), 2),
                    age_min=round(rng.uniform(0.0, 8.0), 2),
                )
            )
            idx += 1
    rng.shuffle(events)
    return events


def summarize(vals: List[float]) -> Dict:
    if not vals:
        return {"mean": 0.0, "std": 0.0, "median": 0.0, "p95": 0.0, "min": 0.0, "max": 0.0}
    s = sorted(vals)
    p95 = s[int(0.95 * (len(s) - 1))]
    return {
        "mean": round(statistics.mean(vals), 3),
        "std": round(statistics.stdev(vals), 3) if len(vals) > 1 else 0.0,
        "median": round(statistics.median(vals), 3),
        "p95": round(p95, 3),
        "min": round(min(vals), 3),
        "max": round(max(vals), 3),
    }


def run_multi_trial(trials: int = 30, n: int = 200, base_seed: int = 1000) -> Dict:
    variants = {
        "FIFO_Baseline": lambda: FIFOBaseline(time_budget_s=20.0, bw_kb_s=15.0),
        "TAP_PriorityOnly": lambda: TAPDTNScheduler(
            enable_tps=True, enable_noise_suppression=False, enable_chunk_resume=False
        ),
        "TAP_PriorityNoise": lambda: TAPDTNScheduler(
            enable_tps=True, enable_noise_suppression=True, enable_chunk_resume=False
        ),
        "TAP_Full": lambda: TAPDTNScheduler(
            enable_tps=True, enable_noise_suppression=True, enable_chunk_resume=True
        ),
    }

    raw = {name: [] for name in variants}
    accounting_all_ok = True

    for t in range(trials):
        events = build_test_scenario(n=n, seed=base_seed + t)
        for name, factory in variants.items():
            res = factory().run_under_jamming(events, jamming_cycles=4)
            raw[name].append(res)
            if not res["accounting_ok"]:
                accounting_all_ok = False

    summary = {}
    for name, results in raw.items():
        summary[name] = {
            "trials": trials,
            "events_per_trial": n,
            "budget_time_s": 20.0,
            "budget_bw_kb": 300.0,
            "jamming_cycles": 4,
            "delivered": summarize([r["delivered"] for r in results]),
            "dropped_noise": summarize([r["dropped_noise"] for r in results]),
            "deferred_budget": summarize([r["deferred_budget"] for r in results]),
            "delivery_success_rate": summarize([r["delivery_success_rate"] for r in results]),
            "high_threat_loss_rate": summarize([r["high_threat_loss_rate"] for r in results]),
            "avg_recovery_time_ms": summarize([r["avg_recovery_time_ms"] for r in results]),
            "bandwidth_used_kb": summarize([r["bandwidth_used_kb"] for r in results]),
            "sample_accounting_ok": results[0]["accounting_ok"],
        }

    return {
        "meta": {
            "trials": trials,
            "n_events": n,
            "seeds": f"{base_seed}..{base_seed + trials - 1}",
            "fairness": "Identical event lists & identical 20s/300KB budget for all variants",
            "all_accounting_ok": accounting_all_ok,
        },
        "summary": summary,
    }


def print_summary(data: Dict):
    print("=== DEADZONE-X Ω — RESEARCH VALIDATION v1.3 (MULTI-TRIAL) ===")
    print(f"Trials: {data['meta']['trials']} | Events/trial: {data['meta']['n_events']} | "
          f"Accounting OK (all trials): {data['meta']['all_accounting_ok']}")
    print("-" * 78)
    print(f"{'Variant':<18} {'Delivered':>10} {'Deferred':>10} {'DropNoise':>10} "
          f"{'HT-Loss%':>10} {'Recov(ms)':>10} {'BW(KB)':>10}")
    print("-" * 78)
    for name, s in data["summary"].items():
        print(
            f"{name:<18} "
            f"{s['delivered']['mean']:>10.1f} "
            f"{s['deferred_budget']['mean']:>10.1f} "
            f"{s['dropped_noise']['mean']:>10.1f} "
            f"{s['high_threat_loss_rate']['mean']:>10.1f} "
            f"{s['avg_recovery_time_ms']['mean']:>10.1f} "
            f"{s['bandwidth_used_kb']['mean']:>10.1f}"
        )
    print("-" * 78)
    print("Stats stored: mean, std, median, p95, min, max per metric.")


if __name__ == "__main__":
    data = run_multi_trial(trials=30, n=200, base_seed=1000)
    print_summary(data)

    out_dir = Path(__file__).resolve().parents[3] / "experiments" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "research_validation_v13.json"
    out_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"\nSaved full JSON: {out_file}")