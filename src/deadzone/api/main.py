import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI
from pydantic import BaseModel
from src.deadzone.storage.database import init_db, get_all_events, get_pending_events
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from config.settings import PRIMARY_LINK, SECONDARY_LINK

app = FastAPI(title="DEADZONE-X API", version="0.1.0")
init_db()

# Global simulated link state (Primary UP by default)
sim = LinkSimulator(primary_up=True, secondary_up=True)
fm = FailoverManager(sim)
engine = DeliveryEngine(fm)

class LinkToggle(BaseModel):
    primary_up: bool = True
    secondary_up: bool = True

@app.get("/status")
def status():
    return {
        "primary_link": sim.is_up(PRIMARY_LINK),
        "secondary_link": sim.is_up(SECONDARY_LINK),
        "active_link": fm.get_active_link(),
        "pending_count": len(get_pending_events()),
        "total_count": len(get_all_events()),
    }

@app.post("/links")
def set_links(cfg: LinkToggle):
    sim.set_link(PRIMARY_LINK, cfg.primary_up)
    sim.set_link(SECONDARY_LINK, cfg.secondary_up)
    return status()

@app.get("/events")
def list_events():
    return {"events": get_all_events()}

@app.post("/deliver")
def deliver():
    return engine.deliver_pending()