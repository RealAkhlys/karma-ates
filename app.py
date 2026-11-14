"""Flame in Freefall: fire-safety decision dashboard for NASA PSI microgravity combustion data.

Run:  streamlit run app.py
"""
from __future__ import annotations

import html
import io
import json
import textwrap
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from flame_core import (
    ARTEMIS_ATMOSPHERE, CONCURRENT, EXTINGUISHED, ISS_ATMOSPHERE, OPPOSED, QUIESCENT,
    SUSTAINED, UNKNOWN, VISIBLE_FLAME_K, cool_flame_mask, harmonize_frame, is_cool_flame,
    sample_dataset,
)
from si_insights import InsightsEngine

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = "master_combustion_dataset.csv"
SIM_FILE = BASE_DIR / "iss_3d_sim.html"
GLB_FILE = BASE_DIR / "static" / "ISS_Internal.glb"

# Palette. Blue is reserved for the hidden cool-flame hazard everywhere in the UI.
NIGHT, PANEL, HAIRLINE = "#0B1020", "#121A2B", "#24304A"
TEXT, MUTED = "#E8ECF4", "#94A0B8"
EMBER, COOL, SAFE, SIGNAL = "#FF6B3D", "#4CC9F0", "#3DBE8B", "#FFD166"
OUTCOME_COLORS = {SUSTAINED: EMBER, EXTINGUISHED: SAFE, UNKNOWN: MUTED}
FLOW_SYMBOLS = {CONCURRENT: "circle", OPPOSED: "square", QUIESCENT: "triangle-up", UNKNOWN: "x"}

st.set_page_config(page_title="Flame in Freefall", page_icon="🔥", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@500;600;700&display=swap');
h1, h2, h3, .ff-display {{ font-family: 'Barlow Semi Condensed', 'Source Sans', sans-serif; letter-spacing: 0.005em; }}
.ff-hero {{ display:grid; grid-template-columns: 1fr minmax(230px, 30%); gap: 28px; padding: 22px 26px;
  background:{PANEL}; border:1px solid {HAIRLINE}; border-left:6px solid var(--tone); border-radius:6px;
  margin: 4px 0 18px; }}
.ff-hero.ember {{ --tone:{EMBER}; }} .ff-hero.safe {{ --tone:{SAFE}; }} .ff-hero.neutral {{ --tone:{MUTED}; }}
.ff-context {{ color:{MUTED}; font-size:0.95rem; margin-bottom:2px; }}
.ff-verdict {{ font-family:'Barlow Semi Condensed',sans-serif; font-weight:600; font-size:2.1rem; line-height:1.15; margin-bottom:14px; }}
.ff-bar {{ position:relative; height:10px; background:{HAIRLINE}; border-radius:5px; margin:6px 0 8px; }}
.ff-bar > span {{ position:absolute; inset:0 auto 0 0; background:var(--tone); border-radius:5px; }}
.ff-bar > i {{ position:absolute; left:50%; top:-5px; bottom:-5px; width:2px; background:{TEXT}; opacity:.7; }}
.ff-scale {{ display:flex; justify-content:space-between; color:{MUTED}; font-size:0.8rem; }}
.ff-trust {{ border-left:1px solid {HAIRLINE}; padding-left:24px; color:{MUTED}; font-size:0.93rem; }}
.ff-trust b {{ color:{TEXT}; }}
.ff-strip {{ display:grid; grid-template-columns: repeat(3, 1fr); margin-bottom: 10px; }}
.ff-strip > div {{ padding: 2px 22px; border-left:1px solid {HAIRLINE}; }}
.ff-strip > div:first-child {{ border-left:none; padding-left:0; }}
.ff-label {{ color:{MUTED}; font-size:0.88rem; }}
.ff-figure {{ font-family:'Barlow Semi Condensed',sans-serif; font-size:1.55rem; font-weight:600; line-height:1.2; }}
.ff-figure.cool {{ color:{COOL}; }}
.ff-note {{ border-left:3px solid var(--tone); background:{PANEL}; padding:10px 14px; border-radius:4px; margin:8px 0; }}
.ff-note.cool {{ --tone:{COOL}; }} .ff-note.ember {{ --tone:{EMBER}; }} .ff-note.safe {{ --tone:{SAFE}; }}
@media (max-width: 900px) {{ .ff-hero, .ff-strip {{ grid-template-columns: 1fr; }}
  .ff-trust {{ border-left:none; padding-left:0; }} .ff-strip > div {{ border-left:none; padding:8px 0; }} }}
</style>
""", unsafe_allow_html=True)


def md(markup: str):
    st.markdown(textwrap.dedent(markup).strip(), unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
@st.cache_data(show_spinner=False)
def load_base_dataset(path: str | None, mtime: float):
    if path:
        df, _ = harmonize_frame(pd.read_csv(path), source=Path(path).name)
        return df
    return sample_dataset()


@st.cache_data(show_spinner=False)
def harmonize_upload(name: str, content: bytes):
    return harmonize_frame(pd.read_csv(io.BytesIO(content)), source=name)


@st.cache_resource(show_spinner=False)
def _engine_cache():
    return {}


def get_engine(df: pd.DataFrame) -> InsightsEngine:
    """Train once per distinct dataset instead of on every slider move."""
    key = pd.util.hash_pandas_object(df.astype(str), index=True).sum()
    cache = _engine_cache()
    if key not in cache:
        cache.clear()
        cache[key] = InsightsEngine(df)
    return cache[key]


def find_master_file():
    for candidate in (BASE_DIR / DATA_FILE, Path.cwd() / DATA_FILE):
        if candidate.exists():
            return candidate
    return None


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
CABIN_DEFAULTS = {"sim_o2": 21.0, "sim_press": 101.3, "sim_flow": 6.0, "sim_thick": 2.0, "sim_conc": True}
for _k, _v in CABIN_DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def apply_preset(atmosphere: dict):
    st.session_state.sim_o2 = atmosphere["o2"]
    st.session_state.sim_press = atmosphere["pressure"]


sb = st.sidebar
sb.markdown("## Flame in Freefall")
sb.caption("Fire-safety insights from NASA microgravity combustion data")

master = find_master_file()
df = load_base_dataset(str(master) if master else None, master.stat().st_mtime if master else 0.0)

with sb.expander("Data source", expanded=False):
    st.caption(f"Base data: {master.name if master else 'built-in illustrative sample'}")
    uploaded = st.file_uploader("Add a PSI-style CSV", type=["csv"])
    merge_mode = st.radio("When a file is added", ["Add to base data", "Show uploaded file only"])
    if uploaded is not None:
        try:
            new_df, report = harmonize_upload(uploaded.name, uploaded.getvalue())
            df = new_df if merge_mode == "Show uploaded file only" else pd.concat([df, new_df], ignore_index=True)
            st.success(f"{report['rows']} experiments loaded.")
            if report["missing_inputs"]:
                st.warning("Columns not found in this file: " + ", ".join(report["missing_inputs"])
                           + ". They stay empty and rows without an outcome are excluded from the model.")
            if report["unmapped_columns"]:
                st.caption("Ignored columns: " + ", ".join(map(str, report["unmapped_columns"][:12])))
        except Exception as exc:
            st.error(f"Could not read {uploaded.name}: {exc}")

df = df.reset_index(drop=True)
mode = sb.radio("View", ["Crew", "Engineer"], horizontal=True,
                help="Crew shows plain-language guidance. Engineer adds scaling numbers and uncertainty.")
engineer = mode == "Engineer"

sb.divider()
sb.markdown("### Cabin conditions")
p1, p2 = sb.columns(2)
p1.button("ISS cabin", on_click=apply_preset, args=(ISS_ATMOSPHERE,), width="stretch")
p2.button("Artemis habitat", on_click=apply_preset, args=(ARTEMIS_ATMOSPHERE,), width="stretch")
sim_o2 = sb.slider("Oxygen (%)", 15.0, 40.0, step=0.5, key="sim_o2")
sim_press = sb.slider("Pressure (kPa)", 50.0, 105.0, step=0.5, key="sim_press")
sim_flow = sb.slider("Ventilation airflow (cm/s)", 0.0, 25.0, step=0.5, key="sim_flow")
sim_thick = sb.slider("Material thickness (mm)", 0.1, 10.0, step=0.1, key="sim_thick")
sim_conc = sb.checkbox("Airflow moves the same way as the flame", key="sim_conc")
if engineer:
    sim_len_mm = sb.slider("Characteristic length (mm)", 5.0, 500.0, 50.0, 5.0,
                           help="Length scale used for the Reynolds and Damköhler numbers.")
else:
    sim_len_mm = 50.0

sb.divider()
sb.markdown("### Filter experiments")
profiles = sorted(df["Mission_Profile"].dropna().unique())
phases = sorted(df["Fuel_Phase"].dropna().unique())
sel_profiles = sb.multiselect("Atmosphere", profiles, default=profiles)
sel_phases = sb.multiselect("Fuel phase", phases, default=phases)
sb.caption("Filters change what is shown. The estimate always uses every labelled experiment.")
view = df[df["Mission_Profile"].isin(sel_profiles) & df["Fuel_Phase"].isin(sel_phases)].reset_index(drop=True)

# --------------------------------------------------------------------------- #
# Estimate
# --------------------------------------------------------------------------- #
engine = get_engine(df)
pred = engine.predict(sim_o2, sim_press, sim_flow, sim_thick, sim_conc)
scaling = engine.scaling_numbers(sim_flow, sim_len_mm / 1000.0, 1150.0)
cool_all = engine.cool_flames()

sb.divider()
export = df.copy()
export["Cabin_O2_pct"], export["Cabin_Pressure_kPa"], export["Cabin_Airflow_cms"] = sim_o2, sim_press, sim_flow
export["Model_Sustain_Probability_pct"] = None if pred["prob_sustained"] is None else round(pred["prob_sustained"], 1)
sb.download_button("Download safety report (CSV)", export.to_csv(index=False, encoding="utf-8-sig"),
                   "flame_in_freefall_safety_report.csv", "text/csv", width="stretch")

# --------------------------------------------------------------------------- #
# Header, hero verdict, secondary readouts
# --------------------------------------------------------------------------- #
st.title("Flame in Freefall")
st.caption("What happens to a fire in microgravity, and what that means for the cabin you choose.")

if df["Is_Illustrative"].any():
    st.warning("Showing illustrative sample experiments, not NASA measurements. "
               "Run `python pull_data.py --download` then `python harmonize_data.py`, or upload a CSV, "
               "to analyse real PSI data.", icon="⚠️")

context = f"Cabin at {sim_o2:g}% O₂, {sim_press:g} kPa, {sim_flow:g} cm/s airflow, {sim_thick:g} mm material"
prob = pred["prob_sustained"]
if prob is None:
    tone, verdict, fill = "neutral", "Not enough labelled experiments to estimate", 0
    trust = f"<b>No estimate.</b><br>{html.escape(pred['message'])}"
else:
    tone = "ember" if prob > 50 else "safe"
    cv = pred["cv_accuracy"]
    weak = cv is not None and cv < 50
    verdict = ("Indicative: " if weak else "") + (
        ("a fire may sustain itself" if weak else "A fire is likely to sustain itself") if prob > 50
        else ("a fire may go out on its own" if weak else "A fire is likely to go out on its own"))
    fill = prob
    cv_txt = f" Leave-one-out accuracy is {cv:.0f}%." if cv is not None else ""
    badge = "Low confidence." if pred["low_confidence"] else "Moderate data volume."
    advice = (" This is below what a coin flip would give, so use it only to decide which experiments to read."
              if cv is not None and cv < 50 else "")
    trust = (f"<b>{badge}</b><br>Based on {pred['n_train']} labelled experiments.{cv_txt}{advice}")
md(f"""
<div class="ff-hero {tone}">
<div>
<div class="ff-context">{html.escape(context)}</div>
<div class="ff-verdict">{verdict}</div>
<div class="ff-bar"><span style="width:{fill:.1f}%"></span><i></i></div>
<div class="ff-scale"><span>Goes out</span><span>{'' if prob is None else f'{prob:.0f}% chance of sustaining'}</span><span>Sustains</span></div>
</div>
<div class="ff-trust">{trust}</div>
</div>
""")

n_known = int(df["Outcome"].isin([SUSTAINED, EXTINGUISHED]).sum())
pct_sustained = (df["Outcome"] == SUSTAINED).sum() / n_known * 100 if n_known else None
cool_names = ", ".join(html.escape(f) for f in cool_all["Fuel"].head(2)) or "none found in this dataset"

if engineer:
    middle = (f'<div class="ff-label">Scaling numbers at 1150 K</div>'
              f'<div class="ff-figure">Re {scaling["reynolds"]:g}, Da {scaling["damkohler"]:g}</div>'
              f'<div class="ff-label">{scaling["regime"]} flow, {scaling["stability"].lower()}</div>')
else:
    if prob is None:
        guide = "No guidance available"
    elif prob > 50 and sim_thick > 2.0:
        guide = "Do not rely on cutting airflow"
    else:
        guide = "Lower airflow toward 2 cm/s"
    note = ("Thick fuels kept smoldering at low airflow in the sample runs; use an extinguisher."
            if guide.startswith("Do not") else "Thin fuels went out when oxygen supply dropped.")
    middle = (f'<div class="ff-label">What the experiments suggest</div><div class="ff-figure">{guide}</div>'
              f'<div class="ff-label">{note} Real procedures come from NASA crew checklists.</div>')

md(f"""
<div class="ff-strip">
<div><div class="ff-label">Hidden hazards</div>
<div class="ff-figure cool">{len(cool_all)} cool-flame {'experiment' if len(cool_all) == 1 else 'experiments'}</div>
<div class="ff-label">Visible flame out, fuel still reacting: {cool_names}</div></div>
<div>{middle}</div>
<div><div class="ff-label">Dataset</div>
<div class="ff-figure">{len(df)} experiments</div>
<div class="ff-label">{'' if pct_sustained is None else f'{pct_sustained:.0f}% sustained burning. '}{len(view)} shown with current filters.</div></div>
</div>
""")


# --------------------------------------------------------------------------- #
# Chart helpers
# --------------------------------------------------------------------------- #
def style_fig(fig: go.Figure, height: int, title: str | None = None) -> go.Figure:
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=PANEL, height=height,
        font=dict(family="Source Sans, sans-serif", color=TEXT), title=dict(text=title, x=0, font=dict(size=16)) if title else None,
        margin=dict(l=8, r=8, t=44 if title else 12, b=8),
        legend=dict(orientation="h", yanchor="top", y=-0.22, x=0), hoverlabel=dict(bgcolor=NIGHT))
    fig.update_xaxes(gridcolor=HAIRLINE, zerolinecolor=HAIRLINE)
    fig.update_yaxes(gridcolor=HAIRLINE, zerolinecolor=HAIRLINE)
    return fig


def marker_sizes(frame: pd.DataFrame) -> np.ndarray:
    return 8 + 3 * np.sqrt(frame["Thickness_mm"].fillna(1.0).clip(lower=0).to_numpy())


def add_outcome_traces(fig, frame, x, y, hover_extra):
    for outcome in (SUSTAINED, EXTINGUISHED, UNKNOWN):
        sub = frame[frame["Outcome"] == outcome].dropna(subset=[x, y])
        if sub.empty:
            continue
        fig.add_trace(go.Scatter(
            x=sub[x], y=sub[y], mode="markers", name=outcome,
            marker=dict(size=marker_sizes(sub), color=OUTCOME_COLORS[outcome], opacity=0.9,
                        symbol=[FLOW_SYMBOLS.get(d, "circle") for d in sub["Flow_Direction"]],
                        line=dict(width=1, color=NIGHT)),
            customdata=sub[["Experiment_ID", "Fuel", "Risk_Score", "Pressure_kPa", "Spread_Rate_mms", "Airflow_cms", "O2_pct"]].to_numpy(),
            hovertemplate="<b>%{customdata[1]}</b><br>%{customdata[0]}<br>O₂ %{customdata[6]:.1f}% · "
                          "%{customdata[3]:.1f} kPa · %{customdata[5]:.1f} cm/s<br>"
                          "Risk score %{customdata[2]}/10" + hover_extra + "<extra></extra>"))


def add_cool_overlay(fig, frame, x, y):
    cool = frame[cool_flame_mask(frame)].dropna(subset=[x, y])
    if not cool.empty:
        fig.add_trace(go.Scatter(x=cool[x], y=cool[y], mode="markers", name="Hidden cool flame",
                                 marker=dict(size=30, color="rgba(0,0,0,0)", line=dict(width=2.5, color=COOL)),
                                 hoverinfo="skip"))


def add_cabin_marker(fig, x, y):
    fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers+text", name="Your cabin", text=["Your cabin"],
                             textposition="top center", textfont=dict(color=SIGNAL),
                             marker=dict(size=20, color=SIGNAL, symbol="star", line=dict(width=1.5, color="white")),
                             hovertemplate=f"Your cabin<br>{x:g}, {y:g}<extra></extra>"))


def add_flow_legend(fig, frame):
    for direction in [d for d in (CONCURRENT, OPPOSED, QUIESCENT, UNKNOWN) if (frame["Flow_Direction"] == d).any()]:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=f"{direction} flow",
                                 marker=dict(size=9, color=MUTED, symbol=FLOW_SYMBOLS[direction])))


def regime_map(frame):
    fig = go.Figure()
    add_outcome_traces(fig, frame, "Airflow_cms", "O2_pct", "<br>Spread %{customdata[4]:.1f} mm/s")
    add_cool_overlay(fig, frame, "Airflow_cms", "O2_pct")
    add_flow_legend(fig, frame)
    add_cabin_marker(fig, sim_flow, sim_o2)
    fig.add_hline(y=ISS_ATMOSPHERE["o2"], line_dash="dash", line_color=MUTED, annotation_text="ISS 21% O₂",
                  annotation_position="bottom right", annotation_font_color=MUTED)
    fig.add_hline(y=ARTEMIS_ATMOSPHERE["o2"], line_dash="dot", line_color=MUTED, annotation_text="Artemis 34% O₂",
                  annotation_position="top right", annotation_font_color=MUTED)
    top = max([25.0, sim_flow + 2.0] + frame["Airflow_cms"].dropna().tolist())
    fig.update_xaxes(title="Ventilation airflow (cm/s)", range=[-1, top + 2])
    fig.update_yaxes(title="Oxygen (%)", range=[14, 41])
    return style_fig(fig, 470)


def atmosphere_map(frame):
    fig = go.Figure()
    add_outcome_traces(fig, frame, "Pressure_kPa", "O2_pct", "")
    add_cool_overlay(fig, frame, "Pressure_kPa", "O2_pct")
    for name, atm in (("ISS", ISS_ATMOSPHERE), ("Artemis", ARTEMIS_ATMOSPHERE)):
        fig.add_trace(go.Scatter(x=[atm["pressure"]], y=[atm["o2"]], mode="markers+text", text=[name],
                                 textposition="bottom center", name=f"{name} design point", showlegend=False,
                                 marker=dict(size=34, color="rgba(0,0,0,0)", symbol="square-open", line=dict(width=1.5, color=MUTED)),
                                 hoverinfo="skip"))
    add_cabin_marker(fig, sim_press, sim_o2)
    fig.update_xaxes(title="Pressure (kPa)", range=[45, 110])
    fig.update_yaxes(title="Oxygen (%)", range=[14, 41])
    return style_fig(fig, 380, "Atmosphere map: pressure vs oxygen")


def spread_chart(frame):
    fig = go.Figure()
    for outcome in (SUSTAINED, EXTINGUISHED):
        sub = frame[frame["Outcome"] == outcome].dropna(subset=["O2_pct", "Spread_Rate_mms"])
        if sub.empty:
            continue
        fig.add_trace(go.Scatter(
            x=sub["O2_pct"], y=sub["Spread_Rate_mms"], mode="markers", name=outcome,
            marker=dict(size=11, color=OUTCOME_COLORS[outcome], line=dict(width=1, color=NIGHT)),
            error_y=dict(type="data", array=sub["Spread_Uncertainty_mms"].fillna(0), color=MUTED, thickness=1.4),
            text=sub["Fuel"], hovertemplate="%{text}<br>%{x:.1f}% O₂<br>%{y:.1f} mm/s<extra></extra>"))
    fig.update_xaxes(title="Oxygen (%)")
    fig.update_yaxes(title="Flame spread rate (mm/s)", rangemode="tozero")
    return style_fig(fig, 380, "Flame spread rate with measurement uncertainty")


def risk_ranking(frame):
    top = frame.sort_values("Risk_Score", ascending=False).head(12).iloc[::-1]
    labels = top["Fuel"].str.slice(0, 34) + " (" + top["Experiment_ID"] + ")"
    fig = go.Figure(go.Bar(
        x=top["Risk_Score"], y=labels, orientation="h",
        marker=dict(color=top["Risk_Score"], colorscale=[[0, SAFE], [0.5, SIGNAL], [1, EMBER]], cmin=1, cmax=10),
        hovertemplate="%{y}<br>Risk %{x}/10<extra></extra>"))
    fig.update_xaxes(range=[0, 10], title="Risk score (1 to 10)")
    return style_fig(fig, 380, "Highest-risk experiments")


def modelled_profile(row):
    """Schematic temperature history from the experiment's peak temperature. Not measured data."""
    tmax = row["Max_Temp_K"]
    if pd.isna(tmax) or row["Outcome"] == UNKNOWN:
        return None
    t, amb = np.linspace(0, 30, 121), 300.0
    noise = np.random.default_rng(zlib.crc32(str(row["Experiment_ID"]).encode())).normal(0, 5, t.size)
    if row["Outcome"] == SUSTAINED:
        temp = amb + (tmax - amb) * (1 - np.exp(-t / 6.0))
    elif is_cool_flame(row):
        temp = amb + (tmax - amb) * (1 - np.exp(-t / 3.5))
    else:
        temp = amb + (tmax - amb) * np.clip(t / 8.0, 0, 1) * np.exp(-np.clip(t - 8.0, 0, None) / 4.0)
    return t, temp + noise


def flame_field(buoyant: bool):
    x, y = np.linspace(-5, 5, 160), np.linspace(-1, 11, 190)
    X, Y = np.meshgrid(x, y)
    if buoyant:  # teardrop that stretches upward
        width = (0.35 + 1.2 * np.exp(-((Y - 1.6) / 2.0) ** 2)) * np.clip(1 - Y / 9.5, 0.06, 1) + 0.12
        return np.exp(-(X / width) ** 2) * np.exp(-((Y - 3.4) / 3.4) ** 2)
    return np.exp(-(X ** 2 + (Y - 4.6) ** 2) / (2 * 1.35 ** 2))  # diffusion-limited sphere


def flame_figure(buoyant: bool):
    scale = ([[0, NIGHT], [0.35, "#B3261E"], [0.7, "#FF8A3D"], [1, "#FFE9A8"]] if buoyant
             else [[0, NIGHT], [0.4, "#1B4FD8"], [0.75, COOL], [1, "#EAFBFF"]])
    fig = go.Figure(go.Heatmap(z=flame_field(buoyant), colorscale=scale, showscale=False, hoverinfo="skip"))
    if buoyant:
        fig.add_annotation(x=118, y=150, ax=118, ay=108, xref="x", yref="y", axref="x", ayref="y", showarrow=True,
                           arrowhead=3, arrowcolor=TEXT, text="Hot gas rises", font=dict(color=TEXT), yshift=14)
    else:
        fig.add_annotation(x=80, y=18, showarrow=False, text="Oxygen arrives by diffusion only", font=dict(color=TEXT))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return style_fig(fig, 400)


# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #
tab_map, tab_g, tab_ai, tab_data, tab_3d = st.tabs(
    ["Regime map", "Earth vs microgravity", "Evidence assistant", "Data", "3D cabin"])

with tab_map:
    if view.empty:
        st.info("No experiments match the current filters. Widen the atmosphere or fuel-phase filters in the sidebar.")
    else:
        left, right = st.columns([3, 2], gap="large")
        with left:
            st.subheader("Where flames survive")
            st.caption("Marker colour is the outcome, marker size is material thickness and marker shape is flow direction. "
                       "Blue rings mark hidden cool flames.")
            st.plotly_chart(regime_map(view), width="stretch")
        with right:
            st.subheader("Inspect one experiment")
            idx = st.selectbox("Experiment", list(view.index),
                               format_func=lambda i: f"{view.loc[i, 'Experiment_ID']}  {view.loc[i, 'Fuel']}")
            row = view.loc[idx]
            profile = modelled_profile(row)
            if profile is None:
                st.info("This experiment has no peak temperature or outcome, so no temperature profile can be drawn.")
            else:
                fig_t = go.Figure(go.Scatter(x=profile[0], y=profile[1], mode="lines", line=dict(color=SIGNAL, width=3),
                                             hovertemplate="%{x:.0f} s: %{y:.0f} K<extra></extra>"))
                fig_t.add_hline(y=VISIBLE_FLAME_K, line_dash="dash", line_color=COOL,
                                annotation_text=f"Visible-flame threshold ~{VISIBLE_FLAME_K:.0f} K", annotation_font_color=COOL)
                fig_t.update_xaxes(title="Time (s)")
                fig_t.update_yaxes(title="Temperature (K)")
                st.plotly_chart(style_fig(fig_t, 280), width="stretch")
                st.caption("Schematic curve built from this experiment's peak temperature. It is not a measured thermocouple trace.")
            kind = "cool" if is_cool_flame(row) else ("ember" if row["Outcome"] == SUSTAINED else "safe")
            thickness = "unknown thickness" if pd.isna(row["Thickness_mm"]) else f"{row['Thickness_mm']:g} mm"
            md(f"""
            <div class="ff-note {kind}"><b>{html.escape(row['Fuel'])}</b>: {row['Outcome'].lower()}, {thickness}, {row['Flow_Direction'].lower()} flow.
            Risk score {row['Risk_Score']}/10.<br>{html.escape(row['Notes']) or 'No notes recorded.'}</div>
            """)
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.plotly_chart(atmosphere_map(view), width="stretch")
        with c2:
            st.plotly_chart(spread_chart(view) if engineer else risk_ranking(view), width="stretch")

with tab_g:
    st.subheader("Why microgravity changes everything")
    st.caption("Schematic illustration of flame shape, not simulation output.")
    g1, g0 = st.columns(2, gap="large")
    with g1:
        st.markdown("#### Earth (1g)")
        st.plotly_chart(flame_figure(True), width="stretch")
    with g0:
        st.markdown("#### Microgravity (0g)")
        st.plotly_chart(flame_figure(False), width="stretch")
    st.markdown("""
| | Earth (1g) | Microgravity (0g) |
|---|---|---|
| What moves the gas | Buoyancy lifts hot gas and pulls in fresh air | Almost nothing; oxygen reaches the flame by diffusion |
| Flame shape | Tall teardrop | Small sphere |
| Smoke and soot | Rises to ceiling detectors; sooty yellow flame | Does not rise; spreads with cabin ventilation |
| Visibility | Obvious | Cooler, dimmer and easy to miss |
""")

with tab_ai:
    st.subheader("Ask the experiments")
    st.caption("Answers are assembled only from the experiments in the dataset, with the matching records shown below.")
    examples = ["If we turn off the ventilation fan, does PMMA plastic go out?",
                "How does cable insulation behave in the Artemis 34% oxygen atmosphere?",
                "Which fuel keeps reacting after the visible flame goes out?"]
    example = st.selectbox("Start from an example", examples)
    question = st.text_input("Your question", value=example)
    if question.strip():
        result = engine.ask(question)
        if not result["evidence"]:
            st.info("No closely matching experiment found. Name a material, an oxygen level or an airflow to narrow it down.")
        else:
            md(f"""
            <div class="ff-note ember"><b>What the closest experiments show</b> (match strength {result['confidence']:.0f}%)<br>{html.escape(result['answer'])}</div>
            """)
            st.markdown("**Source records**")
            for ev in result["evidence"]:
                with st.expander(f"{ev['text'][:90]}…  (match {ev['score']:.0f}%)"):
                    st.write(ev["text"])
                    if bool(df.loc[ev["index"], "Is_Illustrative"]):
                        st.caption("Illustrative sample record, not a NASA measurement.")

with tab_data:
    st.subheader("Standardised experiment table")
    if view.empty:
        st.info("No experiments match the current filters.")
    else:
        st.dataframe(
            view, width="stretch", hide_index=True,
            column_config={
                "Risk_Score": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=10, format="%.1f"),
                "Is_Illustrative": st.column_config.CheckboxColumn("Illustrative"),
                "Notes": st.column_config.TextColumn(width="large"),
            })
        st.download_button("Download this view (CSV)", view.to_csv(index=False, encoding="utf-8-sig"),
                           "flame_in_freefall_view.csv", "text/csv")

with tab_3d:
    st.subheader("ISS cabin fire, in 3D")
    st.caption("Loads a 39 MB cabin model, so it starts on request. Double-click any surface in the scene to start a fire there.")
    wanted = st.toggle("Load 3D cabin", key="load3d")
    if not wanted:
        st.session_state.pop("sim_params", None)
    else:
        current = {"o2": sim_o2, "flow": sim_flow}
        if st.button("Use the sidebar oxygen and airflow"):
            st.session_state.sim_params = current
        params = dict(st.session_state.setdefault("sim_params", current))
        params["modelUrl"] = "/app/static/ISS_Internal.glb" if GLB_FILE.exists() else None
        if not SIM_FILE.exists():
            st.error(f"Missing {SIM_FILE.name}. It must sit next to app.py.")
        else:
            if not GLB_FILE.exists():
                st.info("No model found in `static/ISS_Internal.glb`. Use the file picker inside the viewer to load one.")
            page = SIM_FILE.read_text(encoding="utf-8").replace("/*__SIM_PARAMS__*/ {}", json.dumps(params))
            components.html(page, height=720)