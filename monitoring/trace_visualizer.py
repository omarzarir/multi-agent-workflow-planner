"""Plotly visualisations built purely from the structured event log (observable steps only)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go

AGENT_ORDER = ["Research Agent", "Funding Advisor", "Pitch Coach", "Quality Review Agent"]
AGENT_COLORS = {"Research Agent": "#2E86AB", "Funding Advisor": "#43AA8B",
                "Pitch Coach": "#F18F01", "Quality Review Agent": "#8E5AA8"}


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def tasks_dataframe(events: List[Dict[str, Any]]) -> pd.DataFrame:
    rows = [e for e in events if e["event_type"] == "task_completed"]
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["agent", "task", "started_at", "ended_at", "duration_s", "status",
                                     "input_summary", "output_summary"])
    return df[["workflow_id", "agent", "task", "started_at", "ended_at", "duration_s", "status",
               "input_summary", "output_summary"]]


def agent_timeline(events: List[Dict[str, Any]]) -> go.Figure:
    df = tasks_dataframe(events)
    fig = go.Figure()
    if df.empty:
        fig.update_layout(title="No task events yet")
        return fig
    t0 = min(_dt(s) for s in df["started_at"])
    for _, r in df.iterrows():
        start = (_dt(r["started_at"]) - t0).total_seconds()
        fig.add_trace(go.Bar(
            y=[r["agent"]], x=[max(r["duration_s"], 0.02)], base=[start], orientation="h",
            marker_color=AGENT_COLORS.get(r["agent"], "#888"), name=r["task"], showlegend=False,
            hovertemplate=(f"<b>{r['agent']}</b><br>Task: {r['task']}<br>Duration: {r['duration_s']}s"
                           f"<br>Status: {r['status']}<br>Output: {r['output_summary'][:140]}<extra></extra>"),
            ))
    fig.update_layout(title="Agent execution timeline (seconds from workflow start)",
                      xaxis_title="seconds", barmode="overlay", height=360,
                      yaxis=dict(categoryorder="array", categoryarray=AGENT_ORDER[::-1]),
                      margin=dict(l=10, r=10, t=50, b=10))
    return fig


def handoff_sankey(events: List[Dict[str, Any]]) -> go.Figure:
    hs = [e for e in events if e["event_type"] == "handoff"]
    nodes = AGENT_ORDER
    idx = {n: i for i, n in enumerate(nodes)}
    counts: Dict[tuple, int] = {}
    for h in hs:
        k = (h["from_agent"], h["to_agent"])
        counts[k] = counts.get(k, 0) + 1
    fig = go.Figure(go.Sankey(
        node=dict(label=nodes, color=[AGENT_COLORS[n] for n in nodes], pad=20, thickness=18),
        link=dict(source=[idx[a] for a, _ in counts], target=[idx[b] for _, b in counts],
                  value=list(counts.values()),
                  label=[f"{a} -> {b}" for a, b in counts])))
    fig.update_layout(title="Agent handoffs (count of artifacts passed)", height=360,
                      margin=dict(l=10, r=10, t=50, b=10))
    return fig


def score_progression(events: List[Dict[str, Any]]) -> go.Figure:
    fb = [e for e in events if e["event_type"] == "feedback"]
    fig = go.Figure()
    if not fb:
        fig.update_layout(title="No review feedback yet")
        return fig
    labels = ["Original draft" if f["attempt"] == 0 else f"Refinement {f['attempt']}" for f in fb]
    fig.add_trace(go.Scatter(x=labels, y=[f["score"] for f in fb], mode="lines+markers+text",
                             text=[f["score"] for f in fb], textposition="top center",
                             line=dict(color="#8E5AA8", width=3), name="Quality score"))
    fig.add_hline(y=fb[0]["threshold"], line_dash="dash", line_color="#C0392B",
                  annotation_text=f"threshold {fb[0]['threshold']}")
    fig.update_layout(title="Quality score across feedback loop", yaxis=dict(range=[0, 105], title="score"),
                      height=340, margin=dict(l=10, r=10, t=50, b=10))
    return fig


def agent_metrics(events: List[Dict[str, Any]]) -> pd.DataFrame:
    rows = []
    done = [e for e in events if e["event_type"] == "task_completed"]
    fail = [e for e in events if e["event_type"] == "task_failed"]
    for a in AGENT_ORDER:
        d = [e for e in done if e["agent"] == a]
        f = [e for e in fail if e["agent"] == a]
        total = len(d) + len(f)
        rows.append({"Agent": a, "Tasks completed": len(d), "Failures": len(f),
                     "Success rate": f"{(len(d) / total * 100):.0f}%" if total else "n/a",
                     "Avg duration (s)": round(sum(e["duration_s"] for e in d) / len(d), 3) if d else 0.0})
    return pd.DataFrame(rows)


def metrics_bar(events: List[Dict[str, Any]]) -> go.Figure:
    m = agent_metrics(events)
    fig = go.Figure(go.Bar(x=m["Agent"], y=m["Avg duration (s)"],
                           marker_color=[AGENT_COLORS[a] for a in m["Agent"]],
                           text=m["Tasks completed"].astype(str) + " tasks", textposition="outside"))
    fig.update_layout(title="Average task duration per agent", yaxis_title="seconds", height=320,
                      margin=dict(l=10, r=10, t=50, b=10))
    return fig


def event_table(events: List[Dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for e in events:
        t = e["event_type"]
        who = e.get("agent") or (f"{e['from_agent']} -> {e['to_agent']}" if t == "handoff" else "")
        detail = (e.get("output_summary") or e.get("payload_summary") or e.get("error") or e.get("decision")
                  or e.get("query") or e.get("doc_type") or e.get("status") or "")
        rows.append({"time": e["timestamp"][11:23], "event": t, "agent / handoff": who,
                     "task": e.get("task", ""), "detail": str(detail)[:160]})
    return pd.DataFrame(rows)


def workflow_diagram_mermaid() -> str:
    return """flowchart TD
    A[Founder input: startup profile] --> B[Research Agent]
    B -->|ResearchReport| C[Funding Advisor]
    C -->|FundingReport| D[Pitch Coach: draft deck]
    D -->|PitchDeck v1| E[Quality Review Agent]
    E -->|score >= threshold| G[Validated final deck]
    E -->|score < threshold and refinements < 2| F[Pitch Coach: refine]
    F -->|PitchDeck v+1| E
    E -->|max refinements reached| G
    B -.store/retrieve.-> M[(ChromaDB memory)]
    C -.store/retrieve.-> M
    D -.store/retrieve.-> M
    G -.store.-> M"""


def workflow_flow_figure(events: List[Dict[str, Any]]) -> go.Figure:
    """Static flow diagram annotated with the actual refinement count of the selected run."""
    refinements = max((e["attempt"] for e in events if e["event_type"] == "feedback"), default=0)
    pos = {"Founder\ninput": (0, 0), "Research\nAgent": (1, 0), "Funding\nAdvisor": (2, 0), "Pitch\nCoach": (3, 0),
           "Quality\nReview": (4, 0), "Final\ndeck": (5, 0), "Refine\n(Pitch Coach)": (3.5, -1.1)}
    fig = go.Figure()
    arrows = [("Founder\ninput", "Research\nAgent"), ("Research\nAgent", "Funding\nAdvisor"),
              ("Funding\nAdvisor", "Pitch\nCoach"), ("Pitch\nCoach", "Quality\nReview"), ("Quality\nReview", "Final\ndeck"),
              ("Quality\nReview", "Refine\n(Pitch Coach)"), ("Refine\n(Pitch Coach)", "Quality\nReview")]
    for a, b in arrows:
        fig.add_annotation(x=pos[b][0], y=pos[b][1], ax=pos[a][0], ay=pos[a][1], xref="x", yref="y", axref="x",
                           ayref="y", showarrow=True, arrowhead=3, arrowwidth=2, arrowcolor="#555", standoff=24, startstandoff=24)
    colors = ["#999", "#2E86AB", "#43AA8B", "#F18F01", "#8E5AA8", "#2D6A4F", "#F18F01"]
    fig.add_trace(go.Scatter(x=[p[0] for p in pos.values()], y=[p[1] for p in pos.values()], mode="markers+text",
                             text=[k.replace("\n", " ") for k in pos.keys()], textposition="bottom center",
                             marker=dict(size=46, color=colors, line=dict(width=2, color="white")),
                             textfont=dict(color="#1B2430", size=12), hoverinfo="text"))
    fig.update_layout(title=f"Workflow flow - this run used {refinements} refinement cycle(s)", showlegend=False,
                      xaxis=dict(visible=False, range=[-0.6, 5.6]), yaxis=dict(visible=False, range=[-1.8, 0.8]),
                      height=380, margin=dict(l=10, r=10, t=50, b=10))
    return fig
