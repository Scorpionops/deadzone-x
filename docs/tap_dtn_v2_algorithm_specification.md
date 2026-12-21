# DEADZONE-X Ω — TAP-DTN v2 Algorithm Specification (Phase 2, v1.2)

**Document Version:** 1.2 (Final Phase 2 Clarifications)  
**Frozen Baseline Reference:** v1.4.1 (Code commit `657f196`, Results commit `b010f80`) — DO NOT MODIFY OR REGENERATE BASELINE JSON  
**Status:** Design Specification — Pending Final Review Before Phase 3 Implementation  
**Design Rule:** v2 is implemented separately; v1.4.1 results and comparison configuration remain frozen.

---

## D1 & D2: Formal Model, Objective & Constraints

### Event Set & Inputs
Let \(E = \{e_1, \dots, e_N\}\). Each event \(e_i\) has:
- `event_id` (unique string)
- `priority` \(P_i \in \{1, 5, 7, 10\}\)
- `age_min` \(a_i \ge 0\)
- `size_kb` \(s_i > 0\)
- `time_to_live_s` \(d_i > 0\); remaining lifetime \(r_i = d_i - \text{elapsed}_i\)
- `deferral_count` \(k_i \ge 0\)
- `checksum` (full SHA-256)

### Link State \(L \in \{\text{PRIMARY}, \text{SECONDARY}, \text{NO\_LINK}\}\)
- `PRIMARY`: \(R = R_{max}\), \(c_{fail}=0\)
- `SECONDARY`: \(R = R_{sec}\) (e.g. \(0.7R_{max}\)), modelled \(c_{fail}=0.32\,\text{s}\)
- `NO_LINK`: no transmission; all eligible events become `DEFERRED_NO_LINK`

Link state affects batch rate, failover time, and feasibility—**not** the additive ranking score.

### Formal Constrained Utility Objective
\[
\max_{x_i \in \{0,1\}} \sum_{i=1}^{N} x_i U(e_i), \qquad
U(e_i) =
\begin{cases}
P_i \cdot \dfrac{1}{1 + 0.05 a_i}, & r_i > 0 \\
0, & r_i \le 0 \ (\text{EXPIRED})
\end{cases}
\]
Subject to:
\[
\sum_{i=1}^{N} x_i \operatorname{cost}_{bw}(e_i, L) \le B_{max}, \qquad
\sum_{i=1}^{N} x_i \operatorname{cost}_{t}(e_i, L) \le T_{max}
\]
\[
x_i = 0 \quad \text{if integrity invalid, duplicate conflict, or } r_i \le 0
\]

### Objective ↔ Heuristic Score Mapping (Clarification)
The constrained selection is a 0–1 knapsack-type problem (NP-hard in general). TAP-DTN v2 uses a greedy heuristic score:
\[
\text{Score}_{v2}(e_i) = w_p P_i^{norm} + w_d D_i + w_a A_i + w_f F_i - w_s S_i
\]
Relationship to the formal objective:
1. **Core utility term:** \(w_p P_i^{norm} + w_a A_i\) is a monotone linear approximation of \(U(e_i)=P_i \cdot A_i\) (priority × age recency).
2. **Deadline term \(w_d D_i\):** Lagrangian-style bonus for events approaching expiry, penalizing missed-deadline risk that \(U(e_i)\) alone does not capture.
3. **Fairness term \(w_f F_i\):** Lagrangian-style anti-starvation bonus proportional to deferral count \(k_i\), preventing starvation without changing utility definitions.
4. **Size penalty \(-w_s S_i\):** Approximates opportunity cost (cost per unit bandwidth); larger payloads consume more budget, lowering utility-per-byte.
5. **Heuristic status:** Greedy skip-and-continue with these weights is explicitly a **heuristic proxy**, not a globally optimal solver. Weights are tuned only on validation seeds and frozen before test evaluation.

---

## D3: Corrected Priority, Deadline, Age, Size & Fairness Formulations

1. **Deadline classification:** \(r_i \le 0 \Rightarrow\) `EXPIRED` (excluded; \(U=0\)). For \(r_i > 0\):
   \[
   D_i = \operatorname{clip}\!\left(1-\frac{r_i}{d_{max}}, 0, 1\right)\in[0,1)
   \]
2. **Age recency:** \(A_i = 1/(1+0.05 a_i)\)
3. **Size normalization:** \(S_i = s_i/10.0\)
4. **Fairness:** \(F_i = \min(1, k_i/K_{max})\), \(K_{max}=5\); increment \(k_i\) on budget deferral.
5. **Link state:** excluded from score; affects cost/rate and `NO_LINK` deferral only.
6. **Frozen v1.4.1 reference score:**
   \[
   \text{TPS}_{v1}(e_i)=\frac{P_i\cdot 10\cdot A_i}{\max(1, s_i/10)}
   \]
7. **Candidate v2 heuristic score:**
   \[
   \text{Score}_{v2}(e_i)=w_p P_i^{norm}+w_d D_i+w_a A_i+w_f F_i-w_s S_i
   \]
   Initial weights (validation-tuned then frozen): \(w_p=10,\;w_d=3,\;w_a=2,\;w_f=2.5,\;w_s=0.8\). Tie-break: priority desc, size asc, created_at asc, event_id lexicographic.

---

## D4: Link-State Integration, Delivery Contract & Receiver Idempotency

### Six-Stage Pipeline
1. Input validation & integrity verification
2. Deadline classification (`EXPIRED` excluded)
3. TAP-DTN scoring
4. Feasibility & resource allocation (link-dependent costs; `NO_LINK` defers all)
5. Reliable delivery (atomic claim, transmission-time resource accounting, ACK)
6. Final mutually exclusive accounting & metrics

### Transmission-Time Resource Accounting
Budget is deducted at transmission attempt (`SENT`), regardless of ACK outcome. Lost ACK does **not** refund time or bandwidth.

### State Machine
`PENDING → CLAIMED → SENT → ACKNOWLEDGED`  
Timeout/lost ACK: `SENT → RETRY_PENDING → PENDING` (retry if budget permits)  
Crash on `CLAIMED/SENT`: `recover_stale_claims() → PENDING`  
`ACKNOWLEDGED` is never retransmitted.

### Receiver-Side Idempotency & Crash Duplicate Prevention (Clarification)
1. **Receiver durable store:** keyed by `(event_id PRIMARY KEY, checksum)`. First accepted event is persisted and processed once.
2. **Idempotent ACK:** If the sender retries an event whose `event_id` already exists at the receiver with an identical `checksum`, the receiver does **not** re-process it; it returns an idempotent `ACK(existing)` so the sender can transition to `ACKNOWLEDGED`.
3. **Integrity conflict:** If `event_id` exists with a different `checksum`, the receiver rejects with `INTEGRITY_CONFLICT` and does not overwrite.
4. **Crash after receive, before ACK:** On restart, `recover_stale_claims()` returns `SENT` events to `PENDING`; retry reaches the receiver, which sees the existing row and replies `ACK(existing)` without duplicate side effects.
5. **Crash after ACK, before sender update:** Sender retries; receiver again replies `ACK(existing)`; sender marks `ACKNOWLEDGED`. No duplicate delivery.
6. **Prevention guarantee:** Receiver-side idempotency plus sender-side SHA-256 dedup guarantees **at-most-once processing** and **at-least-once retry delivery confirmation** within the model assumptions.

---

## D5: Pseudocode (Skip-and-Continue Heuristic)

```text
Algorithm: TAP-DTN v2 Scheduling & Reliable Delivery (v1.2)
Input:
  E: queued events (id, P, age, size, r_i, k_i, checksum)
  T_max, B_max, link L in {PRIMARY, SECONDARY, NO_LINK}
  Mode M in {v1_tps, v2_combined}; weights W
Output:
  DeliveryReport + mutually exclusive final accounting

Stage 1 — Validation & Integrity:
  For each e_i in E:
    if not verify_sha256(e_i): outcome[i] = REJECTED_INTEGRITY; continue
    if duplicate_conflict(e_i): outcome[i] = DUPLICATE_BLOCKED; continue
    valid.append(e_i)

Stage 2 — Deadline Classification:
  For each e_i in valid:
    if r_i <= 0: outcome[i] = EXPIRED
    else: eligible.append(e_i)

Stage 3 — Scoring:
  If L == NO_LINK:
     For each e_i in eligible: outcome[i] = DEFERRED_NO_LINK
     goto Stage 6
  For each e_i in eligible:
    if M == v1_tps:
       score_i = (P_i * 10 * (1/(1+0.05*a_i))) / max(1, s_i/10)
    else:
       D_i = clip(1 - r_i/d_max, 0, 1)
       A_i = 1/(1+0.05*a_i)
       F_i = min(1, k_i/5)
       S_i = s_i/10
       score_i = w_p*P_norm(P_i) + w_d*D_i + w_a*A_i + w_f*F_i - w_s*S_i
  Sort eligible by score_i desc (tie-break: P desc, size asc, age desc, id asc)

Stage 4 & 5 — Skip-and-Continue Feasibility + Reliable Delivery:
  time_left = T_max; bw_left = B_max
  For e_i in sorted eligible:
    if noise_suppression and jamming and P_i <= threshold:
       outcome[i] = DROPPED_NOISE; continue
    (cost_bw, failover_s) = link_cost(e_i, L, jamming)
    cost_t = cost_bw / R(L) + failover_s
    if cost_bw <= bw_left and cost_t <= time_left:
       atomic_claim(e_i)              // PENDING -> CLAIMED
       time_left -= cost_t            // DEDUCT AT TRANSMISSION ATTEMPT
       bw_left   -= cost_bw
       record_budget(cost_bw, actual_tx, retx)
       transmit(e_i, L)               // CLAIMED -> SENT
       ack = receiver_handle_idempotent(e_i)
       if ack == ACK_NEW or ACK_EXISTING:
          outcome[i] = ACKNOWLEDGED
       elif ack == INTEGRITY_CONFLICT:
          outcome[i] = REJECTED_INTEGRITY
       else:
          outcome[i] = RETRY_PENDING  // resources already spent; no refund
    else:
       defer_event(e_i); k_i += 1
       outcome[i] = DEFERRED_BUDGET

Stage 6 — Final Mutually Exclusive Accounting:
  Categories = {ACKNOWLEDGED, DROPPED_NOISE, DEFERRED_BUDGET,
                DEFERRED_NO_LINK, DUPLICATE_BLOCKED, REJECTED_INTEGRITY,
                EXPIRED, RETRY_PENDING}
  Require: sum(counts) == N and no event in two categories.