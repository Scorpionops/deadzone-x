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
    FIFO baseline under a common time/bandwidth budget.
    Modelled EW-jamming assumptions:
      - No priority sorting, no noise suppression, no chunk-resume.
      - Blind retry adds 1.2 s and 0.3 * jamming_cycles retransmit overhead.
    Bandwidth accounting is explicit and consistent:
      budget_consumed_kb == actual_tx_kb + retransmit_kb == bandwidth_used_kb
    """

    def __init__(self, time_budget_s: float = 20.0, bw_kb_s: float = 15.0):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s

    def run_under_jamming(self, events: List[SimEvent], jamming_cycles: int = 4) -> Dict:
        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s

        delivered = []
        deferred_budget = []
        original_payload_delivered_kb = 0.0
        actual_tx_kb = 0.0
        retransmit_kb = 0.0
        budget_consumed_kb = 0.0
        recovery_sum = 0.0

        for ev in events:
            retry_s = 1.2 if jamming_cycles > 0 else 0.2
            retx_factor = (0.3 * jamming_cycles) if jamming_cycles > 0 else 0.0
            cost_bw = ev.size_kb * (1.0 + retx_factor)
            cost_time = (cost_bw / self.bw_kb_s) + retry_s

            if time_left >= cost_time and bw_left >= cost_bw:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                original_payload_delivered_kb += ev.size_kb
                actual_tx_kb += ev.size_kb
                retransmit_kb += ev.size_kb * retx_factor
                budget_consumed_kb += cost_bw
                recovery_sum += retry_s * 1000.0
            else:
                deferred_budget.append(ev)

        total_events = len(events)
        eligible_events = total_events
        accounted = len(delivered) + len(deferred_budget)

        high_total = [e for e in events if e.priority >= 7]
        high_delivered = [e for e in delivered if e.priority >= 7]
        high_lost = len(high_total) - len(high_delivered)

        return {
            "algorithm": "FIFO_Baseline",
            "total_events": total_events,
            "eligible_events": eligible_events,
            "delivered": len(delivered),
            "dropped_noise": 0,
            "deferred_budget": len(deferred_budget),
            "duplicate_blocked": 0,
            "accounted_events": accounted,
            "accounting_ok": accounted == total_events,
            "overall_delivery_pct": round(len(delivered) / max(1, total_events) * 100.0, 2),
            "eligible_delivery_pct": round(len(delivered) / max(1, eligible_events) * 100.0, 2),
            "high_threat_total": len(high_total),
            "high_threat_delivered": len(high_delivered),
            "high_threat_lost": high_lost,
            "high_threat_loss_pct": round(high_lost / max(1, len(high_total)) * 100.0, 2),
            "avg_recovery_time_ms": round(recovery_sum / max(1, len(delivered)), 2),
            "original_payload_delivered_kb": round(original_payload_delivered_kb, 2),
            "actual_tx_kb": round(actual_tx_kb, 2),
            "retransmit_kb": round(retransmit_kb, 2),
            "budget_consumed_kb": round(budget_consumed_kb, 2),
            "bandwidth_used_kb": round(actual_tx_kb + retransmit_kb, 2),
        }