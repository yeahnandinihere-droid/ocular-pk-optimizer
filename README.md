# OculoKine — Ocular Pharmacokinetics & Multi-Drop Regimen Optimizer

A deterministic clinical decision-support and regimen-scheduling engine designed to maximize topical ophthalmic drug bioavailability and prevent real-world instillation errors.

## The Clinical Problem
The human conjunctival sac holds only ~7–10 µL of tear fluid, whereas commercial eye droppers dispense 30–50 µL. When patients instill multiple ophthalmic medications back-to-back without proper spacing or viscosity ordering:
* **Pre-Corneal Washout:** Up to 50–80% of the first medication is flushed out before crossing the cornea, leading to apparent treatment failure (e.g., uncontrolled intraocular pressure).
* **Formulation Interference:** Applying viscous gels or ointments before aqueous solutions creates a physical barrier that blocks corneal drug absorption.
* **Systemic Toxicity:** Rapid nasolacrimal drainage bypasses hepatic first-pass metabolism, exposing patients to systemic side effects (e.g., topical beta-blocker-induced bradycardia or bronchospasm).
* **Cumulative Preservative Load:** Overlapping benzalkonium chloride (BAK) drops accelerate corneal epithelial toxicity and ocular surface disease.

## Core Deterministic Features
* **Viscosity-Tier Sequencing:** Automatically orders multi-drop regimens from lowest to highest viscosity (`Aqueous Solution → Suspension → Emulsion → In-Situ Gel → Ointment`) with reflex-tearing tie-breakers for acidic drops.
* **Washout & Punctal Occlusion Timers:** Enforces drug-specific pre-corneal clearance intervals (5–15+ minutes) and nasolacrimal occlusion countdowns (60–120 seconds).
* **Circadian Chronotherapy Alignment:** Maps prostaglandin analogs, beta-blockers, and low-dose atropine to optimal ocular physiological windows.
* **Safety & Preservative Auditor:** Calculates cumulative daily BAK exposure and cross-checks systemic contraindications and oral drug interactions.
* **Post-Op Taper Automation:** Dynamically adjusts weekly step-down schedules for post-cataract and post-surgical corticosteroid/antibiotic protocols.
