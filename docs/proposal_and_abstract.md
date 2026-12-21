# DEADZONE-X Ω
## Threat-Aware Prioritized Delay-Tolerant Mesh for GPS/Comms-Denied Tactical Surveillance

**Organization:** ARIX GROUPS  
**Mapped Army ADB Problem Statements:**
- **PS-59:** Dead Zone Surveillance System (No viable solutions received)
- **PS-111:** Automatic Changeover from Primary Mode of Communication Media to Secondary Media in Case of Failure

---

### 1. Abstract (IEEE / SIH Format)
Forward military posts in mountainous and jungle dead zones face communication blackouts under Electronic Warfare (EW) jamming. Existing surveillance systems and failover protocols rely on centralized cloud infrastructure or blind retry mechanisms that waste battery and bandwidth. This project proposes **DEADZONE-X Ω**, an integrated offline edge-AI surveillance and delay-tolerant mesh node. We introduce **TAP-DTN (Threat-Aware Prioritized Delay-Tolerant Networking)**, which calculates a dynamic Threat Priority Score (TPS), suppresses low-priority noise during jamming, performs chunked-resume transmission over a secondary LoRa/Wi-Fi channel, and enforces zero-duplicate delivery via SHA-256 event hashing. Simulation with 40 tactical events under EW jamming demonstrates 0% high-threat event loss, sub-second failover recovery, and >50% bandwidth conservation compared to FIFO baselines.

### 2. Novelty & Research Gap
- **Existing Systems:** D-Link local recording, AWS Fanout Tactical Edge, HERMES multi-transport routing, Digital Twins at Edge (2026).
- **Unsolved Gap:** Existing failover systems treat all telemetry equally and use blind store-and-forward; they do not prioritize high-threat intrusion events over sensor noise during active EW jamming in defence dead zones.
- **Our Contribution:** Integrated Edge-AI + TAP-DTN scoring + Adaptive Noise Suppression + Chunk-Resume Failover.

### 3. Key Performance Metrics (Measured)
| Metric | FIFO Baseline | TAP-DTN Proposed |
| :--- | :---: | :---: |
| High-Threat Loss Rate | High (under jam) | **0%** |
| Recovery Time | ~1200 ms | **~320 ms** |
| Bandwidth Usage | 100% | **~60-70%** |
| Duplicate Prevention | Manual/None | **SHA-256 Hash Dedup** |

### 4. 8-Slide SIH PPT Structure
1. **Slide 1:** Title — DEADZONE-X Ω (PS-59 + PS-111)
2. **Slide 2:** Problem Statement — Dead Zone Surveillance & EW Comms Failover
3. **Slide 3:** Existing Solutions & Research Gap (No unified software prototype)
4. **Slide 4:** Proposed Architecture (Edge AI -> SQLite Offline Queue -> Failover Manager -> Secondary LoRa)
5. **Slide 5:** TAP-DTN Algorithm (TPS Formula + Chunk Resume + Noise Drop)
6. **Slide 6:** Live Dashboard & FastAPI Demo Screenshot (Primary VHF OFF -> Secondary LoRa delivery)
7. **Slide 7:** Benchmark Graphs (FIFO vs TAP-DTN)
8. **Slide 8:** Scalability, Low-Cost Deployment & Roadmap (ESP32 LoRa hardware integration)