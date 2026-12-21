# DEADZONE-X Ω — TAP-DTN v2 Algorithm Specification (Phase 2, v1.4)

**Document Version:** 1.4 (Final Documentation Gate Clarifications)  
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
- `PRIMARY`: \(R = R_{max}\), failover cost \(c_{fail}=0\)
- `SECONDARY`: \(R = R_{sec}\) (e.g. \(0.7 R_{max}\)), modelled \(c_{fail}=0.32\,\text{s}\)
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

### Objective ↔ Heuristic Score Relationship (Corrected)
The constrained subset selection is a 0–1 knapsack-type problem (NP-hard in general). TAP-DTN v2 uses a greedy skip-and-continue heuristic score:
\[
\text{Score}_{v2}(e_i) = w_p P_i^{norm} + w_d D_i + w_a A_i + w_f F_i - w_s S_i
\]

Relationship to the formal utility \(U(e_i)=P_i A_i\):
1. **Ranking surrogate, not exact linear approximation:** The additive terms \(w_p P_i^{norm} + w_a A_i\) are a **monotonic ranking surrogate** for the product \(P_i A_i\). The additive score does not mathematically reproduce the product; it preserves monotonic ordering in priority and recency while allowing other policy terms.
2. **Deadline term \(w_d D_i\):** Policy bonus for events approaching expiry, reducing missed-deadline risk not captured by \(U(e_i)\) alone.
3. **Fairness term \(w_f F_i\):** Anti-starvation bonus proportional to deferral count \(k_i\).
4. **Size penalty \(-w_s S_i\):** Opportunity-cost proxy; larger payloads consume more bandwidth budget, lowering utility-per-byte.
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

### Receiver-Side Idempotency & Atomicity Condition (Tightened)
Receiver durable store is keyed by `(event_id PRIMARY KEY, checksum)`.

**Required atomicity:** The receiver MUST perform the following in one ACID transaction (or an equivalent transactional inbox/outbox pattern):
1. Insert or check the `event_id` row in the durable inbox table with its `checksum` and processing state.
2. Record/queue the event’s side effect or outbox record.
3. Commit the transaction.
Only after commit may the receiver send `ACK_NEW` or `ACK_EXISTING`.

**Crash and retry semantics under this condition:**
- **Crash before commit:** no durable row, no side-effect record, no ACK. Retry arrives later and is processed normally.
- **Crash after commit but before ACK:** retry arrives; receiver sees the existing `event_id` with the same checksum and returns idempotent `ACK_EXISTING` without re-executing the side effect.
- **Duplicate retry after ACK:** receiver returns `ACK_EXISTING`; no duplicate processing.
- **Same `event_id`, different checksum:** receiver rejects with `INTEGRITY_CONFLICT` and does not overwrite.
- **External non-transactional side effects:** use an outbox table written in the same transaction as the inbox record; workers process outbox items with idempotency keys. In this case the guarantee is **at-least-once delivery with idempotent processing**, not unconditional at-most-once.

**Guarantee scope:** Under the stated transactional assumption, receiver-side idempotency plus sender-side SHA-256 deduplication prevents duplicate *processing* across lost-ACK and crash/retry scenarios. If side effects cannot be made atomic or idempotent, duplicate side effects remain possible and the claim must be limited accordingly.

---

## D5: Pseudocode (Skip-and-Continue Heuristic)

```text
Algorithm: TAP-DTN v2 Scheduling & Reliable Delivery (v1.4)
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

## D6: Complexity Analysis (Explicit)

Let \(N = |E|\) be the number of queued events, and let \(B\) be the total payload bytes hashed during integrity verification:
\[
B = \sum_{i=1}^{N} |	ext{payload}_i| 	ext{ bytes}
\]
assuming SHA-256 hashing is linear in payload size.

### Time Complexity
1. **Integrity verification (SHA-256):** \(O(B)\).
2. **Deadline classification and scoring:** \(O(N)\).
3. **Sorting valid events by heuristic score:** \(O(N \log N)\).
4. **Duplicate/seen-event checks in memory:** Python `set`/`dict` lookups are expected \(O(1)\), contributing \(O(N)\).
5. **Feasibility scan and DB state updates:** Each event may perform a bounded number of state checks/updates. If SQLite primary-key B-tree indexing is used per query, each lookup/update is \(O(\log N)\), giving \(O(N \log N)\) for the scan. If claims are batched or backed by an in-memory hash index, the scan is expected \(O(N)\).
6. **Accounting finalization:** \(O(N)\).

**Total time complexity:**
\[
T(N, B) = O(N \log N + B)
\]

### Space Complexity
- In-memory event lists, scoring buffers, outcome categories, and duplicate hash sets require \(O(N)\) auxiliary space.
- Payload byte buffers and SQLite on-disk tables are excluded from auxiliary space.

**Total auxiliary space:** \(O(N)\), excluding payload storage.

---

