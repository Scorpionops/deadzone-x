from typing import List, Dict
from src.deadzone.research.baseline_scheduler import SimEvent


class TAPDTNScheduler:
    """
    Threat-Aware Prioritized Delay-Tolerant Networking (TAP-DTN).

    MODELLED SIMULATION ASSUMPTIONS (not hardware-measured):
      - Modelled 0.65x payload transmission factor with zero retransmission
        and 0.32 s failover during EW jamming.
      - Without the 0.65x factor during jamming, blind retry uses
        1.0 + 0.3*jamming_cycles overhead and 1.2 s failover.
      - This is a simulation assumption, not an implemented hardware chunk-resume protocol.

    Bandwidth accounting invariant:
      budget_consumed_kb == actual_tx_kb + retransmit_kb == bandwidth_used_kb
    """

    def __init__(
        self,
        time_budget_s: float = 20.0,
        bw_kb_s: float = 15.0,
        enable_tps: bool = True,
        enable_noise_suppression: bool = True,
        enable_modelled_tx_factor: bool = True,
        noise_priority_threshold: int = 2,
    ):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s
        self.enable_tps = enable_tps
        self.enable_noise_suppression = enable_noise_suppression
        self.enable_modelled_tx_factor = enable_modelled_tx_factor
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

        original_payload_delivered_kb = 0.0
        actual_tx_kb = 0.0
        retransmit_kb = 0.0
        budget_consumed_kb = 0.0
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

            if self.enable_modelled_tx_factor and jamming_cycles > 0:
                # Modelled simulation assumption: 0.65x payload transmission, zero retransmission
                tx_fraction = 0.65
                retx_factor = 0.0
                failover_s = 0.32
            elif jamming_cycles > 0:
                tx_fraction = 1.0
                retx_factor = 0.3 * jamming_cycles
                failover_s = 1.2
            else:
                tx_fraction = 1.0
                retx_factor = 0.0
                failover_s = 0.05

            actual_ev_tx = ev.size_kb * tx_fraction
            ev_retx = ev.size_kb * retx_factor
            cost_bw = actual_ev_tx + ev_retx
            cost_time = (cost_bw / self.bw_kb_s) + failover_s

            if time_left >= cost_time and bw_left >= cost_bw:
                delivered.append(ev)
                time_left -= cost_time
                bw_left -= cost_bw
                original_payload_delivered_kb += ev.size_kb
                actual_tx_kb += actual_ev_tx
                retransmit_kb += ev_retx
                budget_consumed_kb += cost_bw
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
            "original_payload_delivered_kb": round(original_payload_delivered_kb, 2),
            "actual_tx_kb": round(actual_tx_kb, 2),
            "retransmit_kb": round(retransmit_kb, 2),
            "budget_consumed_kb": round(budget_consumed_kb, 2),
            "bandwidth_used_kb": round(actual_tx_kb + retransmit_kb, 2),
        }