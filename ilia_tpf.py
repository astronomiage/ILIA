"""
# ==============================================================================
# MODULE:          ilia_tpf.py
# PROJECT:         ILIA - Interface for Lightcurve Interactive Analysis
# AUTHOR:          Teimuraz Kvernadze
# PURPOSE:         Interactive TESS Target Pixel File (TPF) & TESScut cutout
#                  processing window with synchronized pixel heatmap (left),
#                  mini-LC matrix (right), cadence scrubbing, aperture mask
#                  selection, and lightcurve extraction.
# ==============================================================================
"""
import os
import numpy as np
import pandas as pd
import lightkurve as lk
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QMainWindow, QVBoxLayout, QFileDialog, QMessageBox
)

from ilia_tpf_gui_ui import Ui_tpf_proc
from ilia_tpf_workers import (
    TESSCutSearchWorker, TESSCutDownloadWorker, CatalogOverlayWorker
)
from ilia_tpf_plots import (
    ZoomLCDialog, get_image_norm, plot_orientation_arrows,
    draw_catalog_stars_on_ax, compute_systematic_reduction, render_pixel_lc_matrix
)


class TPFWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_dashboard = parent
        self.ui = Ui_tpf_proc()
        self.ui.setupUi(self)

        # Lightkurve & TPF state
        self.search_result = None
        self.sorted_search_items = []
        self.tpf = None
        self.time = np.array([])
        self.flux_cube = None
        self.flux_err_cube = None
        self.default_mask = None
        self.aperture_mask = None      # Left-click = Cyan (#00e5ff)
        self.background_mask = None    # Right-click = Red (#ff3b30)
        self.median_image = None
        self.tic_id = ""
        self.sector = ""
        self.last_save_dir = ""

        # Catalog overlay cache
        self.catalog_df = None
        self.catalog_source = ""
        self.catalog_artists = []

        # Frame scrubbing & transit-window state
        self.current_frame = 0
        self.frame_vline = None
        self.dt_window = 1.5

        # Extracted LC arrays
        self.lc_time = np.array([])
        self.lc_flux = np.array([])
        self.lc_flux_err = np.array([])

        # Artist tracking
        self.im_artist = None
        self.cbar_artist = None
        self.image_patches = {}
        self.ax_to_pixel = {}
        self.pixel_to_ax = {}
        self.matrix_plotted = False

        # Status bar blink timer
        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._on_status_blink_tick)
        self._blink_ticks_left = 0
        self._blink_highlight = False


        # Top-Left Canvas: wTPF_Image + Navigator Toolbar
        self.fig_image = Figure(figsize=(5, 5), constrained_layout=True)
        self.canvas_image = FigureCanvas(self.fig_image)
        self.ax_image = self.fig_image.add_subplot(111)
        self.toolbar_image = NavigationToolbar(self.canvas_image, self.ui.wTPF_Image)
        layout_image = QVBoxLayout(self.ui.wTPF_Image)
        layout_image.setContentsMargins(0, 0, 0, 0)
        layout_image.setSpacing(2)
        layout_image.addWidget(self.canvas_image)
        layout_image.addWidget(self.toolbar_image)
        self.canvas_image.mpl_connect("button_press_event", self.on_image_clicked)

        # Top-Right Canvas: wTPF_Matrix (on-demand via bttnPlotPixelLC)
        self.fig_matrix = Figure(figsize=(5, 5))
        self.fig_matrix.subplots_adjust(left=0.05, right=0.98, top=0.92, bottom=0.06, wspace=0.0, hspace=0.0)
        self.canvas_matrix = FigureCanvas(self.fig_matrix)
        layout_matrix = QVBoxLayout(self.ui.wTPF_Matrix)
        layout_matrix.setContentsMargins(0, 0, 0, 0)
        layout_matrix.addWidget(self.canvas_matrix)
        self.canvas_matrix.mpl_connect("button_press_event", self.on_matrix_clicked)
        self._show_matrix_placeholder()

        # Middle Canvas: wLC + Navigator Toolbar
        self.fig_lc = Figure(figsize=(10, 2.5), constrained_layout=True)
        self.canvas_lc = FigureCanvas(self.fig_lc)
        self.ax_lc = self.fig_lc.add_subplot(111)
        self.toolbar_lc = NavigationToolbar(self.canvas_lc, self.ui.wLC)
        layout_lc = QVBoxLayout(self.ui.wLC)
        layout_lc.setContentsMargins(0, 0, 0, 0)
        layout_lc.setSpacing(2)
        layout_lc.addWidget(self.canvas_lc)
        layout_lc.addWidget(self.toolbar_lc)

        # Connect Controls
        self.ui.sliderFrame.setEnabled(False)
        self.ui.sliderFrame.valueChanged.connect(self.on_frame_slider_changed)
        self.ui.bttnMedianFrame.toggled.connect(self.on_median_toggled)

        self.ui.bttnSearchTESSCut.clicked.connect(self.search_tesscut)
        self.ui.leTICName.returnPressed.connect(self.search_tesscut)
        self.ui.bttnDownloadTPF.clicked.connect(self.download_tesscut)
        self.ui.bttnLoadTPFFile.clicked.connect(self.load_tpf_dialog)

        self.ui.bttnPipelineMask.clicked.connect(self.apply_threshold_mask)
        if hasattr(self.ui, "bttnCenterMask"):
            self.ui.bttnCenterMask.clicked.connect(self.apply_center_pixel_mask)
        self.ui.bttnClearMask.clicked.connect(self.clear_mask)
        self.ui.cmbFrameSize.currentTextChanged.connect(self.on_frame_size_changed)
        self.ui.cmbContrast.currentTextChanged.connect(self.draw_image)
        if hasattr(self.ui, "bttnGaiaOverlay"):
            self.ui.bttnGaiaOverlay.setCheckable(True)
            self.ui.bttnGaiaOverlay.toggled.connect(self.on_gaia_overlay_toggled)
        self.ui.bttnPlotPixelLC.clicked.connect(self.draw_matrix)
        self.ui.bttnZoomLC.clicked.connect(self.open_zoom_lc)
        self.ui.bttnSaveFinalLC.clicked.connect(self.save_final_lc)
        self.ui.bttnSendToMain.clicked.connect(self.send_lc_to_main)

    def flash_status_message(self, text: str, duration_ms: int = 0, blinks: int = 12, color: str = "#ffd60a"):
        """Show a status bar message and blink its highlight color `blinks` times."""
        self._blink_timer.stop()
        self._blink_color = color
        self._blink_ticks_left = blinks * 2
        self._blink_highlight = True

        self.statusBar().showMessage(text, duration_ms)
        self.statusBar().setStyleSheet(
            f"QStatusBar {{ background-color: {color}; color: #111111; font-weight: bold; }}"
        )
        self._blink_timer.start(260)

    def _on_status_blink_tick(self):
        self._blink_ticks_left -= 1
        if self._blink_ticks_left <= 0:
            self._blink_timer.stop()
            self.statusBar().setStyleSheet("")
            return

        self._blink_highlight = not self._blink_highlight
        if self._blink_highlight:
            self.statusBar().setStyleSheet(
                f"QStatusBar {{ background-color: {self._blink_color}; color: #111111; font-weight: bold; }}"
            )
        else:
            self.statusBar().setStyleSheet("")

    def _show_matrix_placeholder(self):
        self.fig_matrix.clear()
        self.ax_to_pixel.clear()
        self.pixel_to_ax.clear()
        self.matrix_plotted = False
        ax = self.fig_matrix.add_subplot(111)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.text(
            0.5, 0.5,
            "Click 'Plot Pixel LC' to render\npixel-level lightcurves around T0",
            ha="center", va="center", fontsize=11, color="#555555",
            transform=ax.transAxes
        )
        self.canvas_matrix.draw_idle()

    def set_tic_target(self, tic_number: str, auto_search: bool = True):
        clean_tic = str(tic_number).strip()
        if not clean_tic:
            return
        formatted = f"TIC {clean_tic}" if clean_tic.isdigit() else clean_tic
        self.ui.leTICName.setText(formatted)
        if auto_search:
            self.search_tesscut()

    def _normalize_tic_query(self, raw_text: str) -> str:
        txt = raw_text.strip()
        return f"TIC {txt}" if txt.isdigit() else txt

    def search_tesscut(self):
        tic_name = self._normalize_tic_query(self.ui.leTICName.text())
        if not tic_name:
            QMessageBox.warning(self, "Missing Target", "Enter a TIC ID or target name (e.g., TIC 25155310).")
            return

        self.ui.bttnSearchTESSCut.setEnabled(False)
        self.ui.cmbSector.clear()
        self.flash_status_message(f"Searching MAST TESScut for {tic_name}...")
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        self.search_worker = TESSCutSearchWorker(tic_name)
        self.search_worker.finished_search.connect(self._on_search_finished)
        self.search_worker.error_occurred.connect(self._on_worker_error)
        self.search_worker.start()

    def _on_search_finished(self, search_res, tic_name):
        QGuiApplication.restoreOverrideCursor()
        self.ui.bttnSearchTESSCut.setEnabled(True)

        if search_res is None or len(search_res) == 0:
            self.search_result = None
            self.statusBar().showMessage(f"No TESScut sectors found for {tic_name}.", 5000)
            QMessageBox.information(self, "No Results", f"No TESScut cutouts found for {tic_name}.")
            return

        indexed_sectors = []
        for idx, row in enumerate(search_res):
            mission_str = str(row.mission) if hasattr(row, "mission") else f"Sector {idx + 1}"
            digits = "".join(ch for ch in mission_str if ch.isdigit())
            sec_num = int(digits) if digits else (idx + 1)
            indexed_sectors.append((sec_num, idx, mission_str))

        indexed_sectors.sort(key=lambda item: item)
        self.search_result = search_res
        self.sorted_search_items = []
        self.ui.cmbSector.clear()
        for sec_num, orig_idx, _ in indexed_sectors:
            self.sorted_search_items.append(search_res[orig_idx])
            self.ui.cmbSector.addItem(f"Sector {sec_num}")

        self.flash_status_message(f"Found {len(self.sorted_search_items)} TESScut sector(s) for {tic_name}.", 5000)

    def download_tesscut(self):
        if not self.sorted_search_items:
            QMessageBox.warning(self, "No Search Result", "Search for a TIC target first.")
            return

        idx = self.ui.cmbSector.currentIndex()
        if idx < 0 or idx >= len(self.sorted_search_items):
            return

        size_txt = self.ui.cmbFrameSize.currentText()
        if size_txt == "Full":
            cutout_size = 11
        else:
            dim_str, _ = size_txt.split("x")
            cutout_size = int(dim_str)

        selected_label = self.ui.cmbSector.currentText()
        self.ui.bttnDownloadTPF.setEnabled(False)
        self.statusBar().showMessage(f"Downloading {selected_label} ({cutout_size}x{cutout_size}) TESScut cutout...")
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        self.dl_worker = TESSCutDownloadWorker(self.sorted_search_items[idx], cutout_size)
        self.dl_worker.finished_download.connect(self._on_tpf_loaded)
        self.dl_worker.error_occurred.connect(self._on_worker_error)
        self.dl_worker.start()

    def load_tpf_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Open TESS Target Pixel File", "", "FITS Files (*.fits *.fit);;All Files (*)"
        )
        if not file_path:
            return

        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            tpf = lk.read(file_path)
            self._on_tpf_loaded(tpf)
        except Exception as e:
            self._on_worker_error(str(e))

    def _on_worker_error(self, err_msg: str):
        QGuiApplication.restoreOverrideCursor()
        self.ui.bttnSearchTESSCut.setEnabled(True)
        self.ui.bttnDownloadTPF.setEnabled(True)
        if hasattr(self.ui, "bttnGaiaOverlay"):
            self.ui.bttnGaiaOverlay.setEnabled(True)
        self.statusBar().clearMessage()
        QMessageBox.critical(self, "TESScut / TPF Error", err_msg)

    def _on_tpf_loaded(self, tpf):
        QGuiApplication.restoreOverrideCursor()
        self.ui.bttnDownloadTPF.setEnabled(True)
        self.tpf = tpf

        self.catalog_df = None
        self.catalog_source = ""
        self.catalog_artists = []
        self.target_mag_label = ""

        valid = np.isfinite(tpf.time.value) & (tpf.quality == 0)
        self.time = np.asarray(tpf.time.value[valid], dtype=float)
        self.flux_cube = np.asarray(tpf.flux.value[valid], dtype=float)
        self.flux_err_cube = (
            np.asarray(tpf.flux_err.value[valid], dtype=float)
            if tpf.flux_err is not None else np.zeros_like(self.flux_cube)
        )

        ny, nx = self.flux_cube.shape[1:]

        # Keep threshold/pipeline mask available for the "Threshold Mask" button
        if tpf.pipeline_mask is not None and np.any(tpf.pipeline_mask):
            self.default_mask = np.asarray(tpf.pipeline_mask, dtype=bool)
        else:
            self.default_mask = np.asarray(tpf.create_threshold_mask(threshold=3), dtype=bool)
            if not np.any(self.default_mask):
                self.default_mask[ny // 2, nx // 2] = True

        # Set initial active aperture mask to the central 1 pixel
        self.aperture_mask = np.zeros((ny, nx), dtype=bool)
        self.aperture_mask[ny // 2, nx // 2] = True
        self.background_mask = np.zeros((ny, nx), dtype=bool)
        self.median_image = np.nanmedian(self.flux_cube, axis=0)


        raw_tid = str(getattr(tpf, "targetid", self.ui.leTICName.text()))
        self.tic_id = raw_tid.replace("TIC", "").strip()

        self.sector = str(getattr(tpf, "sector", ""))
        self.setWindowTitle(f"ILIA - TPF Processing | TIC {self.tic_id} (Sector {self.sector})")

        n_frames = len(self.time)
        if n_frames > 0:
            t_start = float(self.time.item(0))
            t_end = float(self.time.item(-1))
            t_quarter = t_start + 0.25 * (t_end - t_start)
            self.current_frame = int(np.argmin(np.abs(self.time - t_quarter)))
        else:
            self.current_frame = 0

        self.ui.sliderFrame.blockSignals(True)
        self.ui.sliderFrame.setMinimum(0)
        self.ui.sliderFrame.setMaximum(max(0, n_frames - 1))
        self.ui.sliderFrame.setValue(self.current_frame)
        self.ui.sliderFrame.setEnabled(n_frames > 0)
        self.ui.sliderFrame.blockSignals(False)
        self._update_frame_label()

        ny, nx = self.flux_cube.shape[1:]
        self.flash_status_message(
            f"Loaded TIC {self.tic_id} Sector {self.sector} ({ny}x{nx} pixels, {n_frames} frames).", 5000
        )

        self.draw_image()
        if hasattr(self.ui, "bttnGaiaOverlay") and self.ui.bttnGaiaOverlay.isChecked():
            self.on_gaia_overlay_toggled(True)

        self._show_matrix_placeholder()
        self.extract_and_plot_lc()

    def on_gaia_overlay_toggled(self, checked: bool):
        if self.flux_cube is None or self.tpf is None:
            if checked and hasattr(self.ui, "bttnGaiaOverlay"):
                self.ui.bttnGaiaOverlay.setChecked(False)
            return

        if not checked:
            for art in self.catalog_artists:
                try:
                    art.remove()
                except Exception:
                    pass
            self.catalog_artists.clear()
            self.canvas_image.draw_idle()
            return

        if self.catalog_df is not None:
            self._apply_catalog_overlay()
            self.canvas_image.draw_idle()
            return

        ny, nx = self.flux_cube.shape[1:]
        try:
            sky_center = self.tpf.wcs.pixel_to_world(nx / 2.0, ny / 2.0)
            ra_deg = float(sky_center.ra.deg)
            dec_deg = float(sky_center.dec.deg)
        except Exception:
            ra_deg = float(getattr(self.tpf, "ra", np.nan))
            dec_deg = float(getattr(self.tpf, "dec", np.nan))

        if not (np.isfinite(ra_deg) and np.isfinite(dec_deg)):
            QMessageBox.warning(self, "WCS Unavailable", "Cannot determine sky coordinates (RA/Dec) from this TPF.")
            self.ui.bttnGaiaOverlay.setChecked(False)
            return

        radius_arcsec = 0.5 * np.hypot(nx, ny) * 21.5 + 15.0
        self.ui.bttnGaiaOverlay.setEnabled(False)
        self.statusBar().showMessage("Querying Gaia DR3 / GSC stars in TPF field...")
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        self.cat_worker = CatalogOverlayWorker(ra_deg, dec_deg, radius_arcsec, mag_limit=18.0)
        self.cat_worker.finished_catalog.connect(self._on_catalog_loaded)
        self.cat_worker.error_occurred.connect(self._on_worker_error)
        self.cat_worker.start()

    def _on_catalog_loaded(self, df: pd.DataFrame, source_name: str):
        QGuiApplication.restoreOverrideCursor()
        if hasattr(self.ui, "bttnGaiaOverlay"):
            self.ui.bttnGaiaOverlay.setEnabled(True)

        self.catalog_df = df
        self.catalog_source = source_name
        self.statusBar().showMessage(f"Overlaid {len(df)} stars from {source_name}.", 5000)

        if hasattr(self.ui, "bttnGaiaOverlay") and self.ui.bttnGaiaOverlay.isChecked():
            self._apply_catalog_overlay()
            self.canvas_image.draw_idle()

    def _apply_catalog_overlay(self):
        for art in self.catalog_artists:
            try:
                art.remove()
            except Exception:
                pass
        self.catalog_artists, self.target_mag_label = draw_catalog_stars_on_ax(
            self.ax_image, self.tpf, self.catalog_df, self._get_crop_bounds(), self.tic_id)


    def _update_frame_label(self):
        n_frames = len(self.time)
        if n_frames == 0:
            self.ui.lblFrameInfo.setText("Frame: 0 / 0")
            return
        t_val = float(self.time.item(self.current_frame))
        mode_tag = "Median" if self.ui.bttnMedianFrame.isChecked() else "Single"
        self.ui.lblFrameInfo.setText(
            f"Frame: {self.current_frame + 1} / {n_frames} | BTJD {t_val:.4f} ({mode_tag})"
        )

    def on_median_toggled(self, checked: bool):
        self.ui.bttnMedianFrame.setText("Median Image" if checked else "Frame Image")
        self._update_frame_label()
        self._update_image_data_only()

    def on_frame_slider_changed(self, frame_idx: int):
        if self.flux_cube is None or frame_idx < 0 or frame_idx >= len(self.time):
            return
        self.current_frame = frame_idx

        if self.ui.bttnMedianFrame.isChecked():
            self.ui.bttnMedianFrame.blockSignals(True)
            self.ui.bttnMedianFrame.setChecked(False)
            self.ui.bttnMedianFrame.setText("Frame Image")
            self.ui.bttnMedianFrame.blockSignals(False)

        self._update_frame_label()
        self._update_image_data_only()
        self._update_lc_frame_marker()

    def on_frame_size_changed(self):
        if self.flux_cube is None:
            return
        self.draw_image()
        if self.matrix_plotted:
            self.draw_matrix()

    def _get_crop_bounds(self):
        ny, nx = self.flux_cube.shape[1:]
        size_txt = self.ui.cmbFrameSize.currentText()
        if size_txt == "Full":
            return 0, ny, 0, nx

        dim_str, _ = size_txt.split("x")
        dim = min(int(dim_str), ny, nx)
        cy, cx = ny // 2, nx // 2
        half = dim // 2
        r0 = max(0, cy - half)
        r1 = min(ny, r0 + dim)
        c0 = max(0, cx - half)
        c1 = min(nx, c0 + dim)
        return r0, r1, c0, c1
    def _get_display_image(self):
        if self.ui.bttnMedianFrame.isChecked() or self.flux_cube is None:
            return self.median_image
        return self.flux_cube[self.current_frame]

    def _get_pixel_style(self, r: int, c: int, default_edge=(1, 1, 1, 0.15)):
        if self.aperture_mask is not None and self.aperture_mask[r, c]:
            return "#00e5ff", 2.0, 4
        if self.background_mask is not None and self.background_mask[r, c]:
            return "#ff3b30", 2.0, 4
        return default_edge, 0.4, 2

    def draw_image(self):
        if self.flux_cube is None:
            return

        if self.cbar_artist is not None:
            try:
                self.cbar_artist.remove()
            except Exception:
                pass
            self.cbar_artist = None

        self.ax_image.clear()
        self.image_patches.clear()
        self.catalog_artists.clear()

        r0, r1, c0, c1 = self._get_crop_bounds()
        img = self._get_display_image()
        sub_img = img[r0:r1, c0:c1]
        norm = get_image_norm(sub_img, self.ui.cmbContrast.currentText())

        col_offset = getattr(self.tpf, "column", 0)
        row_offset = getattr(self.tpf, "row", 0)
        extent = [
            col_offset + c0 - 0.5,
            col_offset + c1 - 0.5,
            row_offset + r0 - 0.5,
            row_offset + r1 - 0.5
        ]

        self.im_artist = self.ax_image.imshow(
            sub_img, origin="lower", cmap="viridis", norm=norm, extent=extent, aspect="equal"
        )
        self.cbar_artist = self.fig_image.colorbar(self.im_artist, ax=self.ax_image, pad=0.02, fraction=0.046)
        self.cbar_artist.set_label("Flux (e-/s)", fontsize=9)

        for r in range(r0, r1):
            for c in range(c0, c1):
                edge, lw, zo = self._get_pixel_style(r, c)
                rect = Rectangle(
                    (col_offset + c - 0.5, row_offset + r - 0.5), 1.0, 1.0,
                    fill=False, edgecolor=edge, linewidth=lw, zorder=zo
                )
                self.ax_image.add_patch(rect)
                self.image_patches[(r, c)] = rect

        plot_orientation_arrows(self.ax_image, self.tpf, r0, r1, c0, c1)

        if hasattr(self.ui, "bttnGaiaOverlay") and self.ui.bttnGaiaOverlay.isChecked() and self.catalog_df is not None:
            self._apply_catalog_overlay()

        self.ax_image.set_xlabel("Column (pixel)")
        self.ax_image.set_ylabel("Row (pixel)")
        mode_lbl = "Median Image" if self.ui.bttnMedianFrame.isChecked() else f"Frame {self.current_frame + 1}"
        self.ax_image.set_title(f"TIC {self.tic_id} (s{self.sector}) - {mode_lbl}", fontsize=10)
        self.canvas_image.draw_idle()

    def _update_image_data_only(self):
        if self.flux_cube is None or self.im_artist is None:
            return
        r0, r1, c0, c1 = self._get_crop_bounds()
        img = self._get_display_image()
        sub_img = img[r0:r1, c0:c1]
        self.im_artist.set_data(sub_img)
        self.im_artist.set_norm(get_image_norm(sub_img, self.ui.cmbContrast.currentText()))
        mode_lbl = "Median Image" if self.ui.bttnMedianFrame.isChecked() else f"Frame {self.current_frame + 1}"
        self.ax_image.set_title(f"TIC {self.tic_id} (s{self.sector}) - {mode_lbl}", fontsize=10)
        self.canvas_image.draw_idle()

    def draw_matrix(self):
        if self.flux_cube is None:
            return

        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QGuiApplication.processEvents()
        try:
            peak_t0 = float(self.time.item(self.current_frame))
            self.ax_to_pixel, self.pixel_to_ax = render_pixel_lc_matrix(
                self.fig_matrix, self.time, self.flux_cube,
                self.aperture_mask, self.background_mask,
                self._get_crop_bounds(), peak_t0, self.dt_window,
                self.tic_id, self._get_pixel_style
            )
            self.matrix_plotted = True
            self.canvas_matrix.draw_idle()
        finally:
            QGuiApplication.restoreOverrideCursor()

        
    def _inspect_nearest_catalog_star(self, x_click: float, y_click: float):
        """Show nearest overlaid star's ID, Tmag/Gmag, and separation in the status bar."""
        if (
            self.catalog_df is None or self.catalog_df.empty
            or not (hasattr(self.ui, "bttnGaiaOverlay") and self.ui.bttnGaiaOverlay.isChecked())
        ):
            return

        try:
            px_x, px_y = self.tpf.wcs.all_world2pix(
                self.catalog_df["ra"].values,
                self.catalog_df["dec"].values,
                0
            )
            col_offset = getattr(self.tpf, "column", 0)
            row_offset = getattr(self.tpf, "row", 0)
            cols = np.asarray(px_x) + col_offset
            rows = np.asarray(px_y) + row_offset

            pix_dists = np.hypot(cols - x_click, rows - y_click)
            nearest_idx = int(np.argmin(pix_dists))
            if pix_dists.item(nearest_idx) > 0.65:
                return

            star = self.catalog_df.iloc[nearest_idx]
            band = star["band"] if "band" in star else "T"
            tpf_ra = getattr(self.tpf, "ra", np.nan)
            tpf_dec = getattr(self.tpf, "dec", np.nan)

            if np.isfinite(tpf_ra) and np.isfinite(tpf_dec):
                sep_arcsec = np.hypot(
                    (float(star["ra"]) - float(tpf_ra)) * np.cos(np.deg2rad(float(tpf_dec))),
                    float(star["dec"]) - float(tpf_dec)
                ) * 3600.0
                sep_txt = f" | Sep from target: {sep_arcsec:.1f}\""
            else:
                sep_txt = ""

            self.flash_status_message(f"Star: {star['id']} | {band}mag = {float(star['mag']):.2f}{sep_txt}", 0)
        except Exception:
            pass

    def _is_shift_pressed(self, event=None) -> bool:
        if event is not None and getattr(event, "key", None) in ("shift", "Shift"):
            return True
        return bool(QGuiApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)

    def _toggle_pixel_mask(self, r: int, c: int, mode: str = "aperture", additive: bool = False):
        if self.aperture_mask is None or self.background_mask is None:
            return

        if mode == "aperture":
            if additive:
                # Shift+Left-Click: toggle pixel while keeping existing aperture pixels
                self.aperture_mask[r, c] = not self.aperture_mask[r, c]
                if self.aperture_mask[r, c]:
                    self.background_mask[r, c] = False
            else:
                # Plain Left-Click: replace previous aperture with only (r, c)
                was_only_this = (
                    self.aperture_mask[r, c] and int(np.sum(self.aperture_mask)) == 1
                )
                self.aperture_mask[:] = False
                if not was_only_this:
                    self.aperture_mask[r, c] = True
                    self.background_mask[r, c] = False

        elif mode == "background":
            if additive:
                # Shift+Right-Click: toggle pixel while keeping existing background pixels
                self.background_mask[r, c] = not self.background_mask[r, c]
                if self.background_mask[r, c]:
                    self.aperture_mask[r, c] = False
            else:
                # Plain Right-Click: replace previous background mask with only (r, c)
                was_only_this = (
                    self.background_mask[r, c] and int(np.sum(self.background_mask)) == 1
                )
                self.background_mask[:] = False
                if not was_only_this:
                    self.background_mask[r, c] = True
                    self.aperture_mask[r, c] = False

        # Refresh all pixel rectangle styles on wTPF_Image
        for (pr, pc), rect in self.image_patches.items():
            edge, lw, zo = self._get_pixel_style(pr, pc)
            rect.set_edgecolor(edge)
            rect.set_linewidth(lw)
            rect.set_zorder(zo)
        self.canvas_image.draw_idle()

        if self.matrix_plotted:
            if mode == "background":
                self.draw_matrix()
            else:
                self._refresh_matrix_borders()

        self.extract_and_plot_lc()

    def on_image_clicked(self, event):
        if self.toolbar_image.mode != "":
            return
        if event.inaxes != self.ax_image or self.flux_cube is None or event.xdata is None or event.ydata is None:
            return
        col_offset = getattr(self.tpf, "column", 0)
        row_offset = getattr(self.tpf, "row", 0)
        c = int(np.round(event.xdata - col_offset))
        r = int(np.round(event.ydata - row_offset))
        ny, nx = self.flux_cube.shape[1:]
        if 0 <= r < ny and 0 <= c < nx:
            additive = self._is_shift_pressed(event)
            if event.button == 1:
                self._toggle_pixel_mask(r, c, mode="aperture", additive=additive)
            elif event.button == 3:
                self._toggle_pixel_mask(r, c, mode="background", additive=additive)
            self._inspect_nearest_catalog_star(event.xdata, event.ydata)

    def on_matrix_clicked(self, event):
        if event.inaxes not in self.ax_to_pixel or self.aperture_mask is None:
            return
        r, c = self.ax_to_pixel[event.inaxes]
        additive = self._is_shift_pressed(event)
        if event.button == 1:
            self._toggle_pixel_mask(r, c, mode="aperture", additive=additive)
        elif event.button == 3:
            self._toggle_pixel_mask(r, c, mode="background", additive=additive)

    def apply_threshold_mask(self):
        if self.default_mask is not None:
            self.aperture_mask = self.default_mask.copy()
            if self.background_mask is not None:
                self.background_mask[self.aperture_mask] = False
            self.draw_image()
            if self.matrix_plotted:
                self._refresh_matrix_borders()
            self.extract_and_plot_lc()

    def apply_center_pixel_mask(self):
        if self.flux_cube is None:
            return
        ny, nx = self.flux_cube.shape[1:]
        self.aperture_mask = np.zeros((ny, nx), dtype=bool)
        self.aperture_mask[ny // 2, nx // 2] = True
        if self.background_mask is not None:
            self.background_mask[ny // 2, nx // 2] = False
        self.draw_image()
        if self.matrix_plotted:
            self._refresh_matrix_borders()
        self.extract_and_plot_lc()

    def clear_mask(self):
        had_bkg = self.background_mask is not None and np.any(self.background_mask)
        if self.aperture_mask is not None:
            self.aperture_mask[:] = False
        if self.background_mask is not None:
            self.background_mask[:] = False
        self.draw_image()
        if self.matrix_plotted:
            if had_bkg:
                self.draw_matrix()
            else:
                self._refresh_matrix_borders()
        self.extract_and_plot_lc()

    def _refresh_matrix_borders(self):
        for (r, c), ax in self.pixel_to_ax.items():
            edge, lw, zo = self._get_pixel_style(r, c, default_edge="#222222")
            for spine in ax.spines.values():
                spine.set_edgecolor(edge)
                spine.set_linewidth(lw)
                spine.set_zorder(zo + 1)
        self.canvas_matrix.draw_idle()

    def extract_and_plot_lc(self):
        if self.flux_cube is None:
            return

        self.ax_lc.clear()
        self.frame_vline = None

        self.lc_time, self.lc_flux, self.lc_flux_err, _, title_str = compute_systematic_reduction(
            self.time, self.flux_cube, self.flux_err_cube,
            self.aperture_mask, self.background_mask
        )

        if self.lc_time.size == 0:
            self.ax_lc.set_title(title_str)
            self.canvas_lc.draw_idle()
            return

        self.ax_lc.plot(self.lc_time, self.lc_flux, ".", markersize=2.5, color="#1f77b4", alpha=0.85)
        self.ax_lc.set_xlabel("Time (BTJD)")
        self.ax_lc.set_ylabel("Flux (e-/s)")
        self.ax_lc.set_title(title_str)
        self.ax_lc.grid(True, alpha=0.25)

        self._update_lc_frame_marker()
        self.canvas_lc.draw_idle()

    def _update_lc_frame_marker(self):
        if self.flux_cube is None or len(self.time) == 0:
            return
        t_val = float(self.time.item(self.current_frame))
        if self.frame_vline is None:
            self.frame_vline = self.ax_lc.axvline(x=t_val, color="#ff3b30", linestyle="--", linewidth=1.0, alpha=0.85)
        else:
            self.frame_vline.set_xdata([t_val, t_val])
        self.canvas_lc.draw_idle()

    def open_zoom_lc(self):
        if self.lc_time.size == 0:
            QMessageBox.warning(self, "No Lightcurve", "Download/load a TPF and select at least one pixel first.")
            return
        dlg = ZoomLCDialog(
            self.lc_time, self.lc_flux, self.lc_flux_err,
            title=f"TIC {self.tic_id} (Sector {self.sector}) - Zoomed Aperture LC",
            parent=self)
        dlg.showMaximized()
        dlg.exec()

    def save_final_lc(self):
        if self.lc_time.size == 0:
            QMessageBox.warning(self, "No Lightcurve", "There is no extracted lightcurve to save.")
            return

        n_ap = int(np.sum(self.aperture_mask)) if self.aperture_mask is not None else 0
        n_bkg = int(np.sum(self.background_mask)) if self.background_mask is not None else 0

        clean_tic = str(self.tic_id).replace("TIC", "").strip()
        clean_sec = str(self.sector).replace("Sector", "").strip()

        tic_tag = f"TIC_{clean_tic}" if clean_tic else "TIC_unknown"
        sec_tag = f"S{int(clean_sec):02d}" if clean_sec.isdigit() else f"S{clean_sec}"
        default_name = f"{tic_tag}_{sec_tag}_ap{n_ap}_bkg{n_bkg}.csv"

        initial_path = os.path.join(self.last_save_dir, default_name) if self.last_save_dir else default_name

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save Extracted Lightcurve", initial_path, "CSV Files (*.csv);;All Files (*)"
        )
        if not save_path:
            return

        self.last_save_dir = os.path.dirname(save_path)

        df = pd.DataFrame({
            "t": self.lc_time,
            "f": self.lc_flux,
            "f_err": self.lc_flux_err,
        })

        with open(save_path, "w", encoding="utf-8", newline="") as f:
            f.write(f"# TESS TIC ID= {clean_tic}\n")
            f.write(f"# Sectors= {clean_sec}\n")
            df.to_csv(f, index=False)

        self.statusBar().showMessage(f"Saved {len(df)} rows to {save_path}", 6000)

    def send_lc_to_main(self):
        if self.lc_time.size == 0 or self.main_dashboard is None:
            return
        self.main_dashboard.time = self.lc_time.copy()
        self.main_dashboard.flux = self.lc_flux.copy()
        self.main_dashboard.flux_err = self.lc_flux_err.copy()
        self.main_dashboard.tic_number = self.tic_id
        self.main_dashboard.sectors = self.sector
        if hasattr(self.main_dashboard, "reload_tic_lc"):
            self.main_dashboard.reload_tic_lc()
        self.statusBar().showMessage("Sent extracted lightcurve to ILIA Main Window.", 4000)
