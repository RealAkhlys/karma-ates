# 🔥 FLAME IN FREEFALL
### SI-Powered Fire Safety Decision Engine & 3D Microgravity Cabin Simulator

> **NASA Space Apps Challenge 2026** — *Flame in Freefall: SI-Powered Fire Safety Insights from Microgravity Combustion Data*

**Flame in Freefall** transforms fragmented microgravity combustion experiments from the **NASA Physical Sciences Informatics (PSI)** repository into an actionable, 3-second fire safety decision engine and an interactive **3D International Space Station (ISS) cabin fire simulator**.

---

## 🚀 Overview & The Problem
On Earth (`1g`), buoyancy drives hot gases upward—elongating flames, drawing fresh oxygen from below, and carrying smoke toward ceiling detectors. In microgravity (`0g`), buoyancy disappears:
* **Spherical & Cool Flames:** Flames become spherical, cooler, and nearly invisible to the naked eye.
* **Hidden "Cool Flame" Hazards:** Low-temperature chemical combustion can persist after visible flames extinguish ($T < 800\text{ K}$), silently accumulating toxic carbon monoxide (CO) and formaldehyde.
* **Exploration Atmosphere Risks:** Future Artemis lunar habitats (`56.5 kPa`, `34% O₂`) drastically lower material ignition thresholds compared to the ISS baseline (`101.3 kPa`, `21% O₂`).

Our platform harmonizes multi-phase NASA PSI datasets into SI units, pairs dimensionless fluid physics with Machine Learning, and presents insights through a dual-persona Mission Control Dashboard and a 3D ISS interior twin.

---

## 📂 Repository Structure

```text
flame-in-freefall/
│
├── app.py                                      # Main Streamlit Mission Control Dashboard (UI, ML, Physics, RAG, CSV Uploader)
├── fetch_psi_metadata.py                       # Automated NASA PSI Combustion Science metadata crawler
├── harmonize_psi_data.py                       # ETL pipeline: unit standardization (SI), geometry retention & Fire Risk Scoring
├── si_insights_engine.py                       # Standalone AI/ML & dimensionless physics engine (RF, Re/Da, Cool Flame, RAG)
│
├── iss_3d_sim.html                             # Three.js / WebGL 3D ISS Internal microgravity fire simulation
├── fbx_to_glb.py                               # Utility script to convert NASA's ISS_Internal.fbx into web-ready .glb
│
├── Flame_in_Freefall_NASA_Global_7_Slides.pptx # Official 7-slide English presentation for NASA Global Judging
├── Flame_in_Freefall_Local_Event_Sunum.pptx    # Turkish live-demo presentation deck for Local Event pitching
└── README.md                                   # Project documentation