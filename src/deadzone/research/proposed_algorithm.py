from typing import List, Dict
from src.deadzone.research.baseline_scheduler import SimEvent


class TAPDTNScheduler:
    """
    Threat-Aware Prioritized Delay-Tolerant Networking (TAP-DTN).

    NOTE: Chunk-resume parameters (0.65 bandwidth factor, 0.32s failover)
    are MODELLED SIMULATION ASSUMPTIONS, not measured hardware results.

    Flags for ablation:
      - enable_tps: sort by Threat Priority Score
      - enable_noise_suppression: drop priority <= threshold during jamming
      - enable_chunk_resume: apply modelled 0.65x overhead & 0.32s failover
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
        total_tx_kb = 0.0
        total_retx_kb = 0.0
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

            if self.enable_chunk_resume and jamming_cycles > 0:
                # Modelled chunk-resume assumption (not hardware-measured)
                overhead = 0.65
                failover_s = 0.32
            elif jamming_cycles > 0:
                overhead = 1.0 + 0.3 * jamming_cycles
                failover_s = 1.2
            else:
                overhead = 1.0
                failover_s = 0.05

            cost_bw = ev.size_kb * overhead
            cost_time = (cost_bw / self.bw_kb_s) + failover_s

            if time_left >= cost_time and bw_left >= cost_bw:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                total_tx_kb += ev.size_kb
                if overhead > 1.0:
                    total_retx_kb += (overhead - 1.0) * ev.size_kb
                recovery_sum += failover_s * 1000.0
            else:
                deferred_budget.append(ev)

        total_events = len(events)
        accounted = len(delivered) + len(dropped_noise) + len(deferred_budget) + duplicate_blocked
        eligible_events = total_events - len(dropped_noise) - duplicate_blocked

        high_total = [e for e in events if e.priority >= 7]
        high_delivered = [e for e in delivered if e.priority >= 7]
        high_lost = len(high_total) - len(high_delivered)

        return {
            "algorithm": "TAP-DTN_Proposed",
            "total_events": total_events,
            "eligible_events": eligible_events,
            "delivered": len(delivered),
            "dropped_noise": len(dropped_noise),
            "deferred_budget": len(deferred_budget),
            "duplicate_blocked": duplicate_blocked,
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