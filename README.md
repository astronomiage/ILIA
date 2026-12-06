# ILIA — Interface for TESS Lightcurve Interactive Analysis

**ILIA** (Ver. 1.0) is an interactive desktop GUI application built with Python and PyQt5 for downloading, inspecting, detrending, and analyzing TESS (and Kepler/K2) photometric time-series data and Target Pixel Files (TPFs).

---

## Key Features

* **TESS & Light Curve Retrieval:** Download light curves and Target Pixel Files directly via Lightkurve or load local `.fits` and `.csv` datasets.
* **Interactive TPF Processing (`ilia_tpf`):** Inspect pixel-level apertures, customize aperture masks, extract light curves, and visualize background flux directly within the dedicated TPF module.
* **Interactive Plotting & Canvas Controls:** Zoom, pan, select regions, mask outliers, and rescale flux segments interactively on Matplotlib canvases.
* **Periodogram & Phase-Folding:** Run frequency analysis, period searches, and phase-folding workflows to study eclipsing binaries, pulsating stars, and exoplanet transits.
* **Data Export:** Export cleaned, normalized, and phase-folded light curves for downstream modeling (e.g., ELISa, PHOEBE).

---

## Repository Structure

| File | Description |
| :--- | :--- |
| `PyILIA_1.0.py` | Main application entry point and primary dashboard logic. |
| `ILIA_funcs.py` | Core scientific processing, detrending, and numerical analysis functions. |
| `ilia_tpf.py` | Target Pixel File (TPF) processing window and aperture extraction logic. |
| `ilia_tpf_plots.py` | Matplotlib plotting routines for TPF heatmaps and extracted fluxes. |
| `ilia_tpf_workers.py` | Background worker threads for non-blocking TPF downloads and processing. |
| `ilia_gui.ui` / `ilia_gui_ui.py` | Qt Designer layout and compiled UI for the main window. |
| `ilia_tpf_gui.ui` / `ilia_tpf_gui_ui.py` | Qt Designer layout and compiled UI for the TPF processing window. |
| `ILIA_User_Manual.txt` | Complete step-by-step documentation, keyboard/mouse shortcuts, and workflows. |

---

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com
cd ILIA
```

### 2. Install Dependencies
Ensure you have **Python 3.9+** installed, then install the required scientific and GUI libraries:

```bash
pip install PyQt5 numpy pandas scipy matplotlib astropy lightkurve transitleastsquares
```

---

## Usage

Launch the main interface from the repository directory:

```bash
python PyILIA_1.0.py
```

For detailed instructions on GUI tabs, mouse/keyboard canvas commands, CSV formatting, and troubleshooting, refer to **`ILIA_User_Manual.txt`** included in this repository.

---

## License & Citation

If you use **ILIA** in your research or publications, please cite or link back to this repository:  
`https://github.com`
