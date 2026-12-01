import json
from datetime import datetime, timedelta
from pathlib import Path


def load_drug_database(filepath="data/ophthalmic_drugs.json"):
    with open(Path(filepath), "r", encoding="utf-8") as f:
        return {drug["drug_id"]: drug for drug in json.load(f)}


def audit_safety_and_preservatives(selected_regimen, patient_conditions):
    """Checks systemic contraindications, duplicate classes, and cumulative BAK load."""
    alerts = []
    seen_classes = {}
    daily_bak_load = 0.0

    for item in selected_regimen:
        drug = item["drug"]
        freq = item["daily_doses"]

        # 1. Duplicate therapeutic class check
        t_class = drug["therapeutic_class"]
        if t_class in seen_classes and t_class not in ["Aqueous Lubricant", "High-Viscosity Lubricant"]:
            alerts.append({
                "severity": "HIGH",
                "title": f"Duplicate Therapeutic Class ({t_class})",
                "detail": f"{seen_classes[t_class]} and {drug['generic_name']} share the same mechanism."
            })
        seen_classes[t_class] = drug["generic_name"]

        # 2. Systemic & oral interaction check
        conflicts = set(drug["systemic_contraindications"]).intersection(set(patient_conditions))
        if conflicts:
            alerts.append({
                "severity": "CRITICAL",
                "title": f"Contraindication: {drug['generic_name']}",
                "detail": f"Conflicts with patient condition/medication: {', '.join(conflicts)}."
            })

        # 3. Cumulative BAK preservative toxicity calculation
        daily_bak_load += drug["bak_concentration_pct"] * freq

    if daily_bak_load >= 0.04:
        alerts.append({
            "severity": "MODERATE",
            "title": f"High Cumulative BAK Preservative Load ({daily_bak_load:.3f}%/day)",
            "detail": "Elevated risk of corneal epithelial toxicity. Consider switching to preservative-free unit-dose vials."
        })

    return alerts, round(daily_bak_load, 4)


def _sort_cluster_key(drug):
    """Sorts by ascending viscosity tier (1->5), placing stinging acidic drops last within Tier 1."""
    stinging_penalty = 1 if "stinging" in drug["special_instructions"].lower() else 0
    return (drug["viscosity_tier"], stinging_penalty)


def build_optimized_schedule(selected_regimen, patient_conditions, wake_time="07:00", sleep_time="22:00"):
    """Generates conflict-free morning, afternoon, and evening instillation timelines."""
    alerts, bak_load = audit_safety_and_preservatives(selected_regimen, patient_conditions)

    clusters = {"Morning": [], "Afternoon": [], "Evening / Bedtime": []}

    for item in selected_regimen:
        drug = item["drug"]
        freq = item["daily_doses"]
        window = drug["optimal_circadian_window"]

        if freq == 1:
            if window == "morning":
                clusters["Morning"].append(drug)
            else:
                clusters["Evening / Bedtime"].append(drug)
        elif freq == 2:
            clusters["Morning"].append(drug)
            clusters["Evening / Bedtime"].append(drug)
        elif freq >= 3:
            clusters["Morning"].append(drug)
            clusters["Afternoon"].append(drug)
            clusters["Evening / Bedtime"].append(drug)

    wake_dt = datetime.strptime(wake_time, "%H:%M")
    sleep_dt = datetime.strptime(sleep_time, "%H:%M")
    if sleep_dt <= wake_dt:
        sleep_dt += timedelta(days=1)

    midpoint_dt = wake_dt + (sleep_dt - wake_dt) / 2
    evening_start_dt = sleep_dt - timedelta(minutes=45)

    anchor_times = {
        "Morning": wake_dt + timedelta(minutes=15),
        "Afternoon": midpoint_dt,
        "Evening / Bedtime": evening_start_dt
    }

    timelines = {}
    for period, drug_list in clusters.items():
        if not drug_list:
            continue

        sorted_drugs = sorted(drug_list, key=_sort_cluster_key)
        cursor = anchor_times[period]
        steps = []

        for idx, d in enumerate(sorted_drugs):
            wait_after = d["min_washout_minutes"] if idx < len(sorted_drugs) - 1 else 0
            steps.append({
                "Step": idx + 1,
                "Time": cursor.strftime("%I:%M %p"),
                "Medication": d["generic_name"],
                "Formulation": f"Tier {d['viscosity_tier']} ({d['formulation_type']})",
                "Prep": "Shake 15s" if d["shake_required"] else "Ready",
                "Punctal Occlusion": f"{d['punctal_occlusion_sec']} sec" if d["punctal_occlusion_sec"] > 0 else "None",
                "Washout Wait After": f"{wait_after} min" if wait_after > 0 else "Sequence Complete",
                "Clinical Note": d["special_instructions"]
            })
            cursor += timedelta(minutes=d["min_washout_minutes"])

        timelines[period] = steps

    return {
        "alerts": alerts,
        "daily_bak_load": bak_load,
        "timelines": timelines
    }
