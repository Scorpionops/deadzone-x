from src.deadzone.research.tap_v2 import (
    V2Event,
    TAPDTNSchedulerV2,
    ReceiverInbox,
    OUTCOME_CATEGORIES,
)


def make_event(event_id, prio=10, size=10.0, age=0.0, rem=100.0, payload="x", deferral=0):
    return V2Event(
        event_id=event_id,
        event_type="HUMAN_INTRUDER" if prio >= 7 else "WIND_NOISE",
        priority=prio,
        size_kb=size,
        age_min=age,
        remaining_s=rem,
        deferral_count=deferral,
        payload_text=payload,
    )


def run_tests():
    results = []

    # T1: Accounting + Expired exclusion
    inbox = ReceiverInbox()
    events = [
        make_event("EVT-1", prio=10, rem=60),
        make_event("EVT-2", prio=10, rem=0),   # expired
        make_event("EVT-3", prio=1, rem=100),
    ]
    rep = TAPDTNSchedulerV2().run(events, link_state="PRIMARY", jamming_cycles=0, receiver_inbox=inbox)
    results.append(("1. Accounting sum == N", rep["accounting_ok"] and sum(rep["category_counts"].values()) == 3))
    results.append(("2. Expired excluded", rep["outcomes"]["EVT-2"] == "EXPIRED"))
    results.append(("3. Valid event ACKNOWLEDGED", rep["outcomes"]["EVT-1"] == "ACKNOWLEDGED"))

    # T2: NO_LINK defers all eligible
    inbox2 = ReceiverInbox()
    events2 = [make_event("EVT-N1", prio=10), make_event("EVT-N2", prio=5)]
    rep2 = TAPDTNSchedulerV2().run(events2, link_state="NO_LINK", receiver_inbox=inbox2)
    results.append(("4. NO_LINK -> DEFERRED_NO_LINK", all(v == "DEFERRED_NO_LINK" for v in rep2["outcomes"].values())))
    results.append(("5. NO_LINK inbox untouched", inbox2.inbox_count() == 0))

    # T3: Lost ACK -> RETRY_PENDING, budget not refunded, retry -> ACK_EXISTING idempotent
    inbox3 = ReceiverInbox()
    ev_lost = make_event("EVT-LOST", prio=10, size=20.0)
    sched3 = TAPDTNSchedulerV2(time_budget_s=5.0, bw_kb_s=5.0)
    rep3a = sched3.run([ev_lost], link_state="PRIMARY", receiver_inbox=inbox3, lost_ack_ids={"EVT-LOST"})
    results.append(("6. Lost ACK -> RETRY_PENDING", rep3a["outcomes"]["EVT-LOST"] == "RETRY_PENDING"))
    results.append(("7. Budget spent not refunded", rep3a["budget_consumed_kb"] > 0 and inbox3.inbox_count() == 1))

    rep3b = sched3.run([ev_lost], link_state="PRIMARY", receiver_inbox=inbox3, lost_ack_ids=set())
    results.append(("8. Retry idempotent -> ACKNOWLEDGED", rep3b["outcomes"]["EVT-LOST"] == "ACKNOWLEDGED" and inbox3.inbox_count() == 1))

    # T4: Integrity tamper & receiver conflict
    inbox4 = ReceiverInbox()
    e_ok = make_event("EVT-CONFLICT", prio=10, payload="orig")
    inbox4.handle_event("EVT-CONFLICT", e_ok.checksum)
    e_conflict = make_event("EVT-CONFLICT", prio=10, payload="tampered")
    rep4 = TAPDTNSchedulerV2().run([e_conflict], receiver_inbox=inbox4)
    results.append(("9. Receiver integrity conflict rejected", rep4["outcomes"]["EVT-CONFLICT"] == "REJECTED_INTEGRITY"))

    e_bad = make_event("EVT-BADHASH", prio=10, payload="bad")
    e_bad.checksum = "0" * 64
    rep4b = TAPDTNSchedulerV2().run([e_bad], receiver_inbox=ReceiverInbox())
    results.append(("10. Tampered checksum rejected", rep4b["outcomes"]["EVT-BADHASH"] == "REJECTED_INTEGRITY"))

    # T5: Skip-and-continue (large event deferred, small event delivered)
    inbox5 = ReceiverInbox()
    ev_big = make_event("EVT-BIG", prio=10, size=100.0)
    ev_small = make_event("EVT-SMALL", prio=7, size=5.0)
    sched5 = TAPDTNSchedulerV2(time_budget_s=1.0, bw_kb_s=10.0)  # 10KB budget
    rep5 = sched5.run([ev_big, ev_small], link_state="PRIMARY", receiver_inbox=inbox5)
    results.append(("11. Skip-and-continue works", rep5["outcomes"]["EVT-SMALL"] == "ACKNOWLEDGED" and rep5["outcomes"]["EVT-BIG"] == "DEFERRED_BUDGET"))

    # T6: Jamming noise suppression + bandwidth accounting invariant
    inbox6 = ReceiverInbox()
    ev_human = make_event("EVT-H", prio=10, size=15.0)
    ev_noise = make_event("EVT-W", prio=1, size=15.0)
    rep6 = TAPDTNSchedulerV2().run([ev_human, ev_noise], link_state="SECONDARY", jamming_cycles=4, receiver_inbox=inbox6)
    results.append(("12. Noise dropped under jamming", rep6["outcomes"]["EVT-W"] == "DROPPED_NOISE"))
    bw_ok = abs(rep6["budget_consumed_kb"] - rep6["bandwidth_used_kb"]) < 0.05 and abs(rep6["bandwidth_used_kb"] - (rep6["actual_tx_kb"] + rep6["retransmit_kb"])) < 0.05
    results.append(("13. Bandwidth invariant exact", bw_ok))
    results.append(("14. 8 outcome categories complete", all(k in rep6["category_counts"] for k in OUTCOME_CATEGORIES)))

    print("=== TAP-DTN v2 ACCEPTANCE TESTS (14 CHECKS) ===")
    for name, ok in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")

    all_ok = all(ok for _, ok in results)
    print(f"\nOVERALL: {'ALL 14 TESTS PASSED' if all_ok else 'SOME TESTS FAILED'}")
    return all_ok


if __name__ == "__main__":
    run_tests()