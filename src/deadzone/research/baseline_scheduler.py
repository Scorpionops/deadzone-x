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
    """FIFO baseline: processes arrival order, blind retries during jamming."""
    def __init__(self, time_budget_s: float = 20.0, bw_kb_s: float = 15.0):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s

    def run_under_jamming(self, events: List[SimEvent], jamming_cycles: int = 4) -> Dict:
        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s  # 300 KB total budget
        delivered, lost = [], []
        total_size = 0.0
        recovery_sum = 0.0
        delivered_count = 0

        for ev in events:  # strict FIFO arrival order
            # Blind retry during EW jamming wastes 1.2s per event
            retry_cost = 1.2 if jamming_cycles > 0 else 0.2
            transfer_time = ev.size_kb / self.bw_kb_s
            cost_time = transfer_time + retry_cost
            cost_bw = ev.size_kb * (1.0 + 0.3 * jamming_cycles)  # wasted retry packets

            if time_left >= cost_time and bw_left >= ev.size_kb:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                total_size += cost_bw
                recovery_sum += retry_cost * 1000.0
                delivered_count += 1
            else:
                lost.append(ev)

        high_total = sum(1 for e in events if e.priority >= 7)
        high_lost = sum(1 for e in lost if e.priority >= 7)

        return {
            "algorithm": "FIFO_Baseline",
            "total_events": len(events),
            "delivered": len(delivered),
            "lost": len(lost),
            "delivery_success_rate": round(len(delivered) / max(1, len(events)) * 100, 1),
            "high_threat_loss_rate": round(high_lost / max(1, high_total) * 100, 1),
            "avg_recovery_time_ms": round(recovery_sum / max(1, delivered_count), 1),
            "duplicate_blocked": 0,
            "bandwidth_used_kb": round(total_size, 1),
        }