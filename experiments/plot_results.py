import json
from pathlib import Path
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from src.deadzone.research.evaluation import build_test_scenario
from src.deadzone.research.baseline_scheduler import FIFOBaseline
from src.deadzone.research.proposed_algorithm import TAPDTNScheduler

def run_and_plot():
    events = build_test_scenario(40)
    fifo = FIFOBaseline().run_under_jamming(events, jamming_cycles=4)
    tap  = TAPDTNScheduler().run_under_jamming(events, jamming_cycles=4)

    metrics = ["High-Threat Loss (%)", "Avg Recovery Time (ms)", "Bandwidth Used (KB)", "Duplicate Blocked"]
    fifo_vals = [
        fifo["high_threat_loss_rate"],
        fifo["avg_recovery_time_ms"],
        fifo["bandwidth_used_kb"],
        0
    ]
    tap_vals = [
        tap["high_threat_loss_rate"],
        tap["avg_recovery_time_ms"],
        tap["bandwidth_used_kb"],
        tap["duplicate_blocked"]
    ]

    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=metrics
    )
    coords = [(1,1), (1,2), (2,1), (2,2)]

    for idx, (r, c) in enumerate(coords):
        fig.add_trace(
            go.Bar(name="FIFO Baseline", x=["FIFO"], y=[fifo_vals[idx]], marker_color="#ff5555", showlegend=(idx == 0)),
            row=r, col=c
        )
        fig.add_trace(
            go.Bar(name="TAP-DTN (Proposed)", x=["TAP-DTN"], y=[tap_vals[idx]], marker_color="#00d4ff", showlegend=(idx == 0)),
            row=r, col=c
        )

    fig.update_layout(
        title_text="DEADZONE-X Ω: FIFO Baseline vs TAP-DTN Proposed (EW Jamming Scenario)",
        template="plotly_dark",
        height=700
    )

    out_dir = Path(__file__).resolve().parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "benchmark_comparison.html"
    json_path = out_dir / "benchmark_metrics.json"

    fig.write_html(str(html_path))
    json_path.write_text(json.dumps({"fifo": fifo, "tap_dtn": tap}, indent=4))

    print(f"Chart saved: {html_path}")
    print(f"Metrics saved: {json_path}")

if __name__ == "__main__":
    run_and_plot()