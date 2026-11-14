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

```

---

## 🧠 Core Features & Architecture

### 1. NASA PSI Data Harmonization (`fetch_psi_metadata.py` & `harmonize_psi_data.py`)

* Unifies solid (`BASS`, `BASS-II`, `SAFFIRE-I/II/III`, `SOFIE`), liquid droplet (`FLEX`, `FLEX-2`), and gaseous (`ACME-BRE`, `SPICE`) datasets.
* Converts disparate lab units (`mm/s`, `atm`, `O₂ mole fractions`, `°C`) into standardized **SI / engineering units** (`cm/s`, `kPa`, `% O₂`, `Kelvin`).
* Preserves critical physical geometry (`sample thickness in mm`, `concurrent vs. opposed airflow direction`, and `sensor uncertainty bounds`) and computes a **1–10 Fire Risk Score**.

### 2. SI-Powered Insights Engine (`si_insights_engine.py`)

* **Physics-Informed ML (Random Forest):** Predicts burn-continuation probability (`%`) for untested planetary atmospheres (e.g., Mars habitats) based on $O_2$, pressure, airflow, thickness, and flow vector.
* **Dimensionless Scaling ($Re$ & $Da$):** Computes **Reynolds** and **Damköhler** numbers in real time to extrapolate small-scale ISS sample tests to full-scale spacecraft modules.
* **Cool Flame Anomaly Radar:** Flags experiments where visible flames extinguish while fuel droplet evaporation continues.
* **Citation-Backed RAG Assistant:** Answers crew and designer queries with zero hallucination by binding every recommendation to verified NASA PSI experiment IDs (e.g., `[PSI-26-01]`, `[PSI-117-04]`).

### 3. Dual-Persona Mission Control Dashboard (`app.py`)

* **👨‍🚀 Astronaut / Operations Mode:** Strips away equations during high-stress emergencies and displays color-coded suppression actions (*e.g., "Do not shut off fans for thick PMMA; deploy CO₂ mist"*).
* **🔬 Researcher / Engineer Mode:** Exposes dimensionless numbers ($Re, Da$), thermocouple uncertainty error bars, and time-series drill-down curves.
* **Live "What-If" Cabin Simulator & CSV Uploader:** Interactive sliders move a *"You Are Here"* marker across the flammability regime map, while users can upload new NASA PSI `.csv` files for instant retraining and report export.

### 4. 3D ISS Internal Fire Simulation (`iss_3d_sim.html`)

* Built with **Three.js & WebGL** to load NASA's official **ISS Internal** 3D model (`.glb`).
* Simulates an avionics rack ignition inside the station corridor with **0g vs. 1g** gravity toggling, ventilation airflow control (`0–25 cm/s`), blue **Cool Flame** transition below `2 cm/s`, and **CO₂ suppression** particle physics.

---

## 🛠️ Installation & Quick Start

### Prerequisites

* Python 3.9+
* Modern web browser (Chrome, Edge, or Firefox with WebGL enabled)

### 1. Install Dependencies

```bash
pip install streamlit pandas numpy plotly scikit-learn requests openpyxl

```

*(Optional — only needed if converting NASA's `.fbx` 3D model locally via Python):*

```bash
pip install aspose-3d

```

### 2. Run the Data Pipeline (Optional / For New Raw CSVs)

Place raw NASA PSI `.csv` or `.xlsx` files inside `./raw_psi_data/` and run:

```bash
python fetch_psi_metadata.py
python harmonize_psi_data.py

```

This generates `master_combustion_dataset.csv`. *(Note: `app.py` also includes pre-loaded reference experiments so it runs out-of-the-box without external files.)*

### 3. Launch the Mission Control Dashboard

```bash
streamlit run app.py

```

Open the local URL displayed in your terminal (typically `http://localhost:8501`).

### 4. Launch the 3D ISS Fire Simulation

1. Download the official **International Space Station (ISS) Internal** 3D model from [NASA 3D Resources](https://science.nasa.gov/3d-resources/international-space-station-iss-e-internal).
2. Convert `.fbx` to `.glb` using `python fbx_to_glb.py` (or Blender / an online FBX-to-GLB converter).
3. Double-click `iss_3d_sim.html` to open it in your browser and click **"📂 NASA ISS_Internal.glb Dosyasını Seç"** to load the station interior.

---

## 📊 NASA PSI Data Sources Referenced

* **SAFFIRE-I, II, III** (`PSI-98`, `PSI-99`, `PSI-100`) — Spacecraft Fire Safety Experiments
* **BASS & BASS-II** (`PSI-25`, `PSI-26`) — Burning and Suppression of Solids
* **SOFIE** — Solid Fuel Ignition and Extinction
* **FLEX & FLEX-2** (`PSI-69`, `PSI-117`) — Flame Extinguishment Experiment (Droplets & Cool Flames)
* **ACME-BRE** (`PSI-10`) — Advanced Combustion via Microgravity Experiments
* **SPICE** (`PSI-60`, `PSI-107`) — Smoke Point in Coflow Experiment
* **SAME / SAME-R** — Smoke Aerosol Measurement Experiment

---

## 📜 License

Developed for **NASA Space Apps Challenge 2026**. Open-source under the MIT License.