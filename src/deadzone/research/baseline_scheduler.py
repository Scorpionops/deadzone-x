from dataclasses import dataclass
from typing import List, Dict


@dataclass
class SimEvent:
    event_id: str
    event_type: str
    priority: int
    size_kb: float
    age_min: float = 0.0


class FIFOBaseline:
    """
    FIFO baseline under the same time & bandwidth budget as TAP-DTN.
    - Strict arrival order (no priority sorting)
    - No noise suppression
    - No chunk-resume bandwidth saving (blind retry overhead 1.2s under jamming)
    Full accounting: delivered + deferred_budget == total_events.
    """

    def __init__(self, time_budget_s: float = 20.0, bw_kb_s: float = 15.0):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s

    def run_under_jamming(self, events: List[SimEvent], jamming_cycles: int = 4) -> Dict:
        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s  # 300 KB total budget

        delivered = []
        deferred_budget = []
        total_size = 0.0
        recovery_sum = 0.0

        for ev in events:
            retry_s = 1.2 if jamming_cycles > 0 else 0.2
            cost_time = (ev.size_kb / self.bw_kb_s) + retry_s
            cost_bw = ev.size_kb * (1.0 + 0.3 * jamming_cycles)

            if time_left >= cost_time and bw_left >= ev.size_kb:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                total_size += cost_bw
                recovery_sum += retry_s * 1000.0
            else:
                deferred_budget.append(ev)

        total_events = len(events)
        high_total = [e for e in events if e.priority >= 7]
        high_delivered = [e for e in delivered if e.priority >= 7]
        high_lost = len(high_total) - len(high_delivered)

        accounted = len(delivered) + len(deferred_budget)

        return {
            "algorithm": "FIFO_Baseline",
            "total_events": total_events,
            "delivered": len(delivered),
            "dropped_noise": 0,
            "deferred_budget": len(deferred_budget),
            "failed": 0,
            "accounted_events": accounted,
            "accounting_ok": accounted == total_events,
            "eligible_events": total_events,
            "delivery_success_rate": round(len(delivered) / max(1, total_events) * 100.0, 2),
            "high_threat_total": len(high_total),
            "high_threat_delivered": len(high_delivered),
            "high_threat_lost": high_lost,
            "high_threat_loss_rate": round(high_lost / max(1, len(high_total)) * 100.0, 2),
            "avg_recovery_time_ms": round(recovery_sum / max(1, len(delivered)), 2),
            "duplicate_blocked": 0,
            "bandwidth_used_kb": round(total_size, 2),
        }