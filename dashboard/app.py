import requests
import pandas as pd
import streamlit as st
from datetime import datetime

API = "http://127.0.0.1:8001"

st.set_page_config(page_title="NHS Digital Twin", layout="wide")

# ---------- helpers ----------
def safe_get(url, params=None, timeout=10):
    try:
        r = requests.get(url, params=params, timeout=timeout)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)

def safe_post(url, json_body=None, timeout=10):
    try:
        r = requests.post(url, json=json_body, timeout=timeout)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)

def risk_band(r):
    if r is None:
        return "Unknown", "secondary"
    if r < 0.30:
        return "Low", "success"
    if r < 0.60:
        return "Moderate", "warning"
    return "High", "error"

def advice_from_signals(hf_risk, af_risk, hr, sbp):
    clinician = []
    patient = []
    notes = []

    if hr is not None and hr >= 110:
        notes.append("Heart rate is elevated.")
        clinician.append("Review rate control strategy; consider ECG review if symptomatic.")
        patient.append("Avoid caffeine today; rest and monitor symptoms.")

    if sbp is not None and sbp < 100:
        notes.append("Systolic blood pressure is low.")
        clinician.append("Assess volume status and meds; consider orthostatic BP check.")
        patient.append("Stay hydrated; stand up slowly; seek help if dizzy.")

    if hf_risk is not None and hf_risk >= 0.60:
        notes.append("HF risk is high in the current window.")
        clinician.append("Consider urgent review if worsening symptoms; review fluid status and diuretics.")
        patient.append("If breathless, chest pain, or swelling worsens, seek urgent care.")

    if af_risk is not None and af_risk >= 0.60:
        notes.append("AF recurrence risk is high.")
        clinician.append("Review AF burden, anticoagulation status, and rate/rhythm control plan.")
        patient.append("Track palpitations; avoid alcohol; ensure medication adherence.")

    if not notes:
        notes = ["Signals are stable in the selected window. Continue monitoring."]
        clinician.append("Continue routine monitoring; no urgent action suggested by the model.")
        patient.append("Keep usual routine; continue tracking and medication adherence.")

    return notes, clinician, patient

def latest_value(df, code):
    d = df[df["code"] == code]
    return None if d.empty else float(d.iloc[0]["value_num"])

# ---------- UI ----------
st.title("NHS Digital Twin Prototype")

st.caption("Prototype decision-support dashboard. Not medical advice.")

# Sidebar
st.sidebar.header("Controls")
patient_id = st.sidebar.text_input("Patient ID", value="pat-002")
window_minutes = st.sidebar.slider("Window (minutes)", 5, 240, 60)
limit = st.sidebar.slider("Latest stream points", 5, 50, 20)
simulate_seconds = st.sidebar.slider("Simulate seconds", 5, 60, 10)

c1, c2 = st.sidebar.columns(2)
if c1.button("Simulate"):
    data, err = safe_get(
        f"{API}/simulate/{patient_id}",
        params={"seconds": simulate_seconds},
        timeout=120
    )


if c2.button("Refresh"):
    st.rerun()

# Connectivity check
health, herr = safe_get(f"{API}/health")
if herr:
    st.error(f"Backend not reachable at {API}. Start uvicorn on port 8001.\n\n{herr}")
    st.stop()

tabs = st.tabs(["Overview", "Timeline", "What-If", "Scenario Simulator"])

# ---------- data pulls ----------
latest, err = safe_get(f"{API}/stream/{patient_id}/latest", params={"limit": limit})
if err:
    st.error(f"Could not load latest stream: {err}")
    st.stop()

df_latest = pd.DataFrame(latest)
if not df_latest.empty:
    df_latest["time"] = pd.to_datetime(df_latest["time"])
    df_latest = df_latest.sort_values("time", ascending=False)

# HF trajectory
traj, terr = safe_get(f"{API}/twin/hf/{patient_id}/trajectory", params={"minutes": window_minutes})
df_traj = pd.DataFrame(traj.get("trajectory", [])) if traj else pd.DataFrame()

if not df_traj.empty:
    df_traj["time"] = pd.to_datetime(df_traj["time"])
    df_traj = df_traj.sort_values("time")

# AF risk
af, aerr = safe_get(f"{API}/twin/af/{patient_id}/risk", params={"minutes": window_minutes})
af_risk = af.get("af_recurrence_risk") if af else None

# Extract key signals
hr = latest_value(df_latest, "heart-rate") if not df_latest.empty else None
sbp = latest_value(df_latest, "systolic-bp") if not df_latest.empty else None
hf_latest = float(df_traj.iloc[-1]["risk"]) if not df_traj.empty else None

hf_band, hf_kind = risk_band(hf_latest)
af_band, af_kind = risk_band(af_risk)

# Fake patient display name (until you add a GET patient endpoint)
display_name = {
    "pat-001": "John Doe",
    "pat-002": "Alice Khan"
}.get(patient_id, patient_id)

# ---------- Overview ----------
with tabs[0]:
    # Header row
    left, mid, right = st.columns([2.2, 1.2, 1.6])

    with left:
        st.markdown(f"### 👤 {display_name}")
        st.write(f"**Patient ID:** {patient_id}")
        st.write(f"**Monitoring Window:** last {window_minutes} minutes")

        last_updated = None
        if not df_latest.empty:
            last_updated = df_latest.iloc[0]["time"].to_pydatetime()
        st.write(f"**Last Updated:** {last_updated.strftime('%Y-%m-%d %H:%M:%S')} UTC" if last_updated else "**Last Updated:** —")

    with mid:
        st.markdown("### 🧬 Twin Status")
        st.success("Connected ✅")
        st.write(f"**HF Risk Band:** {hf_band}")
        st.write(f"**AF Risk Band:** {af_band}")

    with right:
        st.markdown("### 🧠 Digital Twin Assistant")
        notes, clinician, patient = advice_from_signals(hf_latest, af_risk, hr, sbp)
        for n in notes:
            st.info(n)

    # KPI cards
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("❤️ Heart Rate (bpm)", f"{hr:.0f}" if hr is not None else "—")
    k2.metric("🩸 Systolic BP (mmHg)", f"{sbp:.0f}" if sbp is not None else "—")
    k3.metric("🫀 HF Risk (latest)", f"{hf_latest:.2f}" if hf_latest is not None else "—")
    k4.metric("⚡ AF Risk", f"{af_risk:.2f}" if af_risk is not None else "—")

    # Recommendations split
    st.markdown("### Recommendations")
    r1, r2 = st.columns(2)
    with r1:
        st.markdown("#### For Clinician")
        for x in clinician:
            st.write(f"- {x}")
    with r2:
        st.markdown("#### For Patient")
        for x in patient:
            st.write(f"- {x}")

    st.markdown("### Latest Stream (raw)")
    st.dataframe(df_latest)

# ---------- Timeline ----------
with tabs[1]:
    st.markdown("### Risk Trajectory")
    if df_traj.empty:
        st.warning("No trajectory points yet. Click Simulate.")
    else:
        st.line_chart(df_traj.set_index("time")[["risk"]])

        st.markdown("### Signals (HR / SBP)")
        # make a simple timeseries from df_latest
        if df_latest.empty:
            st.info("No stream data.")
        else:
            df_ts = df_latest.sort_values("time")
            pivot = df_ts.pivot_table(index="time", columns="code", values="value_num", aggfunc="last")
            # show only if present
            cols = [c for c in ["heart-rate", "systolic-bp"] if c in pivot.columns]
            if cols:
                st.line_chart(pivot[cols])
            else:
                st.info("No HR/SBP in stream yet.")

        st.markdown("### Trajectory Table")
        st.dataframe(df_traj.tail(60))

# ---------- What-If ----------
with tabs[2]:
    st.markdown("### Intervention Simulator (What-If)")
    st.write("Choose an intervention and compare expected risk change.")

    intervention = st.selectbox(
        "Intervention",
        ["beta_blocker_up", "salt_reduction", "activity_up"]
    )

    if st.button("Run What-If"):
        res, perr = safe_post(f"{API}/twin/whatif", json_body={"patient_id": patient_id, "intervention": intervention})
        if perr:
            st.error(f"What-if failed: {perr}")
        else:
            st.success("What-if completed.")
            st.json(res)

            b = res.get("before", {})
            a = res.get("after", {})

            cA, cB, cC = st.columns(3)
            cA.metric("Before HF Risk", f"{b.get('hf_risk')}")
            cB.metric("After HF Risk", f"{a.get('hf_risk')}")
            delta = None
            try:
                delta = float(a.get("hf_risk")) - float(b.get("hf_risk"))
            except Exception:
                pass
            cC.metric("Delta", f"{delta:.2f}" if delta is not None else "—")

            st.info("Tip: If delta is small, increase simulation seconds or add a high HR / low BP point to see changes.")

# ---------- Scenario Simulator ----------
with tabs[3]:
    st.markdown("### 🧪 Scenario Simulator (NHS Workflow Demo)")
    st.write("This simulates how a clinician uses the twin during monitoring, deterioration, and intervention.")

    scenario = st.selectbox(
        "Choose a scenario",
        [
            "Heart Failure Deterioration + Beta Blocker Response",
            "AF Recurrence Risk Spike + Monitoring",
        ]
    )

    speed = st.slider("Speed (seconds between points)", 0.2, 2.0, 0.5)
    points = st.slider("Number of steps", 8, 30, 12)

    if "scenario_log" not in st.session_state:
        st.session_state["scenario_log"] = []

    col1, col2, col3 = st.columns(3)

    if col1.button("▶ Run Scenario"):
        st.session_state["scenario_log"] = []
        st.info("Running scenario... (watch vitals + risk + recommendations change)")

        import time
        import random

        # Scenario patterns
        if scenario.startswith("Heart Failure"):
            # stable -> deterioration (HR up, SBP down) -> intervention -> improvement
            seq = []
            for i in range(points):
                if i < points // 3:
                    hr = random.randint(70, 90)
                    sbp = random.randint(110, 135)
                    tag = "Stable monitoring"
                elif i < 2 * points // 3:
                    hr = random.randint(110, 140)
                    sbp = random.randint(85, 100)
                    tag = "Deterioration detected"
                else:
                    hr = random.randint(85, 110)
                    sbp = random.randint(95, 115)
                    tag = "Post-intervention response"
                seq.append((hr, sbp, tag))

        else:
            # AF-like: high HR variability spikes
            seq = []
            base = random.randint(75, 95)
            for i in range(points):
                if i < points // 2:
                    hr = base + random.randint(-5, 5)
                    tag = "Stable rhythm"
                else:
                    hr = base + random.randint(-25, 35)
                    tag = "Irregular rhythm / variability"
                sbp = random.randint(105, 135)
                seq.append((hr, sbp, tag))

        # Run sequence: push into backend
        for hr, sbp, tag in seq:
            safe_post(f"{API}/stream/vital", json_body={
                "patient_id": patient_id,
                "code": "heart-rate",
                "value_num": hr,
                "unit": "bpm",
                "source": "scenario"
            }, timeout=20)

            safe_post(f"{API}/stream/vital", json_body={
                "patient_id": patient_id,
                "code": "systolic-bp",
                "value_num": sbp,
                "unit": "mmHg",
                "source": "scenario"
            }, timeout=20)

            # pull latest risks
            hf_now, _ = safe_get(f"{API}/twin/hf/{patient_id}", timeout=20)
            af_now, _ = safe_get(f"{API}/twin/af/{patient_id}/risk", params={"minutes": window_minutes}, timeout=20)

            hf_r = hf_now.get("risk_score") if hf_now else None
            af_r = af_now.get("af_recurrence_risk") if af_now else None

            # alert logic (dashboard demo)
            alert = None
            if hf_r is not None and hf_r >= 0.6:
                alert = "⚠ HF risk high — clinician review recommended"
            if af_r is not None and af_r >= 0.6:
                alert = "⚡ AF recurrence risk high — consider ECG and rhythm review"

            st.session_state["scenario_log"].append({
                "time": datetime.utcnow().strftime("%H:%M:%S"),
                "hr": hr,
                "sbp": sbp,
                "hf_risk": hf_r,
                "af_risk": af_r,
                "state": tag,
                "alert": alert
            })

            time.sleep(speed)

        st.success("Scenario completed ✅")
        st.rerun()

    if col2.button("🧹 Clear Log"):
        st.session_state["scenario_log"] = []
        st.rerun()

    if col3.button("📌 Suggest Intervention Now"):
        res, err = safe_post(
            f"{API}/twin/whatif",
            json_body={"patient_id": patient_id, "intervention": "beta_blocker_up"},
            timeout=30
        )
        if err:
            st.error(f"What-if failed: {err}")
        else:
            # show safely even if backend returns weird structure
            if isinstance(res, dict):
                if "ERROR" in res:
                    st.warning("Intervention response returned an error structure:")
                    st.write(res["ERROR"])
                else:
                    st.success("Intervention simulated ✅")
                    st.write("Before vs After")
                    st.write(res)
            else:
                st.warning("Intervention returned a non-JSON object:")
                st.write(res)


    # Display logs
    st.markdown("### Live Scenario Log")
    df_log = pd.DataFrame(st.session_state["scenario_log"])
    if df_log.empty:
        st.info("Click **Run Scenario** to start a demo workflow.")
    else:
        # Alert banner if last step has alert
        last = df_log.iloc[-1].to_dict()
        if last.get("alert"):
            st.error(last["alert"])

        # show live KPIs from last step
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("❤️ HR", f"{last.get('hr')}")
        k2.metric("🩸 SBP", f"{last.get('sbp')}")
        k3.metric("🫀 HF Risk", f"{(last.get('hf_risk') if last.get('hf_risk') is not None else '—')}")
        k4.metric("⚡ AF Risk", f"{(last.get('af_risk') if last.get('af_risk') is not None else '—')}")

        st.dataframe(df_log.tail(30), use_container_width=True)
        st.markdown("### 🧑‍⚕️ Clinical Conversation (Simulated)")

        hr_now = last.get("hr")
        sbp_now = last.get("sbp")
        hf_now = last.get("hf_risk")
        af_now = last.get("af_risk")
        state = last.get("state")

        # Simple talk logic
        nurse_msg = f"Vitals update: HR {hr_now} bpm, SBP {sbp_now} mmHg. Status: {state}."
        doctor_msg = "Continue monitoring."
        twin_msg = "Signals appear stable in the current window."

        if state == "Deterioration detected":
            doctor_msg = "Deterioration detected. Start clinical review and consider intervention."
            twin_msg = "Rising risk signals detected. Check symptoms, volume status, and medication adherence."

        if state == "Post-intervention response":
            doctor_msg = "Response phase. Compare pre/post vitals and confirm clinical stability."
            twin_msg = "Post-intervention trend suggests improvement. Continue monitoring for sustained stability."

        if hf_now is not None and hf_now >= 0.6:
            doctor_msg = "HF risk elevated. Review symptoms, meds, and consider escalation if persistent."
            twin_msg = "HF risk is high. Likely influenced by elevated HR and/or low SBP. Consider medication review and symptom assessment."

        if af_now is not None and af_now >= 0.6:
            doctor_msg = "AF risk elevated. Consider ECG review and rhythm plan."
            twin_msg = "AF recurrence risk is high due to HR variability. Consider ECG review and confirm anticoagulation status."

        if (hr_now is not None and hr_now >= 130) and (sbp_now is not None and sbp_now < 100):
            doctor_msg = "Escalate now. High HR with low BP. Arrange urgent assessment."
            twin_msg = "Combined high HR + low SBP indicates instability. Trigger escalation workflow."


        # Render as chat bubbles (simple + nice)
        st.markdown(
                f"""
            <style>
            .chat-bubble {{
            padding: 14px;
            border-radius: 14px;
            margin-bottom: 10px;
            border: 1px solid rgba(255,255,255,0.15);
            color: #ffffff !important;
            font-size: 15px;
            line-height: 1.4;
            }}
            .nurse {{ background: #1f3a8a; }}      /* deep blue */
            .doctor {{ background: #7c2d12; }}     /* deep brown */
            .twin {{ background: #14532d; }}       /* deep green */
            .chat-title {{
            font-weight: 700;
            margin-bottom: 6px;
            font-size: 14px;
            opacity: 0.95;
            }}
            </style>

            <div class="chat-bubble nurse">
            <div class="chat-title">👩‍⚕️ Nurse</div>
            {nurse_msg}
            </div>

            <div class="chat-bubble doctor">
            <div class="chat-title">🧑‍⚕️ Doctor</div>
            {doctor_msg}
            </div>

            <div class="chat-bubble twin">
            <div class="chat-title">🤖 Twin Assistant</div>
            {twin_msg}
            </div>
            """,
                unsafe_allow_html=True
            )

