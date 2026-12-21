\# ⚡ DEADZONE-X Ω



\*\*Threat-Aware Prioritized Delay-Tolerant Mesh for GPS/Comms-Denied Tactical Surveillance\*\*



Mapped to Indian Army ADB Problem Statements:

\- \*\*PS-59:\*\* Dead Zone Surveillance System (No viable software solutions received)

\- \*\*PS-111:\*\* Automatic Changeover from Primary Mode of Communication Media to Secondary Media on Failure



\## Features

\- \*\*Offline Edge Surveillance Event Queue:\*\* SQLite-backed persistent storage (`PENDING` → `DELIVERED`).

\- \*\*Auto-Failover Mesh (PS-111):\*\* Automatic switch from Primary VHF link to Secondary LoRa link during EW jamming.

\- \*\*TAP-DTN Research Algorithm:\*\*

&#x20; - Dynamic Threat Priority Score (TPS)

&#x20; - Adaptive low-priority noise suppression under jamming

&#x20; - Chunk-resume failover transfer

&#x20; - SHA-256 event hash deduplication

\- \*\*Live Monitoring Dashboard:\*\* Streamlit HUD + FastAPI Swagger backend.

\- \*\*Benchmark Evaluation:\*\* FIFO Baseline vs TAP-DTN Proposed with Plotly comparison graphs.



\## Quick Start (Windows / Python 3.11)

```powershell

py -3.11 -m venv .venv

.\\.venv\\Scripts\\Activate.ps1

pip install -r requirements.txt



\# Run FastAPI Backend

$env:PYTHONPATH="D:\\ARIX-GROUPS\\DEADZONE-X;D:\\ARIX-GROUPS\\DEADZONE-X\\src"

uvicorn src.deadzone.api.main:app --reload --port 8000



\# Run Streamlit HUD Dashboard

$env:PYTHONPATH="D:\\ARIX-GROUPS\\DEADZONE-X;D:\\ARIX-GROUPS\\DEADZONE-X\\src"

streamlit run dashboard/app.py



\# Run Research Benchmark + Graph

python src\\deadzone\\research\\evaluation.py

python experiments\\plot\_results.py

