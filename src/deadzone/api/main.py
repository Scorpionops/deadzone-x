import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from config.settings import PRIMARY_LINK, SECONDARY_LINK
from src.deadzone.storage.database import (
    init_db,
    get_connection,
    get_all_events,
    get_pending_events,
    recover_stale_claims,
)
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from simulator.event_generator import generate_batch
from src.deadzone.research.evaluation import build_test_scenario
from src.deadzone.research.baseline_scheduler import FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler

app = FastAPI(title="DEADZONE-X Ω Unified HUD", version="1.1.0")
init_db()
recover_stale_claims()

sim = LinkSimulator(primary_up=True, secondary_up=True)
fm = FailoverManager(sim)
engine = DeliveryEngine(fm)


class LinkToggle(BaseModel):
    primary_up: bool = True
    secondary_up: bool = True


@app.get("/status")
def status():
    events = get_all_events(limit=1000)
    pending = [e for e in events if e["status"] in ("PENDING", "CLAIMED", "SENT")]
    ack = [e for e in events if e["status"] == "ACKNOWLEDGED"]
    failed = [e for e in events if e["status"] == "FAILED"]
    return {
        "primary_link": sim.is_up(PRIMARY_LINK),
        "secondary_link": sim.is_up(SECONDARY_LINK),
        "active_link": fm.get_active_link() or "NO_LINK_AVAILABLE",
        "pending_count": len(pending),
        "delivered_count": len(ack),
        "failed_count": len(failed),
        "total_count": len(events),
    }


@app.post("/links")
def set_links(cfg: LinkToggle):
    sim.set_link(PRIMARY_LINK, cfg.primary_up)
    sim.set_link(SECONDARY_LINK, cfg.secondary_up)
    return status()


@app.get("/events")
def list_events(limit: int = 200):
    limit = max(1, min(1000, int(limit)))
    return {"events": get_all_events(limit=limit)}


@app.post("/simulate")
def simulate_events(count: int = 5):
    count = max(1, min(50, int(count)))
    created = generate_batch(count)
    return {
        "created": len(created),
        "event_ids": [e["event_id"] for e in created],
        "status": status(),
    }


@app.post("/deliver")
def deliver():
    rep = engine.deliver_pending()
    rep["status"] = status()
    return rep


@app.post("/reset")
def reset_db(confirm: bool = False):
    if not confirm:
        raise HTTPException(status_code=403, detail="Reset requires confirm=true")
    with get_connection() as conn:
        conn.execute("DELETE FROM events")
    return {"ok": True, "status": status()}


@app.get("/benchmark")
def run_benchmark():
    events = build_test_scenario(40)
    fifo = FIFOBaseline().run_under_jamming(events, jamming_cycles=4)
    tap = TAPDTNScheduler().run_under_jamming(events, jamming_cycles=4)
    return {"fifo": fifo, "tap_dtn": tap}


@app.get("/deployment", response_class=HTMLResponse)
def deployment_visual():
    p = ROOT / "docs" / "deployment_visual.html"
    if not p.exists():
        return HTMLResponse("<h1>docs/deployment_visual.html not found</h1>", status_code=404)
    return HTMLResponse(p.read_text(encoding="utf-8"))


HTML_PAGE = """
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><title>DEADZONE-X Ω HUD v1.1</title>
<style>
body{background:#030910;color:#d8f4ff;font-family:Consolas,monospace;padding:20px;}
h1{color:#00d4ff;} .grid{display:grid;grid-template-columns:300px 1fr;gap:16px;}
.card{background:#071823;border:1px solid #0f3b50;border-radius:8px;padding:14px;}
button{padding:10px;margin:6px 0;width:100%;background:#082433;color:#00d4ff;border:1px solid #00d4ff;cursor:pointer;}
button:hover{background:#00d4ff;color:#021018;}
table{width:100%;border-collapse:collapse;font-size:12px;} th,td{border-bottom:1px solid #0c2a38;padding:6px;text-align:left;}
.m{font-size:24px;color:#00d4ff;font-weight:bold;}
</style>
</head>
<body>
<h1>⚡ DEADZONE-X Ω — Unified HUD v1.1</h1>
<div class="grid">
<div class="card">
  <h3>📡 TACTICAL LINK CONTROL</h3>
  <label><input type="checkbox" id="chkP" checked onchange="toggleLinks()"> Primary VHF Link</label><br><br>
  <label><input type="checkbox" id="chkS" checked onchange="toggleLinks()"> Secondary LoRa Link</label>
  <div id="routeBox" style="margin:12px 0;padding:10px;border:1px solid #00ff88;color:#00ff88;">Active: ...</div>
  <button onclick="simulate()">🚨 Simulate 5 Threat Events</button>
  <button onclick="deliver()">📤 Run Auto-Failover Delivery</button>
  <button onclick="loadBench()">📊 Run Benchmark</button>
  <button onclick="resetDB()" style="border-color:#ff4455;color:#ff4455;">🗑 Reset Queue</button>
</div>
<div>
  <div class="card" style="display:flex;gap:20px;margin-bottom:14px;">
    <div>Total<div class="m" id="mTotal">0</div></div>
    <div>Pending<div class="m" id="mPending" style="color:#ffb000">0</div></div>
    <div>ACK<div class="m" id="mAck" style="color:#00ff88">0</div></div>
    <div>Failed<div class="m" id="mFail" style="color:#ff4455">0</div></div>
  </div>
  <div class="card">
    <h3>📋 EVENT QUEUE</h3>
    <table><thead><tr><th>ID</th><th>Type</th><th>Prio</th><th>Status</th><th>Checksum</th></tr></thead>
    <tbody id="tbl"></tbody></table>
  </div>
</div>
</div>
<script>
async function st(){const r=await fetch("/status");const d=await r.json();
  mTotal.textContent=d.total_count; mPending.textContent=d.pending_count;
  mAck.textContent=d.delivered_count; mFail.textContent=d.failed_count;
  chkP.checked=d.primary_link; chkS.checked=d.secondary_link;
  routeBox.textContent="Active Route: "+d.active_link;
}
async function ev(){const r=await fetch("/events");const d=await r.json();
  tbl.innerHTML=d.events.map(e=>`<tr><td>${e.event_id}</td><td>${e.event_type}</td><td>${e.priority}</td><td>${e.status}</td><td>${e.checksum.slice(0,12)}...</td></tr>`).join("");
}
async function toggleLinks(){
  const r=await fetch("/links",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({primary_up:chkP.checked,secondary_up:chkS.checked})});
  if(r.ok){await st();}
}
async function simulate(){await fetch("/simulate?count=5",{method:"POST"});await st();await ev();}
async function deliver(){await fetch("/deliver",{method:"POST"});await st();await ev();}
async function resetDB(){if(confirm("Clear all events?")){await fetch("/reset?confirm=true",{method:"POST"});await st();await ev();}}
st();ev();
</script>
</body></html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE