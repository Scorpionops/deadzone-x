# DEADZONE-X Ω — TAP-DTN v2 Algorithm Specification (Phase 2, v1.1)

**Document Version:** 1.1 (Revised after Phase 2 Mathematical Review)  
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
- `time_to_live_s` (deadline) \(d_i > 0\); remaining lifetime \(r_i = d_i - \text{elapsed}_i\)
- `deferral_count` \(k_i \ge 0\)
- `checksum` (full SHA-256)

### Link State \(L \in \{\text{PRIMARY}, \text{SECONDARY}, \text{NO\_LINK}\}\)
- `PRIMARY`: \(R = R_{max}\), retry/failover cost \(c_{fail} = 0\)
- `SECONDARY`: \(R = R_{sec}\) (e.g. \(0.7 R_{max}\)), failover \(c_{fail} = 0.32\,\text{s}\) (modelled)
- `NO_LINK`: no transmission permitted; all eligible events become `DEFERRED_NO_LINK`

**Important:** Link state is a batch-level transmission condition affecting cost/rate and feasibility—it is **not** an additive constant in the per-event ranking score.

### Formal Constrained Objective
Maximize total delivered critical utility over selected events \(D \subseteq E\):
\[
\max_{x_i \in \{0,1\}} \sum_{i=1}^{N} x_i U(e_i),
\quad
U(e_i) =
\begin{cases}
P_i \cdot \dfrac{1}{1 + 0.05 a_i}, & r_i > 0 \text{ (valid deadline)} \\
0, & r_i \le 0 \text{ (expired / excluded)}
\end{cases}
\]
Subject to:
\[
\sum_{i=1}^{N} x_i \operatorname{cost}_{bw}(e_i, L) \le B_{max}, \qquad
\sum_{i=1}^{N} x_i \operatorname{cost}_{t}(e_i, L) \le T_{max}
\]
\[
x_i = 0 \text{ if integrity invalid, duplicate conflict, or } r_i \le 0
\]
where \(\operatorname{cost}_{bw}(e_i, L) = s_i \cdot f_{tx}(L)\), \(\operatorname{cost}_{t}(e_i, L) = \frac{\operatorname{cost}_{bw}(e_i,L)}{R(L)} + c_{fail}(L)\).

### Relationship Between Objective and Heuristic Score
The constrained subset selection is a variant of a 0–1 knapsack problem (NP-hard in general). TAP-DTN v2 uses a **greedy skip-and-continue heuristic** that ranks valid events by a weighted priority/cost score. The score is explicitly a **heuristic proxy**, not a proof of global optimality.

---

## D3: Corrected Priority, Deadline, Age, Size & Fairness Formulations

### 1. Deadline Classification (Boundary Fix)
- If \(r_i \le 0\): event is classified `EXPIRED` and **excluded from scheduling**; utility \(U(e_i)=0\); `D_i` is not used.
- If \(r_i > 0\):
\[
D_i = \operatorname{clip}\left(1 - \frac{r_i}{d_{max}}, 0, 1\right) \in [0, 1)
\]
(with \(d_{max} = 300\,\text{s}\) default). Expired events can never receive high urgency.

### 2. Age Recency
\[
A_i = \frac{1}{1 + 0.05 a_i}
\]

### 3. Size Normalization
\[
S_i = \frac{s_i}{10.0}
\]

### 4. Fairness / Anti-Starvation Bonus
\[
F_i = \min\left(1.0, \frac{k_i}{K_{max}}\right), \quad K_{max} = 5
\]
When an event is deferred due to budget, \(k_i \leftarrow k_i + 1\).

### 5. Link State Handling (Non-Constant)
Link state \(L\) is **excluded from the additive score**. It only affects:
- Available budget/rate for the batch,
- Whether events are deferred (`NO_LINK`),
- Transmission cost \(f_{tx}(L)\) and failover time \(c_{fail}(L)\).
Thus link state changes feasibility and resource allocation, not ranking identity.

### 6. Frozen v1.4.1 Score (Reference Mode)
\[
\text{TPS}_{v1}(e_i) = \frac{P_i \cdot 10 \cdot A_i}{\max(1, s_i/10)}
\]

### 7. Candidate TAP-DTN v2 Score (Heuristic)
For valid events (\(r_i > 0\)):
\[
\text{Score}_{v2}(e_i) = w_p P_i^{norm} + w_d D_i + w_a A_i + w_f F_i - w_s S_i
\]
- \(P_i^{norm}\): normalized priority (e.g. 10→1.0, 7→0.7, 5→0.5, 1→0.1).
- Proposed initial weights (tuned only on validation seeds, then frozen):
  \(w_p=10.0,\; w_d=3.0,\; w_a=2.0,\; w_f=2.5,\; w_s=0.8\).
- Tie-break: higher priority, smaller \(s_i\), older `created_at`, lexicographic `event_id`.

---

## D4: Link-State Integration & Reliable Delivery Contract

### Six-Stage Pipeline
1. **Input validation:** ID, timestamps, metadata, full SHA-256 verification → invalid becomes `REJECTED_INTEGRITY`.
2. **Deadline classification:** \(r_i \le 0\) → `EXPIRED`; valid events proceed.
3. **TAP-DTN scoring:** compute \(\text{Score}_{v2}\) (or `TPS_v1` in reference mode).
4. **Feasibility & resource allocation:** skip-and-continue greedy under \(T_{max}, B_{max}\) using active link \(L\); `NO_LINK` defers all valid events as `DEFERRED_NO_LINK`.
5. **Reliable delivery:** atomic claim (`PENDING -> CLAIMED`), immediate transmission-attempt resource accounting (`CLAIMED -> SENT`), receiver ACK confirmation (`SENT -> ACKNOWLEDGED`).
6. **Final accounting & metrics:** every event gets exactly one terminal category; non-acknowledged sent events become `RETRY_PENDING` (not refunded).

### Transmission-Time Resource Accounting (Critical Fix)
- Budget \((\text{time}, \text{bytes})\) is deducted **at transmission attempt** (`SENT`), regardless of whether ACK arrives.
- Lost ACK does **not** restore bandwidth or time. Those resources are recorded in `actual_tx_kb` / `retransmit_kb` / `budget_consumed_kb`.
- A retry of a `RETRY_PENDING` event consumes additional budget only if remaining budget allows.

### State Machine
`PENDING` → `CLAIMED` → `SENT` → `ACKNOWLEDGED`  
&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;↘ `RETRY_PENDING` (timeout / lost ACK) → `PENDING` (eligible for retry)  
`CLAIMED`/`SENT` on crash → recovered to `PENDING` via `recover_stale_claims()`  
`ACKNOWLEDGED` is never retransmitted.

---

## D5: Corrected Pseudocode (Skip-and-Continue Heuristic)

```text
Algorithm: TAP-DTN v2 Scheduling & Reliable Delivery (v1.1)
Input:
  E: queued events (id, P, age, size, remaining_lifetime r_i, deferral_count k_i, checksum)
  T_max, B_max, active link L in {PRIMARY, SECONDARY, NO_LINK}
  Mode M in {v1_tps, v2_combined}; weights W = (w_p, w_d, w_a, w_f, w_s)
Output:
  Report + mutually exclusive final accounting

Stage 1 — Input Validation & Integrity:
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

Stage 4 & 5 — Skip-and-Continue Greedy Feasibility + Reliable Delivery:
  time_left = T_max; bw_left = B_max
  For e_i in sorted eligible:   // skip-and-continue: do NOT stop at first non-fit
    if noise_suppression and jamming and P_i <= threshold:
       outcome[i] = DROPPED_NOISE; continue
    (cost_bw, failover_s) = link_cost(e_i, L, jamming)   // modelled assumptions
    cost_t = cost_bw / R(L) + failover_s
    if cost_bw <= bw_left and cost_t <= time_left:
       atomic_claim(e_i)                    // PENDING -> CLAIMED
       time_left -= cost_t                  // DEDUCT AT TRANSMISSION ATTEMPT
       bw_left   -= cost_bw
       record_budget(cost_bw, actual_tx, retx)
       transmit(e_i, L)                     // CLAIMED -> SENT
       if receiver_ack(e_i):
          outcome[i] = ACKNOWLEDGED
       else:
          outcome[i] = RETRY_PENDING        // resources already spent; no refund
    else:
       defer_event(e_i); k_i += 1
       outcome[i] = DEFERRED_BUDGET

Stage 6 — Final Accounting & Invariant:
  Categories = {ACKNOWLEDGED, DROPPED_NOISE, DEFERRED_BUDGET,
                DEFERRED_NO_LINK, DUPLICATE_BLOCKED, REJECTED_INTEGRITY,
                EXPIRED, RETRY_PENDING}
  Every event in E must appear in EXACTLY ONE category:
    sum(counts) == N