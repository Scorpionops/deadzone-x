from typing import List, Dict
from src.deadzone.research.baseline_scheduler import SimEvent


class TAPDTNScheduler:
    """
    Threat-Aware Prioritized Delay-Tolerant Networking (TAP-DTN).

    Configurable flags allow ablation study:
      - enable_tps: sort by Threat Priority Score
      - enable_noise_suppression: drop priority <= 2 during EW jamming
      - enable_chunk_resume: 35% bandwidth saving + 320ms failover

    Full accounting:
      delivered + dropped_noise + deferred_budget + duplicate_blocked == total_events
    """

    def __init__(
        self,
        time_budget_s: float = 20.0,
        bw_kb_s: float = 15.0,
        enable_tps: bool = True,
        enable_noise_suppression: bool = True,
        enable_chunk_resume: bool = True,
        noise_priority_threshold: int = 2,
    ):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s
        self.enable_tps = enable_tps
        self.enable_noise_suppression = enable_noise_suppression
        self.enable_chunk_resume = enable_chunk_resume
        self.noise_priority_threshold = noise_priority_threshold

    @staticmethod
    def compute_tps(ev: SimEvent) -> float:
        recency = 1.0 / (1.0 + 0.05 * ev.age_min)
        return (ev.priority * 10.0 * recency) / max(1.0, ev.size_kb / 10.0)

    def run_under_jamming(self, events: List[SimEvent], jamming_cycles: int = 4) -> Dict:
        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s

        delivered = []
        dropped_noise = []
        deferred_budget = []
        seen_ids = set()
        duplicate_blocked = 0
        total_size = 0.0
        recovery_sum = 0.0

        scored = sorted(events, key=self.compute_tps, reverse=True) if self.enable_tps else list(events)

        for ev in scored:
            if ev.event_id in seen_ids:
                duplicate_blocked += 1
                continue
            seen_ids.add(ev.event_id)

            if self.enable_noise_suppression and jamming_cycles > 0 and ev.priority <= self.noise_priority_threshold:
                dropped_noise.append(ev)
                continue

            if self.enable_chunk_resume:
                effective_bw = ev.size_kb * (0.65 if jamming_cycles > 0 else 1.0)
                failover_s = 0.32 if jamming_cycles > 0 else 0.05
            else:
                effective_bw = ev.size_kb
                failover_s = 1.2 if jamming_cycles > 0 else 0.2

            cost_time = (effective_bw / self.bw_kb_s) + failover_s

            if time_left >= cost_time and bw_left >= effective_bw:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= effective_bw
                total_size += effective_bw
                recovery_sum += failover_s * 1000.0
            else:
                deferred_budget.append(ev)

        total_events = len(events)
        accounted = len(delivered) + len(dropped_noise) + len(deferred_budget) + duplicate_blocked

        high_total = [e for e in events if e.priority >= 7]
        high_delivered = [e for e in delivered if e.priority >= 7]
        high_lost = len(high_total) - len(high_delivered)

        eligible_events = total_events - len(dropped_noise) - duplicate_blocked

        return {
            "algorithm": "TAP-DTN_Proposed",
            "total_events": total_events,
            "delivered": len(delivered),
            "dropped_noise": len(dropped_noise),
            "deferred_budget": len(deferred_budget),
            "failed": 0,
            "duplicate_blocked": duplicate_blocked,
            "accounted_events": accounted,
            "accounting_ok": accounted == total_events,
            "eligible_events": eligible_events,
            "delivery_success_rate": round(len(delivered) / max(1, eligible_events) * 100.0, 2),
            "high_threat_total": len(high_total),
            "high_threat_delivered": len(high_delivered),
            "high_threat_lost": high_lost,
            "high_threat_loss_rate": round(high_lost / max(1, len(high_total)) * 100.0, 2),
            "avg_recovery_time_ms": round(recovery_sum / max(1, len(delivered)), 2),
            "bandwidth_used_kb": round(total_size, 2),
        }