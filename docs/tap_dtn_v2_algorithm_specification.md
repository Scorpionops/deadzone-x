# DEADZONE-X Ω — TAP-DTN v2 Algorithm Specification (Phase 2)

**Document Version:** 1.0 (Phase 2 Design Deliverable)  
**Frozen Baseline Reference:** v1.4.1 (Code commit `657f196`, Results commit `b010f80`)  
**Status:** Design Specification — Pending Review Before Phase 3 Implementation  
**Design Rule:** Do NOT overwrite frozen v1.4.1 baseline or results. Compare v1.4.1 TPS against candidate v2 under identical seeds and budgets.

---

## D1 & D2: Formal Mathematical Model, Objective & Constraints

### Sets and Inputs
Let \(E = \{e_1, e_2, \dots, e_N\}\) be the set of queued events. Each event \(e_i\) has:
- Priority weight \(P_i \in \{1, 5, 7, 10\}\) (or continuous normalized \(P_i \in (0, 1]\))
- Event age \(a_i \ge 0\) (minutes since creation)
- Payload size \(s_i > 0\) (KB)
- Deadline / time-to-expire \(d_i > 0\) (seconds; default \(d_{max} = 300\text{ s}\) when unconstrained)
- Deferral count \(k_i \ge 0\) (number of times event was deferred due to budget/link)
- Link availability confidence \(L_i \in \{0, 0.7, 1.0\}\) from current link state (Primary=1.0, Secondary=0.7, None=0.0)

### System Budgets & Link-State Cost Model
- Time budget \(T_{max}\) (e.g., 20 s), bandwidth budget \(B_{max}\) (e.g., 300 KB), nominal rate \(R = B_{max}/T_{max}\) (KB/s).
- Under EW jamming / failover:
  - Baseline v1.4.1: FIFO retry overhead \(1.2\text{ s}\), retx factor \(0.3 \cdot j\); TAP v1.4.1 uses modelled \(0.65\times\) payload transmission factor, zero retransmission, \(0.32\text{ s}\) failover.
  - v2 must keep these as **modelled simulation assumptions**, parameterized via config so ablation can toggle them.
- If active link state = `NO_LINK` (\(L_i = 0\)), delivery is deferred (`PENDING`); no event is marked `ACKNOWLEDGED`.

### Objective Function
Maximize total delivered threat utility subject to hard time and bandwidth budgets:
\[
\max_{x_i \in \{0,1\}} \sum_{i=1}^{N} x_i \cdot U(e_i)
\]
where \(U(e_i) = P_i \cdot \mathbf{1}[\text{deadline met}]\), subject to:
\[
\sum_{i=1}^{N} x_i \cdot \text{cost}_{bw}(e_i) \le B_{max}, \qquad
\sum_{i=1}^{N} x_i \cdot \text{cost}_{t}(e_i) \le T_{max}
\]
and integrity constraints (\(x_i=0\) if SHA-256 checksum invalid or duplicate conflict).

---

## D3: Priority, Deadline, Age, Size, Link & Fairness Formulations

1. **Recency / Age Decay (preserved from v1.4.1):**
   \[
   A_i = \frac{1}{1 + \alpha_a \cdot a_i}, \quad \alpha_a = 0.05
   \]
2. **Deadline Urgency:**
   \[
   D_i = \text{clip}\left(1 - \frac{\text{remaining}_i}{d_{max}}, 0, 1\right)
   \]
   where \(\text{remaining}_i = \max(0, d_i - \text{elapsed}_i)\). Events whose deadline already passed are marked expired/lowest utility.
3. **Payload Size Normalization:**
   \[
   S_i = \frac{s_i}{10.0}
   \]
4. **Link-Aware Adjustments:**
   - If link state is `PRIMARY` (\(L=1.0\)): normal cost.
   - If `SECONDARY` (\(L=0.7\)): high-priority events get modest preference over tiny noise; cost model uses configured secondary parameters.
   - If `NO_LINK` (\(L=0.0\)): defer all pending events, preserve FIFO/TPS order in offline queue.
5. **Fairness / Starvation Control:**
   \[
   F_i = \min\left(1.0, \frac{k_i}{K_{max}}\right), \quad K_{max} = 5
   \]
   Every time an event is deferred, \(k_i \leftarrow k_i + 1\). This gives long-waiting events a bounded aging bonus so low/medium priority events cannot starve indefinitely under continuous high-threat streams.
6. **Frozen Baseline Score (v1.4.1 TPS — Reference Only):**
   \[
   \text{TPS}_{v1}(e_i) = \frac{P_i \cdot 10 \cdot A_i}{\max(1, s_i / 10)}
   \]
7. **Candidate TAP-DTN v2 Combined Score:**
   \[
   \text{Score}_{v2}(e_i) = w_p P_i + w_d D_i + w_a A_i + w_l L_i + w_f F_i - w_s S_i
   \]
   - Proposed initial weights (to be tuned ONLY on validation seeds, then frozen):
     \(w_p = 10.0,\; w_d = 3.0,\; w_a = 2.0,\; w_l = 1.0,\; w_f = 2.5,\; w_s = 0.8\).
   - Priority scale normalized to \(P_i \in \{0.1, 0.5, 0.7, 1.0\}\) during weight tuning so no single term arbitrarily dominates.
   - **Important:** v1 TPS remains frozen and selectable (`mode="v1_tps"`) for direct paired comparison against `mode="v2_combined"`.

---

## D4: Link-State Integration with Resilient Delivery Manager

Link state machine has 3 states:
1. `PRIMARY_VHF_AVAILABLE`: Primary route active.
2. `SECONDARY_LORA_FAILOVER`: Primary unavailable/jammed, Secondary active.
3. `NO_LINK_AVAILABLE`: Both unavailable → all pending events remain `PENDING` (or previously claimed reset to `PENDING`).

Scheduler ↔ Delivery Engine contract:
- Scheduler orders and selects a feasible prefix of events under \((T_{max}, B_{max})\).
- Delivery Engine claims via atomic SQLite `BEGIN IMMEDIATE` (`PENDING -> CLAIMED`), checks SHA-256 integrity, transmits via active link, marks `SENT`, and requires simulated/real receiver ACK before `ACKNOWLEDGED`.
- On failure/no-link/crash, `recover_stale_claims()` returns stale `CLAIMED/SENT` events to `PENDING` without data loss or duplicate delivery.

---

## D5: Algorithm Pseudocode

```text
Algorithm: TAP-DTN v2 Candidate Scheduling & Resilient Delivery
Input:
  E: list of queued events (each with event_id, P_i, a_i, s_i, d_i, k_i, checksum)
  T_max, B_max: time and bandwidth budgets
  LinkState L in {PRIMARY=1.0, SECONDARY=0.7, NONE=0.0}
  Mode M in {v1_tps, v2_combined}
  Weights W = (w_p, w_d, w_a, w_l, w_f, w_s)
Output:
  DeliveryReport + Updated Queue Accounting

1. If L == NONE:
     return {attempted: 0, acknowledged: 0, status: NO_LINK_AVAILABLE, all_pending_preserved: true}

2. For each event e_i in E:
     if not verify_integrity(e_i):
         mark_failed(e_i.event_id)  // corrupted checksum
         continue
     if e_i.event_id in seen_ids:
         duplicate_blocked += 1
         continue
     seen_ids.add(e_i.event_id)

     if M == v1_tps:
         score_i = (P_i * 10.0 * (1 / (1 + 0.05 * a_i))) / max(1.0, s_i / 10.0)
     else if M == v2_combined:
         A_i = 1.0 / (1.0 + 0.05 * a_i)
         D_i = clamp(1.0 - remaining_i / d_max, 0.0, 1.0)
         F_i = min(1.0, k_i / 5.0)
         S_i = s_i / 10.0
         P_norm = map_priority(P_i)  // e.g. 10->1.0, 7->0.7, 5->0.5, 1->0.1
         score_i = w_p*P_norm + w_d*D_i + w_a*A_i + w_l*L + w_f*F_i - w_s*S_i

3. Sort E by score_i descending (tie-break: smaller size, older created_at, event_id).

4. Greedy packing under (time_left = T_max, bw_left = B_max):
     For e_i in sorted E:
         if noise_suppression_enabled and jamming and P_i <= threshold:
             dropped_noise.append(e_i)
             continue
         (cost_bw, failover_s) = compute_cost(e_i, L, jamming)
         cost_t = cost_bw / R + failover_s
         if cost_t <= time_left and cost_bw <= bw_left:
             claim_atomic(e_i.event_id)  // PENDING -> CLAIMED
             transmit_via_active_link(e_i)
             if receiver_ack(e_i.event_id):
                 mark_acknowledged(e_i.event_id)
                 delivered.append(e_i)
                 time_left -= cost_t
                 bw_left -= cost_bw
             else:
                 mark_failed(e_i.event_id)
         else:
             defer(e_i)  // PENDING, increment k_i for fairness
             deferred_budget.append(e_i)

5. Enforce accounting invariant:
     delivered + dropped_noise + deferred_budget + duplicate_blocked == len(E)

6. Return DeliveryReport, metrics, and updated queue state.