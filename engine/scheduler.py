import json
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_drug_database(filepath=None):
    target = Path(filepath) if filepath else BASE_DIR / "data" / "ophthalmic_drugs.json"
    with open(target, "r", encoding="utf-8") as f:
        return {drug["drug_id"]: drug for drug in json.load(f)}


def audit_safety_and_preservatives(selected_regimen, patient_conditions):
    """Checks systemic contraindications, active-ingredient overlaps across combos, and cumulative BAK load."""
    alerts = []
    seen_ingredients = {}
    seen_classes = {}
    daily_bak_load = 0.0

    for item in selected_regimen:
        drug = item["drug"]
        freq = item["daily_doses"]

        # 1. Active-ingredient overlap check (catches combo vs. monotherapy duplication)
        for ing in drug.get("active_ingredients", []):
            if ing in seen_ingredients and ing != "carbomer_gel":
                alerts.append({
                    "severity": "CRITICAL",
                    "title": f"Duplicate Active Ingredient ({ing.title()})",
                    "detail": f"{seen_ingredients[ing]} and {drug['generic_name']} both contain {ing.title()}. Risk of overdose and systemic toxicity."
                })
            seen_ingredients[ing] = drug["generic_name"]

        # 2. Therapeutic class overlap check
        t_class = drug["therapeutic_class"]
        if t_class in seen_classes and t_class not in [
            "Aqueous Lubricant",
            "High-Viscosity Lubricant",
            "Fixed-Dose Glaucoma Combination",
        ]:
            alerts.append({
                "severity": "HIGH",
                "title": f"Duplicate Therapeutic Class ({t_class})",
                "detail": f"{seen_classes[t_class]} and {drug['generic_name']} share the same pharmacological class."
            })
        seen_classes[t_class] = drug["generic_name"]

        # 3. Systemic & oral interaction check
        conflicts = set(drug["systemic_contraindications"]).intersection(set(patient_conditions))
        if conflicts:
            alerts.append({
                "severity": "CRITICAL",
                "title": f"Contraindication: {drug['generic_name']}",
                "detail": f"Conflicts with patient condition/medication: {', '.join(sorted(conflicts))}."
            })

        # 4. Cumulative BAK preservative toxicity calculation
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
    """Generates conflict-free instillation timelines across up to 4 daily dosing windows."""
    alerts, bak_load = audit_safety_and_preservatives(selected_regimen, patient_conditions)

    clusters = {
        "Morning": [],
        "Midday": [],
        "Afternoon": [],
        "Evening / Bedtime": [],
    }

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
        elif freq == 3:
            clusters["Morning"].append(drug)
            clusters["Afternoon"].append(drug)
            clusters["Evening / Bedtime"].append(drug)
        elif freq >= 4:
            clusters["Morning"].append(drug)
            clusters["Midday"].append(drug)
            clusters["Afternoon"].append(drug)
            clusters["Evening / Bedtime"].append(drug)

    wake_dt = datetime.strptime(wake_time, "%H:%M")
    sleep_dt = datetime.strptime(sleep_time, "%H:%M")
    if sleep_dt <= wake_dt:
        sleep_dt += timedelta(days=1)

    total_span = sleep_dt - wake_dt
    anchor_times = {
        "Morning": wake_dt + timedelta(minutes=15),
        "Midday": wake_dt + total_span * 0.35,
        "Afternoon": wake_dt + total_span * 0.68,
        "Evening / Bedtime": sleep_dt - timedelta(minutes=45),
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
                "OcclusionSec": d["punctal_occlusion_sec"],
                "WashoutMin": wait_after,
                "Washout Wait After": f"{wait_after} min" if wait_after > 0 else "Sequence Complete",
                "Clinical Note": d["special_instructions"],
            })
            cursor += timedelta(minutes=d["min_washout_minutes"])

        timelines[period] = steps

    return {
        "alerts": alerts,
        "daily_bak_load": bak_load,
        "timelines": timelines,
    }


def build_postop_taper_plan(
    base_regimen,
    taper_drug,
    patient_conditions,
    weekly_doses=(4, 3, 2, 1),
    wake_time="07:00",
    sleep_time="22:00",
):
    """Generates week-by-week schedules and BAK metrics across a corticosteroid taper."""
    weekly_plan = []
    for week_idx, doses in enumerate(weekly_doses, start=1):
        combined = [item for item in base_regimen if item["drug"]["drug_id"] != taper_drug["drug_id"]]
        combined.append({"drug": taper_drug, "daily_doses": doses})
        sched = build_optimized_schedule(combined, patient_conditions, wake_time=wake_time, sleep_time=sleep_time)
        weekly_plan.append({
            "week": week_idx,
            "taper_doses": doses,
            "daily_bak_load": sched["daily_bak_load"],
            "alerts": sched["alerts"],
            "timelines": sched["timelines"],
        })
    return weekly_plan


def format_printable_regimen_card(patient_label, result, taper_summary=None):
    """Formats a clean, high-contrast patient instruction sheet for clinic handover or offline printing."""
    lines = [
        "====================================================================",
        "  OCULOKINE — PERSONALIZED OPHTHALMIC INSTILLATION SCHEDULE",
        f"  Patient / Profile: {patient_label or 'Standard Outpatient Regimen'}",
        f"  Daily BAK Preservative Load: {result['daily_bak_load']:.3f}%",
        "====================================================================",
        "",
    ]

    if result["alerts"]:
        lines.append("[!] CLINICAL & SAFETY ALERTS:")
        for a in result["alerts"]:
            lines.append(f"  - [{a['severity']}] {a['title']}: {a['detail']}")
        lines.append("")

    for period, steps in result["timelines"].items():
        lines.append(f"--- {period.upper()} ---")
        for s in steps:
            lines.append(
                f"  [ ] Step {s['Step']} @ {s['Time']} | {s['Medication']} ({s['Formulation']})"
            )
            lines.append(
                f"      Prep: {s['Prep']} | Punctal Occlusion: {s['Punctal Occlusion']} | Wait After: {s['Washout Wait After']}"
            )
            lines.append(f"      Note: {s['Clinical Note']}")
        lines.append("")

    if taper_summary:
        lines.append("--- POST-OP CORTICOSTEROID TAPER PROTOCOL ---")
        for w in taper_summary:
            lines.append(
                f"  Week {w['week']}: {w['taper_doses']}x/day (Cumulative Daily BAK: {w['daily_bak_load']:.3f}%)"
            )
        lines.append("")

    lines.extend([
        "GENERAL INSTILLATION RULES:",
        "  1. Wash hands thoroughly before touching any bottle tip.",
        "  2. Never touch the dropper tip to eyelashes, eyelids, or fingers.",
        "  3. Close eyes gently and press the inner corner (nasolacrimal duct) for the full occlusion time.",
        "  4. Always instill thin watery drops BEFORE suspensions, gels, or ointments.",
    ])
    return "\n".join(lines)
