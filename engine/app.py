import time
import streamlit as st
from engine.scheduler import (
    load_drug_database,
    build_optimized_schedule,
    build_postop_taper_plan,
    format_printable_regimen_card,
)

st.set_page_config(page_title="OculoKine | Ocular PK Optimizer", layout="wide")

# Low-glare Warm Obsidian palette for photophobic / dilated-pupil patients
st.markdown("""
    <style>
    .stApp { background-color: #121316; color: #E8EAED; }
    h1, h2, h3 { color: #8AB4F8; }
    .timer-box {
        background-color: #1E2025;
        border: 1px solid #3C4043;
        border-radius: 8px;
        padding: 16px;
        text-align: center;
        margin-bottom: 12px;
    }
    </style>
""", unsafe_allow_html=True)

st.title("OculoKine: Ocular Pharmacokinetics & Multi-Drop Regimen Optimizer")
st.caption("Deterministic viscosity sequencing, combination de-duplication, post-op tapers, and punctal occlusion timers.")

db = load_drug_database()
drug_options = {f"{v['generic_name']} ({v['therapeutic_class']})": k for k, v in db.items()}

col1, col2 = st.columns([1, 2.2])

with col1:
    st.subheader("1. Patient & Regimen Inputs")
    patient_label = st.text_input("Patient ID / Case Label (Optional)", value="Glaucoma + Post-Op Regimen")

    selected_labels = st.multiselect(
        "Select Prescribed Eye Drops",
        options=list(drug_options.keys()),
        default=[
            "Timolol Maleate 0.5% (Beta-Blocker)",
            "Prednisolone Acetate 1% (Corticosteroid)",
            "Hydroxypropyl Guar / Carbomer Gel (High-Viscosity Lubricant)",
        ],
    )

    regimen = []
    for label in selected_labels:
        d_id = drug_options[label]
        freq = st.selectbox(f"Doses/day — {db[d_id]['generic_name']}", [1, 2, 3, 4], index=1, key=f"freq_{d_id}")
        regimen.append({"drug": db[d_id], "daily_doses": freq})

    conditions = st.multiselect(
        "Systemic Conditions & Oral Medications",
        options=[
            "asthma",
            "severe_COPD",
            "sinus_bradycardia",
            "oral_beta_blocker",
            "oral_acetazolamide",
            "sulfonamide_allergy",
            "MAO_inhibitor",
            "active_herpetic_keratitis",
            "fungal_keratitis",
        ],
    )

    wake = st.text_input("Wake Time (24h HH:MM)", value="07:00")
    sleep = st.text_input("Bedtime (24h HH:MM)", value="22:30")

with col2:
    if not regimen:
        st.info("Select at least one ophthalmic medication on the left to generate a schedule.")
    else:
        result = build_optimized_schedule(regimen, conditions, wake_time=wake, sleep_time=sleep)

        # Top safety & preservative dashboard
        m1, m2 = st.columns(2)
        m1.metric("Cumulative Daily BAK Load", f"{result['daily_bak_load']:.3f}%")
        m2.metric("Active Safety Alerts", len(result["alerts"]))

        for alert in result["alerts"]:
            if alert["severity"] == "CRITICAL":
                st.error(f"**{alert['title']}**: {alert['detail']}")
            else:
                st.warning(f"**{alert['title']}**: {alert['detail']}")

        tab_sched, tab_taper, tab_timer, tab_print = st.tabs([
            "Daily PK Schedule",
            "Post-Op Steroid Taper",
            "Live Occlusion & Washout Timer",
            "Printable Regimen Card",
        ])

        # --- TAB 1: DAILY OPTIMIZED SCHEDULE ---
        with tab_sched:
            display_cols = [
                "Step",
                "Time",
                "Medication",
                "Formulation",
                "Prep",
                "Punctal Occlusion",
                "Washout Wait After",
            ]
            for period, steps in result["timelines"].items():
                st.markdown(f"### {period}")
                clean_rows = [{k: row[k] for k in display_cols} for row in steps]
                st.table(clean_rows)
                for s in steps:
                    st.caption(f"**Step {s['Step']} ({s['Medication']}):** {s['Clinical Note']}")

        # --- TAB 2: POST-OP CORTICOSTEROID TAPER ---
        with tab_taper:
            st.markdown("### Automated Multi-Week Corticosteroid Taper")
            steroid_ids = [k for k, v in db.items() if v["therapeutic_class"] == "Corticosteroid"]
            selected_steroid_id = st.selectbox(
                "Taper Medication",
                options=steroid_ids,
                format_func=lambda x: db[x]["generic_name"],
            )
            taper_preset = st.selectbox(
                "Standard Post-Op Taper Protocol",
                options=["4-Week Standard (4 -> 3 -> 2 -> 1/day)", "3-Week Rapid (3 -> 2 -> 1/day)"],
            )
            weekly_doses = (4, 3, 2, 1) if "4-Week" in taper_preset else (3, 2, 1)

            taper_plan = build_postop_taper_plan(
                base_regimen=regimen,
                taper_drug=db[selected_steroid_id],
                patient_conditions=conditions,
                weekly_doses=weekly_doses,
                wake_time=wake,
                sleep_time=sleep,
            )

            for wk in taper_plan:
                with st.expander(
                    f"Week {wk['week']} — {db[selected_steroid_id]['generic_name']} ({wk['taper_doses']}x/day) | Daily BAK: {wk['daily_bak_load']:.3f}%",
                    expanded=(wk["week"] == 1),
                ):
                    for period, steps in wk["timelines"].items():
                        st.markdown(f"**{period}**")
                        clean_rows = [{k: row[k] for k in display_cols} for row in steps]
                        st.table(clean_rows)

        # --- TAB 3: LIVE PUNCTAL OCCLUSION & WASHOUT TIMER ---
        with tab_timer:
            st.markdown("### Guided Instillation Countdown Timer")
            available_periods = list(result["timelines"].keys())
            chosen_period = st.selectbox("Select Dosing Window to Run", available_periods)
            period_steps = result["timelines"][chosen_period]

            step_idx = st.selectbox(
                "Select Step",
                options=list(range(len(period_steps))),
                format_func=lambda i: f"Step {period_steps[i]['Step']}: {period_steps[i]['Medication']} ({period_steps[i]['Time']})",
            )
            active_step = period_steps[step_idx]

            st.info(
                f"**Prep:** {active_step['Prep']} | "
                f"**Punctal Occlusion:** {active_step['Punctal Occlusion']} | "
                f"**Washout Wait Before Next Drop:** {active_step['Washout Wait After']}"
            )

            c_occ, c_wash = st.columns(2)
            with c_occ:
                occ_sec = active_step["OcclusionSec"]
                if occ_sec > 0:
                    if st.button(f"Start Punctal Occlusion Timer ({occ_sec}s)", key="btn_occ"):
                        placeholder = st.empty()
                        for remaining in range(occ_sec, -1, -1):
                            placeholder.markdown(
                                f"<div class='timer-box'><h3>Nasolacrimal Occlusion</h3><h2>{remaining} sec remaining</h2><p>Keep eyes gently closed and press inner corner.</p></div>",
                                unsafe_allow_html=True,
                            )
                            time.sleep(1)
                        st.success("Punctal occlusion complete!")
                else:
                    st.caption("No punctal occlusion required for this drop.")

            with c_wash:
                wash_min = active_step["WashoutMin"]
                if wash_min > 0:
                    if st.button(f"Start Washout Interval Timer ({wash_min} min)", key="btn_wash"):
                        placeholder = st.empty()
                        total_sec = wash_min * 60
                        for remaining in range(total_sec, -1, -1):
                            mins, secs = divmod(remaining, 60)
                            placeholder.markdown(
                                f"<div class='timer-box'><h3>Pre-Corneal Washout Wait</h3><h2>{mins:02d}:{secs:02d} remaining</h2><p>Wait before instilling the next medication.</p></div>",
                                unsafe_allow_html=True,
                            )
                            time.sleep(1)
                        st.success("Washout window complete — safe to instill next drop!")
                else:
                    st.caption("Final medication in sequence — no washout wait needed.")

        # --- TAB 4: PRINTABLE / DOWNLOADABLE PATIENT CARD ---
        with tab_print:
            st.markdown("### Clinic Handover & Printable Patient Instruction Card")
            card_text = format_printable_regimen_card(patient_label, result, taper_summary=taper_plan)
            st.download_button(
                label="Download Patient Regimen Card (.txt)",
                data=card_text,
                file_name="oculokine_patient_schedule.txt",
                mime="text/plain",
            )
            st.code(card_text, language="text")
