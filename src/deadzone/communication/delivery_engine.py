from datetime import datetime, timezone
from src.deadzone.storage.database import get_pending_events, mark_delivered
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.security.integrity import verify_event


class DeliveryEngine:
    def __init__(self, failover: FailoverManager):
        self.failover = failover

    def deliver_pending(self) -> dict:
        pending = get_pending_events()
        report = {
            "attempted": len(pending),
            "delivered": 0,
            "failed": 0,
            "details": [],
        }

        for ev in pending:
            if not verify_event(ev):
                report["failed"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "CORRUPTED_CHECKSUM",
                    "link": None,
                })
                continue

            ok, link = self.failover.transmit(ev["payload"])
            if ok:
                now = datetime.now(timezone.utc).isoformat()
                mark_delivered(ev["event_id"], now)
                report["delivered"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "DELIVERED",
                    "link": link,
                    "priority": ev["priority"],
                })
            else:
                report["failed"] += 1
                report["details"].append({
                    "event_id": ev["event_id"],
                    "status": "PENDING",
                    "link": link,
                    "priority": ev["priority"],
                })

        return report