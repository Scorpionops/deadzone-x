import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from config.settings import PRIMARY_LINK, SECONDARY_LINK, DB_PATH
from src.deadzone.storage.database import (
    init_db,
    get_connection,
    get_all_events,
    get_pending_events,
)
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from simulator.event_generator import generate_batch
from src.deadzone.research.evaluation import build_test_scenario
from src.deadzone.research.baseline_scheduler import FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler

app = FastAPI(title="DEADZONE-X Ω Unified HUD", version="1.0.0")
init_db()

# Global mesh state
sim = LinkSimulator(primary_up=True, secondary_up=True)
fm = FailoverManager(sim)
engine = DeliveryEngine(fm)


class LinkToggle(BaseModel):
    primary_up: bool = True
    secondary_up: bool = True


@app.get("/status")
def status():
    events = get_all_events()
    pending = get_pending_events()
    return {
        "primary_link": sim.is_up(PRIMARY_LINK),
        "secondary_link": sim.is_up(SECONDARY_LINK),
        "active_link": fm.get_active_link() or "JAMMED / DOWN",
        "pending_count": len(pending),
        "total_count": len(events),
        "delivered_count": len(events) - len(pending),
    }


@app.post("/links")
def set_links(cfg: LinkToggle):
    sim.set_link(PRIMARY_LINK, cfg.primary_up)
    sim.set_link(SECONDARY_LINK, cfg.secondary_up)
    return status()


@app.get("/events")
def list_events():
    return {"events": get_all_events()}


@app.post("/simulate")
def simulate_events(count: int = 5):
    created = generate_batch(count)
    return {"created": len(created), "status": status()}


@app.post("/deliver")
def deliver():
    rep = engine.deliver_pending()
    rep["status"] = status()
    return rep


@app.post("/reset")
def reset_db():
    with get_connection() as conn:
        conn.execute("DELETE FROM events")
    return {"ok": True, "status": status()}


@app.get("/benchmark")
def run_benchmark():
    events = build_test_scenario(40)
    fifo = FIFOBaseline().run_under_jamming(events, jamming_cycles=4)
    tap = TAPDTNScheduler().run_under_jamming(events, jamming_cycles=4)
    return {"fifo": fifo, "tap_dtn": tap}


HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DEADZONE-X Ω | Tactical Mesh HUD</title>
<style>
  :root {
    --bg: #030910;
    --panel: #071823;
    --border: #0f3b50;
    --cyan: #00d4ff;
    --green: #00ff88;
    --red: #ff4455;
    --amber: #ffb000;
    --text: #d8f4ff;
    --dim: #7fa6b8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: radial-gradient(circle at 50% 20%, #0a2230, #030910 75%);
    color: var(--text);
    font-family: Consolas, "Courier New", monospace;
    min-height: 100vh;
    padding: 20px;
  }
  header {
    border-bottom: 2px solid var(--cyan);
    padding-bottom: 12px;
    margin-bottom: 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
  }
  h1 { color: var(--cyan); font-size: 24px; letter-spacing: 2px; text-shadow: 0 0 10px rgba(0,212,255,0.5); }
  .sub { color: var(--dim); font-size: 12px; margin-top: 4px; }
  .badge { border: 1px solid var(--green); color: var(--green); padding: 4px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: 300px 1fr; gap: 18px; }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    box-shadow: 0 0 18px rgba(0, 212, 255, 0.08);
  }
  .card h2 { color: var(--cyan); font-size: 14px; letter-spacing: 1.5px; margin-bottom: 12px; border-bottom: 1px solid var(--border); padding-bottom: 6px; }
  .row { display: flex; align-items: center; justify-content: space-between; margin: 10px 0; font-size: 13px; }
  button {
    width: 100%;
    padding: 10px;
    margin-top: 8px;
    background: #082433;
    color: var(--cyan);
    border: 1px solid var(--cyan);
    border-radius: 4px;
    font-family: inherit;
    font-size: 13px;
    font-weight: bold;
    cursor: pointer;
    transition: 0.15s;
  }
  button:hover { background: var(--cyan); color: #021018; box-shadow: 0 0 12px var(--cyan); }
  button.danger { border-color: var(--red); color: var(--red); }
  button.danger:hover { background: var(--red); color: #fff; box-shadow: 0 0 12px var(--red); }
  button.green { border-color: var(--green); color: var(--green); }
  button.green:hover { background: var(--green); color: #021018; }
  .active-route {
    background: rgba(0, 255, 136, 0.1);
    border: 1px solid var(--green);
    color: var(--green);
    text-align: center;
    padding: 10px;
    border-radius: 6px;
    font-weight: bold;
    margin: 12px 0;
  }
  .active-route.jammed { border-color: var(--amber); color: var(--amber); background: rgba(255,176,0,0.1); }
  .metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 16px; }
  .metric-box { background: #05131c; border: 1px solid var(--border); padding: 12px; border-radius: 6px; text-align: center; }
  .metric-val { font-size: 26px; font-weight: bold; color: var(--cyan); }
  .metric-lbl { font-size: 11px; color: var(--dim); margin-top: 4px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }
  th, td { padding: 7px 8px; border-bottom: 1px solid #0c2a38; text-align: left; }
  th { color: var(--cyan); background: #051520; }
  .tag { padding: 2px 6px; border-radius: 3px; font-size: 11px; }
  .tag.high { background: rgba(255,68,85,0.2); color: var(--red); }
  .tag.mid { background: rgba(255,176,0,0.2); color: var(--amber); }
  .tag.low { background: rgba(0,212,255,0.15); color: var(--cyan); }
  .tag.delivered { background: rgba(0,255,136,0.18); color: var(--green); }
  .tag.pending { background: rgba(255,176,0,0.2); color: var(--amber); }
  .charts { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-top: 12px; }
  .chart-box { background: #041018; border: 1px solid var(--border); padding: 10px; border-radius: 6px; }
  .chart-title { font-size: 12px; color: var(--dim); margin-bottom: 8px; }
  .bar-group { margin-bottom: 8px; }
  .bar-label { font-size: 11px; display: flex; justify-content: space-between; margin-bottom: 3px; }
  .bar-track { height: 10px; background: #081f2c; border-radius: 4px; overflow: hidden; }
  .bar-fill { height: 100%; transition: width 0.4s; }
  .bar-fifo { background: var(--red); }
  .bar-tap { background: var(--cyan); }
  .log-box { max-height: 120px; overflow-y: auto; font-size: 12px; color: var(--green); background: #030c12; padding: 8px; border-radius: 4px; margin-top: 10px; border: 1px solid var(--border); }
</style>
</head>
<body>
<header>
  <div>
    <h1>⚡ DEADZONE-X Ω</h1>
    <div class="sub">ADB PS-59 + PS-111 | Offline Edge Surveillance & Auto-Failover Mesh | ARIX GROUPS</div>
  </div>
  <div class="badge" id="sysBadge">● OFFLINE MESH ACTIVE</div>
</header>

<div class="grid">
  <!-- LEFT CONTROL PANEL -->
  <div class="card">
    <h2>📡 TACTICAL LINK CONTROL</h2>
    <div class="row">
      <span>Primary VHF Link</span>
      <input type="checkbox" id="chkPrimary" checked onchange="toggleLinks()">
    </div>
    <div class="row">
      <span>Secondary LoRa Link</span>
      <input type="checkbox" id="chkSecondary" checked onchange="toggleLinks()">
    </div>
    <div class="active-route" id="routeBox">Active Route: PRIMARY_VHF</div>

    <button class="green" onclick="simulateEvents()">🚨 Simulate 5 Threat Events</button>
    <button onclick="deliverEvents()">📤 Run Auto-Failover Delivery</button>
    <button onclick="loadBenchmark()">📊 Run FIFO vs TAP-DTN Benchmark</button>
    <button class="danger" onclick="resetDB()">🗑 Reset Offline Queue</button>

    <div class="log-box" id="logBox">[SYS] DEADZONE-X HUD initialized...</div>
  </div>

  <!-- RIGHT MAIN DASHBOARD -->
  <div>
    <div class="metrics">
      <div class="metric-box">
        <div class="metric-val" id="mTotal">0</div>
        <div class="metric-lbl">TOTAL EVENTS</div>
      </div>
      <div class="metric-box">
        <div class="metric-val" id="mPending" style="color:var(--amber)">0</div>
        <div class="metric-lbl">PENDING OFFLINE QUEUE</div>
      </div>
      <div class="metric-box">
        <div class="metric-val" id="mDelivered" style="color:var(--green)">0</div>
        <div class="metric-lbl">DELIVERED</div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px;">
      <h2>📋 OFFLINE EVENT QUEUE & DELIVERY LOG</h2>
      <table>
        <thead>
          <tr>
            <th>Event ID</th>
            <th>Type</th>
            <th>Priority</th>
            <th>Conf</th>
            <th>Status</th>
            <th>Checksum</th>
          </tr>
        </thead>
        <tbody id="eventTable"></tbody>
      </table>
    </div>

    <div class="card">
      <h2>📊 RESEARCH BENCHMARK: FIFO BASELINE (RED) vs TAP-DTN PROPOSED (CYAN)</h2>
      <div class="charts" id="chartsContainer">
        <div class="chart-box" id="ch0"></div>
        <div class="chart-box" id="ch1"></div>
        <div class="chart-box" id="ch2"></div>
        <div class="chart-box" id="ch3"></div>
      </div>
    </div>
  </div>
</div>

<script>
function log(msg) {
  const box = document.getElementById("logBox");
  box.innerText += "\\n" + msg;
  box.scrollTop = box.scrollHeight;
}

async function refreshStatus() {
  const r = await fetch("/status");
  const d = await r.json();
  document.getElementById("mTotal").innerText = d.total_count;
  document.getElementById("mPending").innerText = d.pending_count;
  document.getElementById("mDelivered").innerText = d.delivered_count;
  document.getElementById("chkPrimary").checked = d.primary_link;
  document.getElementById("chkSecondary").checked = d.secondary_link;

  const box = document.getElementById("routeBox");
  if (d.active_link === "JAMMED / DOWN") {
    box.innerText = "Active Route: JAMMED / DOWN";
    box.classList.add("jammed");
  } else {
    box.innerText = "Active Route: " + d.active_link;
    box.classList.remove("jammed");
  }
}

async function refreshEvents() {
  const r = await fetch("/events");
  const d = await r.json();
  const tbody = document.getElementById("eventTable");
  tbody.innerHTML = "";
  d.events.forEach(ev => {
    let pcls = ev.priority >= 7 ? "high" : (ev.priority >= 4 ? "mid" : "low");
    let scls = ev.status === "DELIVERED" ? "delivered" : "pending";
    tbody.innerHTML += `<tr>
      <td>${ev.event_id}</td>
      <td>${ev.event_type}</td>
      <td><span class="tag ${pcls}">${ev.priority}</span></td>
      <td>${ev.confidence}%</td>
      <td><span class="tag ${scls}">${ev.status}</span></td>
      <td>${ev.checksum}</td>
    </tr>`;
  });
}

async function toggleLinks() {
  const p = document.getElementById("chkPrimary").checked;
  const s = document.getElementById("chkSecondary").checked;
  await fetch("/links", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({primary_up: p, secondary_up: s})
  });
  await refreshStatus();
  log(`[LINK] Primary=${p ? "UP" : "JAMMED"}, Secondary=${s ? "UP" : "DOWN"}`);
}

async function simulateEvents() {
  const r = await fetch("/simulate?count=5", {method: "POST"});
  const d = await r.json();
  log(`[SIM] Created ${d.created} threat events in SQLite queue.`);
  await refreshStatus();
  await refreshEvents();
}

async function deliverEvents() {
  const r = await fetch("/deliver", {method: "POST"});
  const d = await r.json();
  log(`[DELIVER] Attempted=${d.attempted}, Delivered=${d.delivered}, Failed=${d.failed}`);
  await refreshStatus();
  await refreshEvents();
}

async function resetDB() {
  await fetch("/reset", {method: "POST"});
  log("[RESET] Offline queue cleared.");
  await refreshStatus();
  await refreshEvents();
}

function renderBarChart(elId, title, fifoVal, tapVal, maxVal, unit) {
  const fPct = Math.min(100, (fifoVal / maxVal) * 100);
  const tPct = Math.min(100, (tapVal / maxVal) * 100);
  document.getElementById(elId).innerHTML = `
    <div class="chart-title">${title}</div>
    <div class="bar-group">
      <div class="bar-label"><span>FIFO Baseline</span><span>${fifoVal}${unit}</span></div>
      <div class="bar-track"><div class="bar-fill bar-fifo" style="width:${fPct}%"></div></div>
    </div>
    <div class="bar-group">
      <div class="bar-label"><span>TAP-DTN Proposed</span><span>${tapVal}${unit}</span></div>
      <div class="bar-track"><div class="bar-fill bar-tap" style="width:${tPct}%"></div></div>
    </div>
  `;
}

async function loadBenchmark() {
  const r = await fetch("/benchmark");
  const d = await r.json();
  const f = d.fifo, t = d.tap_dtn;
  renderBarChart("ch0", "High-Threat Loss (%)", f.high_threat_loss_rate, t.high_threat_loss_rate, 100, "%");
  renderBarChart("ch1", "Avg Recovery Time (ms)", f.avg_recovery_time_ms, t.avg_recovery_time_ms, 1200, "ms");
  renderBarChart("ch2", "Bandwidth Used (KB)", f.bandwidth_used_kb, t.bandwidth_used_kb, 320, "KB");
  renderBarChart("ch3", "Duplicate Events Blocked", f.duplicate_blocked, t.duplicate_blocked, 4, "");
  log("[BENCHMARK] FIFO vs TAP-DTN metrics loaded.");
}

refreshStatus();
refreshEvents();
loadBenchmark();
</script>
</body>
</html>
"""
@app.get("/deployment", response_class=HTMLResponse)
def deployment_visual():
    p = ROOT / "docs" / "deployment_visual.html"
    if not p.exists():
        return HTMLResponse("<h1>docs/deployment_visual.html not found</h1>", status_code=404)
    return HTMLResponse(p.read_text(encoding="utf-8"))

@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE