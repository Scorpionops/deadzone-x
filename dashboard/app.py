import sys
from pathlib import Path
import streamlit as st
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from src.deadzone.storage.database import init_db, get_all_events, get_pending_events
from simulator.event_generator import generate_batch
from src.deadzone.communication.link_simulator import LinkSimulator
from src.deadzone.communication.failover_manager import FailoverManager
from src.deadzone.communication.delivery_engine import DeliveryEngine
from config.settings import PRIMARY_LINK, SECONDARY_LINK

st.set_page_config(page_title="DEADZONE-X Ω HUD", layout="wide")
init_db()

if "sim" not in st.session_state:
    st.session_state.sim = LinkSimulator(primary_up=True, secondary_up=True)

sim = st.session_state.sim
fm = FailoverManager(sim)
engine = DeliveryEngine(fm)

st.title("⚡ DEADZONE-X Ω — Offline Edge Surveillance & Auto-Failover Mesh")
st.caption("ADB PS-59 + PS-111 Integrated Prototype | ARIX GROUPS")

# Sidebar: Link Controls
with st.sidebar:
    st.header("📡 Tactical Link Control")
    p_up = st.checkbox("Primary VHF Link UP", value=sim.is_up(PRIMARY_LINK))
    s_up = st.checkbox("Secondary LoRa Link UP", value=sim.is_up(SECONDARY_LINK))
    sim.set_link(PRIMARY_LINK, p_up)
    sim.set_link(SECONDARY_LINK, s_up)

    active = fm.get_active_link() or "JAMMED / DOWN"
    st.success(f"Active Route: **{active}**")

    st.divider()
    if st.button("🚨 Simulate 5 Threat Events", use_container_width=True):
        generate_batch(5)
        st.rerun()

    if st.button("📤 Run Auto-Failover Delivery", use_container_width=True):
        rep = engine.deliver_pending()
        st.session_state["last_report"] = rep
        st.rerun()

events = get_all_events()
pending = get_pending_events()

c1, c2, c3 = st.columns(3)
c1.metric("Total Events", len(events))
c2.metric("Pending (Offline Queue)", len(pending))
c3.metric("Delivered", len(events) - len(pending))

if "last_report" in st.session_state:
    st.info(f"Last Delivery Report: {st.session_state['last_report']}")

if events:
    df = pd.DataFrame(events)[["event_id", "event_type", "priority", "confidence", "status", "created_at", "delivered_at", "checksum"]]
    st.subheader("📋 Offline Event Queue & Delivery Log")
    st.dataframe(df, use_container_width=True)
else:
    st.warning("No events in DB. Click 'Simulate 5 Threat Events' in sidebar.")