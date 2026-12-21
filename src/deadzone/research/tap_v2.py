from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

OUTCOME_CATEGORIES = (
    "ACKNOWLEDGED",
    "DROPPED_NOISE",
    "DEFERRED_BUDGET",
    "DEFERRED_NO_LINK",
    "DUPLICATE_BLOCKED",
    "REJECTED_INTEGRITY",
    "EXPIRED",
    "RETRY_PENDING",
)


@dataclass
class V2Event:
    event_id: str
    event_type: str
    priority: int
    size_kb: float
    age_min: float = 0.0
    remaining_s: float = 300.0
    deferral_count: int = 0
    payload_text: str = ""
    checksum: str = ""

    def compute_checksum(self) -> str:
        canonical = json.dumps({
            "event_id": self.event_id,
            "event_type": self.event_type,
            "priority": self.priority,
            "size_kb": round(self.size_kb, 4),
            "payload_text": self.payload_text,
        }, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def __post_init__(self):
        if not self.checksum:
            self.checksum = self.compute_checksum()


class ReceiverInbox:
    """SQLite ACID receiver inbox + outbox for idempotent ACK handling."""

    def __init__(self, db_path: str | Path = ":memory:"):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self.db_path,
            isolation_level=None,
            check_same_thread=False,
        )
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS receiver_inbox (
                    event_id TEXT PRIMARY KEY,
                    checksum TEXT NOT NULL,
                    processed INTEGER NOT NULL DEFAULT 1
                )
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS receiver_outbox (
                    outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    checksum TEXT NOT NULL
                )
            """)
            self._conn.commit()

    def handle_event(self, event_id: str, checksum: str) -> str:
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                row = self._conn.execute(
                    "SELECT checksum FROM receiver_inbox WHERE event_id = ?",
                    (event_id,)
                ).fetchone()

                if row is not None:
                    self._conn.execute("COMMIT")
                    return "ACK_EXISTING" if row[0] == checksum else "INTEGRITY_CONFLICT"

                self._conn.execute(
                    "INSERT INTO receiver_inbox(event_id, checksum, processed) VALUES (?, ?, 1)",
                    (event_id, checksum)
                )
                self._conn.execute(
                    "INSERT INTO receiver_outbox(event_id, checksum) VALUES (?, ?)",
                    (event_id, checksum)
                )
                self._conn.execute("COMMIT")
                return "ACK_NEW"
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def inbox_count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM receiver_inbox").fetchone()[0])


class TAPDTNSchedulerV2:
    def __init__(
        self,
        time_budget_s: float = 20.0,
        bw_kb_s: float = 15.0,
        w_p: float = 10.0,
        w_d: float = 3.0,
        w_a: float = 2.0,
        w_f: float = 2.5,
        w_s: float = 0.8,
        d_max: float = 300.0,
        noise_priority_threshold: int = 2,
        modelled_tx_factor: bool = True,
        mode: str = "v2_combined",
    ):
        self.time_budget_s = time_budget_s
        self.bw_kb_s = bw_kb_s
        self.w_p = w_p
        self.w_d = w_d
        self.w_a = w_a
        self.w_f = w_f
        self.w_s = w_s
        self.d_max = d_max
        self.noise_priority_threshold = noise_priority_threshold
        self.modelled_tx_factor = modelled_tx_factor
        self.mode = mode

    @staticmethod
    def score_v1(ev: V2Event) -> float:
        age_factor = 1.0 / (1.0 + 0.05 * ev.age_min)
        return (ev.priority * 10.0 * age_factor) / max(1.0, ev.size_kb / 10.0)

    def score_v2(self, ev: V2Event) -> float:
        p_norm = ev.priority / 10.0
        d_i = max(0.0, min(1.0, 1.0 - ev.remaining_s / self.d_max))
        a_i = 1.0 / (1.0 + 0.05 * ev.age_min)
        f_i = min(1.0, ev.deferral_count / 5.0)
        s_i = ev.size_kb / 10.0
        return (
            self.w_p * p_norm
            + self.w_d * d_i
            + self.w_a * a_i
            + self.w_f * f_i
            - self.w_s * s_i
        )

    def _link_cost(
        self, ev: V2Event, link_state: str, jamming_cycles: int
    ) -> tuple[float, float, float, float]:
        if link_state == "SECONDARY" or jamming_cycles > 0:
            if self.modelled_tx_factor:
                tx_frac = 0.65
                retx_factor = 0.0
                failover_s = 0.32
            else:
                tx_frac = 1.0
                retx_factor = 0.3 * max(1, jamming_cycles)
                failover_s = 1.2
        else:
            tx_frac = 1.0
            retx_factor = 0.0
            failover_s = 0.05

        actual_tx = ev.size_kb * tx_frac
        retx = ev.size_kb * retx_factor
        cost_bw = actual_tx + retx
        cost_t = (cost_bw / self.bw_kb_s) + failover_s
        return cost_bw, cost_t, actual_tx, retx

    def run(
        self,
        events: List[V2Event],
        link_state: str = "PRIMARY",
        jamming_cycles: int = 0,
        receiver_inbox: Optional[ReceiverInbox] = None,
        lost_ack_ids: Optional[Set[str]] = None,
        verify_checksum: bool = True,
    ) -> Dict:
        if receiver_inbox is None:
            receiver_inbox = ReceiverInbox()

        lost_ack_ids = lost_ack_ids or set()
        outcomes: Dict[str, str] = {e.event_id: "" for e in events}
        category_counts = {c: 0 for c in OUTCOME_CATEGORIES}

        time_left = self.time_budget_s
        bw_left = self.bw_kb_s * self.time_budget_s

        actual_tx_kb = 0.0
        retx_kb = 0.0
        budget_consumed_kb = 0.0
        delivered = 0

        seen_ids: Dict[str, str] = {}
        valid: List[V2Event] = []

        # Stage 1: Validation & Integrity
        for ev in events:
            if verify_checksum and ev.checksum != ev.compute_checksum():
                outcomes[ev.event_id] = "REJECTED_INTEGRITY"
                continue
            if ev.event_id in seen_ids:
                if seen_ids[ev.event_id] == ev.checksum:
                    outcomes[ev.event_id] = "DUPLICATE_BLOCKED"
                else:
                    outcomes[ev.event_id] = "REJECTED_INTEGRITY"
                continue
            seen_ids[ev.event_id] = ev.checksum
            valid.append(ev)

        # Stage 2: Deadline Classification
        eligible: List[V2Event] = []
        for ev in valid:
            if ev.remaining_s <= 0:
                outcomes[ev.event_id] = "EXPIRED"
            else:
                eligible.append(ev)

        # Stage 3-5: Scoring & Reliable Delivery
        if link_state == "NO_LINK":
            for ev in eligible:
                outcomes[ev.event_id] = "DEFERRED_NO_LINK"
        else:
            scored = sorted(
                eligible,
                key=lambda e: (
                    -self.score_v1(e) if self.mode == "v1_tps" else -self.score_v2(e),
                    -e.priority,
                    e.size_kb,
                    e.age_min,
                    e.event_id,
                ),
            )

            for ev in scored:
                if jamming_cycles > 0 and ev.priority <= self.noise_priority_threshold:
                    outcomes[ev.event_id] = "DROPPED_NOISE"
                    continue

                cost_bw, cost_t, actual_tx, retx = self._link_cost(ev, link_state, jamming_cycles)

                if cost_bw <= bw_left and cost_t <= time_left:
                    # Deduct at transmission attempt (no refund on lost ACK)
                    time_left -= cost_t
                    bw_left -= cost_bw
                    budget_consumed_kb += cost_bw
                    actual_tx_kb += actual_tx
                    retx_kb += retx

                    ack = receiver_inbox.handle_event(ev.event_id, ev.checksum)

                    if ack in ("ACK_NEW", "ACK_EXISTING") and ev.event_id not in lost_ack_ids:
                        outcomes[ev.event_id] = "ACKNOWLEDGED"
                        delivered += 1
                    elif ack == "INTEGRITY_CONFLICT":
                        outcomes[ev.event_id] = "REJECTED_INTEGRITY"
                    else:
                        outcomes[ev.event_id] = "RETRY_PENDING"
                else:
                    ev.deferral_count += 1
                    outcomes[ev.event_id] = "DEFERRED_BUDGET"

        # Stage 6: Final Mutually Exclusive Accounting
        for ev in events:
            cat = outcomes[ev.event_id]
            if cat not in category_counts:
                raise ValueError(f"Invalid outcome category: {cat}")
            category_counts[cat] += 1

        accounted_total = sum(category_counts.values())
        accounting_ok = accounted_total == len(events)

        return {
            "outcomes": outcomes,
            "category_counts": category_counts,
            "accounting_ok": accounting_ok,
            "delivered": delivered,
            "budget_consumed_kb": round(budget_consumed_kb, 2),
            "actual_tx_kb": round(actual_tx_kb, 2),
            "retransmit_kb": round(retx_kb, 2),
            "bandwidth_used_kb": round(actual_tx_kb + retx_kb, 2),
            "time_left_s": round(time_left, 3),
            "bw_left_kb": round(bw_left, 2),
        }