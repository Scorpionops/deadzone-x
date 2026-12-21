import time
from datetime import datetime, timezone
from src.deadzone.storage.database import (
    claim_pending_events,
    mark_sent,
    mark_acknowledged,
    mark_failed,
    reset_to_pending,
)
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.security.integrity import verify_event


def simulate_receiver_ack(event_id: str) -> bool:
    return bool(event_id and event_id.startswith("EVT-"))


class DeliveryEngine:
    def __init__(self, failover: FailoverManager):
        self.failover = failover

    def deliver_pending(self) -> dict:
        claimed = claim_pending_events()
        report = {
            "attempted": len(claimed),
            "acknowledged": 0,
            "failed": 0,
            "details": [],
        }

        for ev in claimed:
            if not verify_event(ev):
                mark_failed(ev["event_id"])
                report["failed"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "CORRUPTED_CHECKSUM",
                    "link": None,
                    "latency_ms": 0.0,
                })
                continue

            t0 = time.perf_counter_ns()
            ok, link = self.failover.transmit(ev["payload"])

            if not ok:
                reset_to_pending(ev["event_id"])
                latency_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 4)
                report["failed"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "NO_LINK_AVAILABLE_PENDING",
                    "link": link,
                    "priority": ev["priority"],
                    "latency_ms": latency_ms,
                })
                continue

            sent_time = datetime.now(timezone.utc).isoformat()
            mark_sent(ev["event_id"], sent_time)

            if simulate_receiver_ack(ev["event_id"]):
                ack_time = datetime.now(timezone.utc).isoformat()
                mark_acknowledged(ev["event_id"], ack_time)
                latency_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 4)
                report["acknowledged"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "ACKNOWLEDGED",
                    "link": link,
                    "priority": ev["priority"],
                    "latency_ms": latency_ms,
                })
            else:
                mark_failed(ev["event_id"])
                latency_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 4)
                report["failed"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "FAILED_NO_ACK",
                    "link": link,
                    "priority": ev["priority"],
                    "latency_ms": latency_ms,
                })

        return report