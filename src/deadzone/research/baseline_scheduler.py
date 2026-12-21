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
    Cost model under EW jamming (modelled simulation assumptions):
      - No priority ordering
      - No noise suppression
      - No chunk-resume: blind retransmit adds 1.2s and 1.3x byte overhead per event
    Accounting invariant:
      delivered + deferred_budget == total_events
    """

    def __init__(self, time_budget_s: float = 20.0, bw_kb_s: float = 15.0):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s

    def run_under_jamming(self, events: List[SimEvent], jamming_cycles: int = 4) -> Dict:
        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s

        delivered = []
        deferred_budget = []
        total_tx_kb = 0.0
        total_retx_kb = 0.0
        recovery_sum = 0.0

        for ev in events:
            retry_s = 1.2 if jamming_cycles > 0 else 0.2
            overhead = (1.0 + 0.3 * jamming_cycles) if jamming_cycles > 0 else 1.0
            cost_bw = ev.size_kb * overhead
            cost_time = (cost_bw / self.bw_kb_s) + retry_s

            if time_left >= cost_time and bw_left >= cost_bw:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                total_tx_kb += ev.size_kb
                total_retx_kb += max(0.0, cost_bw - ev.size_kb)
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
            "payload_tx_kb": round(total_tx_kb, 2),
            "retransmit_kb": round(total_retx_kb, 2),
            "bandwidth_used_kb": round(total_tx_kb + total_retx_kb, 2),
        }