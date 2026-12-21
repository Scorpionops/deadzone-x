from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import uuid
from typing import Optional
from config.settings import EVENT_PRIORITIES, NODE_ID, SECTOR


@dataclass
class Event:
    event_type: str
    confidence: int
    payload: str
    node_id: str = NODE_ID
    sector: str = SECTOR
    event_id: str = field(default_factory=lambda: f"EVT-{uuid.uuid4().hex[:8].upper()}")
    priority: int = 0
    status: str = "PENDING"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    delivered_at: Optional[str] = None
    checksum: str = ""

    def __post_init__(self):
        if not self.priority:
            self.priority = EVENT_PRIORITIES.get(self.event_type.upper(), 3)
        if not self.checksum:
            self.checksum = self.compute_checksum()

    def compute_checksum(self) -> str:
        canonical = json.dumps({
            "event_id": self.event_id,
            "node_id": self.node_id,
            "sector": self.sector,
            "event_type": self.event_type,
            "confidence": self.confidence,
            "priority": self.priority,
            "payload": self.payload,
            "created_at": self.created_at,
        }, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "node_id": self.node_id,
            "sector": self.sector,
            "event_type": self.event_type,
            "confidence": self.confidence,
            "priority": self.priority,
            "payload": self.payload,
            "status": self.status,
            "created_at": self.created_at,
            "delivered_at": self.delivered_at,
            "checksum": self.checksum,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())