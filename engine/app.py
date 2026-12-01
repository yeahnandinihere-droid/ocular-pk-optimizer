import streamlit as st
import pandas as pd
from engine.scheduler import load_drug_database, build_optimized_schedule

st.set_page_config(page_title="OculoKine | Ocular PK Optimizer", layout="wide")

# Low-glare Warm Obsidian styling for photophobic / dilated-pupil patients
st.markdown("""
    <style>
    .stApp { background-color: #121316; color: #E8EAED; }
    h1, h2, h3 { color: #8AB4F8; }
    </style>
""", unsafe_allow_html=True)

st.title("OculoKine: Ocular Pharmacokinetics & Drop-Washout Optimizer")
st.caption("Deterministic viscosity sequencing, pre-corneal washout intervals, and systemic risk auditing.")

db = load_drug_database()
drug_options = {f"{v['generic_name']} ({v['therapeutic_class']})": k for k, v in db.items()}

col1, col2 = st.columns([1, 2])

with col1:
    st.subheader("1. Patient Regimen & Profile")
    selected_labels = st.multiselect(
        "Select Prescribed Eye Drops",
        options=list(drug_options.keys()),
        default=[
            "Timolol Maleate 0.5% (Beta-Blocker)",
            "Prednisolone Acetate 1% (Corticosteroid)",
            "Hydroxypropyl Guar / Carbomer Gel (High-Viscosity Lubricant)"
        ]
    )

    regimen = []
    for label in selected_labels:
        d_id = drug_options[label]
        freq = st.selectbox(f"Doses/day for {db[d_id]['generic_name']}", [1, 2, 3, 4], index=1, key=d_id)
        regimen.append({"drug": db[d_id], "daily_doses": freq})

    conditions = st.multiselect(
        "Systemic Conditions & Oral Medications",
        options=[
            "asthma", "severe_COPD", "sinus_bradycardia", "oral_beta_blocker",
            "oral_acetazolamide", "sulfonamide_allergy", "high_myopia_retinal_tear_risk"
        ]
    )

    wake = st.text_input("Wake Time (24h HH:MM)", value="07:00")
    sleep = st.text_input("Bedtime (24h HH:MM)", value="22:30")

with col2:
    st.subheader("2. Optimized Pharmacokinetic Schedule")
    if not regimen:
        st.info("Select at least one ophthalmic medication on the left to generate a schedule.")
    else:
        result = build_optimized_schedule(regimen, conditions, wake_time=wake, sleep_time=sleep)

        # Safety & BAK Metrics
        st.metric("Cumulative Daily BAK Preservative Load", f"{result['daily_bak_load']:.3f}%")

        for alert in result["alerts"]:
            if alert["severity"] == "CRITICAL":
                st.error(f"**{alert['title']}**: {alert['detail']}")
            else:
                st.warning(f"**{alert['title']}**: {alert['detail']}")

        for period, steps in result["timelines"].items():
            st.markdown(f"### {period}")
            df = pd.DataFrame(steps)
            st.dataframe(df[["Step", "Time", "Medication", "Formulation", "Prep", "Punctal Occlusion", "Washout Wait After"]], use_container_width=True, hide_index=True)
            for s in steps:
                st.caption(f"**Step {s['Step']} ({s['Medication']}):** {s['Clinical Note']}")
