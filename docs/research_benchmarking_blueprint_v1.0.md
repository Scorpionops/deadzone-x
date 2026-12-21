# DEADZONE-X Ω — International Research Benchmarking Blueprint v1.0

**Project:** DEADZONE-X Ω (Indian Army ADB PS-59 + PS-111 Integrated Research Prototype)  
**Organization:** ARIX GROUPS  
**Baseline Frozen Release:** v1.4.1 (Code commit 657f196, Results commit b010f80)  
**Target Venues:** IEEE Conference (INDICON / TENCON / ICCCNT) → IEEE Access / OJVT / TMC  

---

## 1. Research Problem Statement & Central Hypothesis

**Central Research Question:**  
Can a threat-aware, priority-driven, delay-tolerant scheduling framework improve the delivery of critical events and communication continuity under intermittent connectivity and constrained bandwidth without compromising reliability or fairness?

**Gap Addressed:**  
Existing DTN surveys and priority/RL/load-balancing routing schemes (IEEE 2012–2025) optimize single-layer routing or queue balance, but lack an integrated defence-oriented edge framework combining threat-priority scoring, EW-jamming noise suppression, modelled transmission reduction, atomic delivery claims, and receiver-ACK reliability under strict time/bandwidth budgets.

---

## 2. Literature Review & Comparison Matrix

| Paper / Standard | Year | Domain | Main Contribution | Limitation / Gap vs DEADZONE-X Ω |
| :--- | :---: | :--- | :--- | :--- |
| Disruption-Tolerant Networking: A Comprehensive Survey (IEEE) | 2012 | DTN Foundations | Store-carry-forward architecture, forwarding & scheduling challenges | No threat-priority defence edge integration |
| Routing in Delay/Disruption Tolerant Networks (IEEE) | 2013 | DTN Routing | Survey of routing/evaluation metrics | Routing-focused; no scheduler + failover + integrity unified prototype |
| Combining SDN and DTN Concepts with Deep RL (IEEE OJVT, DOI: 10.1109/OJVT.2024.3396637) | 2024 | SDN + DTN + RL | Adaptive buffer/routing scheduling incl. FIFO/EDF | Requires RL training/heavy compute; no offline SQLite ACK/crash recovery layer |
| Vehicular DTN Deterministic Bundle Relaying (IEEE Access, DOI: 10.1109/ACCESS.2024.3400408) | 2024 | Deterministic DTN | Deterministic relay/queueing delay models | Vehicular mobility focus; no tactical jamming noise-drop + atomic claim |
| Comparing Statistical, Analytical, Learning Routing for DTN (ACM, DOI: 10.1145/3665927) | 2025 | DTN Routing | Probabilistic/analytical/Q-learning comparison | Single-layer routing benchmark; lacks TPS + deadline/fairness objective |
| Load-Balancing Enhancement to Schedule-Aware Bundle Routing (Wiley, DOI: 10.1002/sat.1549) | 2025 | Congestion/Channel DTN | Route selection & congestion load balancing | Does not address critical-event threat loss under hard EW jamming |
| IETF RFC 9171 (Bundle Protocol v7) | 2022 | Standard | BPv7 store-carry-forward specification | Standard reference only; not yet implemented in prototype |

---

## 3. Research Gap & Contributions

1. **Algorithmic Gap:** Existing DTN schedulers optimize delay/fairness or RL routing separately; none combine dynamic **Threat Priority Score (TPS)**, jamming-time noise suppression, and explicit transmission-volume modelling under a hard dual budget (time + bytes).
2. **System Resilience Gap:** Existing prototypes rarely unify atomic SQLite event claiming (`BEGIN IMMEDIATE`), receiver ACK distinction (`SENT` vs `ACKNOWLEDGED`), crash recovery (`recover_stale_claims`), and full SHA-256 integrity conflict detection.
3. **Proposed Three-Component Architecture:**
   - **TAP-DTN Scheduler (Core Algorithm):** Threat-aware, deadline/fairness-capable scheduling.
   - **Resilient Delivery Manager:** Primary/Secondary simulated failover, ACK tracking, retries.
   - **Reliability & Integrity Layer:** SHA-256, duplicate/conflict detection, atomic claims, crash recovery.

---

## 4. TAP-DTN Formulation (v1.4.1 Frozen Baseline → v2 Candidate)

### 4.1 Frozen v1.4.1 Baseline TPS
\[
\text{TPS}(e) = \frac{w(e) \cdot \text{recency}(e)}{\max(1, s(e)/10)}
\]
where \(w(e) \in \{10,7,5,1\}\), \(\text{recency}(e)=\frac{1}{1+0.05\cdot \text{age}(e)}\), \(s(e)\) = payload KB.  
Time complexity: \(O(N \log N)\) sorting + \(O(N)\) greedy packing.

### 4.2 Candidate TAP-DTN v2 Multi-Criteria Score (Phase 2 to tune)
\[
\text{Score}_i = w_p P_i + w_a A_i + w_d D_i + w_l L_i + w_f F_i - w_s S_i
\]
- \(P_i\): threat priority, \(A_i\): age/recency, \(S_i\): payload size
- \(D_i\): deadline urgency, \(L_i\): estimated link availability, \(F_i\): fairness/starvation bonus
- **Constraint:** \(\sum_{e \in D} \text{cost}_{bw}(e) \le B_{max}\), \(\sum_{e \in D} \text{cost}_{t}(e) \le T_{max}\)
- **Validation Rule:** Weights must be tuned on separate validation seeds and frozen before test evaluation.

---

## 5. Benchmark Baselines

### Scheduling Baselines (Same event stream, same 20s/300KB budget)
- FIFO Baseline
- Strict Priority
- Earliest Deadline First (EDF)
- Weighted Fair Queueing (WFQ) / Deficit Round Robin (DRR) (fairness baselines)
- Current TAP-DTN v1.4.1 (frozen)
- Candidate TAP-DTN v2

### Routing / Link Baselines (Separate controlled study)
- Direct single-path / Failover Manager
- PRoPHET, Spray-and-Wait, Epidemic (via The ONE simulator / ns-3)

---

## 6. Experimental Design (E1–E10)

| ID | Experiment | Conditions | Primary Metrics |
| :--- | :--- | :--- | :--- |
| E1 | Baseline Connectivity | No jamming | Delivery ratio, latency |
| E2 | Intermittent Link | Multiple loss windows | Delivery, recovery time |
| E3 | Bandwidth Constraint | 100 / 200 / 300 KB | Bandwidth efficiency (KB/delivered event) |
| E4 | Congestion | High traffic queue | Queue wait, deferred/dropped |
| E5 | Event Urgency | Threat-heavy / balanced | Critical-event delivery |
| E6 | Fairness | Continuous high-threat stream | Jain's fairness index, starvation |
| E7 | Reliability | Lost ACK, crash, duplicates | Recovery rate, duplicate rate |
| E8 | Scalability | 200 / 1,000 events | Runtime, memory, throughput |
| E9 | Ablation | Remove TPS / noise drop / 0.65× factor | Component contribution |
| E10 | Robustness | Multi-seed (30–50 seeds) | 95% CI, paired t-test, Wilcoxon, \(d_z\) |

---

## 7. Metrics & Statistical Methodology

- Delivery ratio (overall & eligible), Critical-event delivery ratio, High-threat loss %
- Average, Median, P95 end-to-end latency (`numpy.percentile(..., method="linear")`)
- Bandwidth efficiency: KB per delivered event (`bandwidth_used_kb / delivered`)
- Duplicate delivery %, Integrity rejection %, Crash/ACK recovery %
- Jain's Fairness Index: \(J = \frac{(\sum x_i)^2}{n \sum x_i^2}\)
- Paired tests on identical seeds: paired t-test, Wilcoxon signed-rank, 95% CI, Cohen's \(d_z\)
- Separate tuning seeds vs final test seeds.

---

## 8. Simulation Tools & Reproducibility Artefacts

1. **Python Simulator (Primary):** Fast algorithm-level & reliability testing (FastAPI + SQLite + TAP-DTN).
2. **The ONE Simulator:** DTN mobility/routing benchmark (Phase 4).
3. **ns-3:** Packet-level link failure/loss validation (Phase 4).
4. **Reproducibility Rules:**
   - Freeze v1.4.1 JSON (`experiments/results/research_validation_v141.json`).
   - Record Git commit hash in every JSON.
   - Keep raw JSON/CSV, seeds, statistical scripts, and model assumptions public in repo.
   - Label `0.65×` transmission factor and `320 ms` failover explicitly as **modelled simulation assumptions**, not physical radio/chunk-resume hardware measurements.

---

## 9. Roadmap & Publication Strategy

- **Phase 1 (Current):** Literature & Benchmarking Blueprint v1.0.
- **Phase 2:** TAP-DTN v2 formal design + EDF/WFQ/DRR baseline specs.
- **Phase 3:** Implement v2 in separate branch; preserve v1.4.1 baseline.
- **Phase 4:** The ONE / ns-3 + Python benchmark suite (E1–E10).
- **Phase 5:** IEEE conference manuscript → extended journal (IEEE Access / OJVT).

**Limitations:** No physical SDR/LoRa hardware validation yet; BPv7 not implemented yet; simulation parameters must not be presented as measured field performance.