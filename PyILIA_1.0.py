"""
# ==============================================================================
# PROJECT:         ILIA
# TITLE:           Interface for Lightcurve Interactive Analysis
# VERSION:         1.0 (November 2026)
# DEVELOPER:       Teimuraz Kvernadze
# AFFILIATION:     Georgian National Astrophysical Observatory, Abastumani, Georgia
# PURPOSE:         Graphical user interface built with PySide6 for processing TESS
#                  time-series photometric data, cleaning and detrending a lightcurve (LC), 
#                  periodic analysis of LC, extracting periodic signals from LC,
#                  phase-folding LC, and calculating transit period and epoch.
# DEPENDENCIES:    PySide6, pandas, NumPy, SciPy, Lightkurve, Transit Least Squares, 
#                  Matplotlib.
# ACKNOWLEDGEMENT: Portions of the graphical user interface and interactive plotting
#                  architecture for ILIA were developed with the assistance of Google's
#                  Gemini large language model.
# ==============================================================================
"""

import sys
import os
import warnings
from astropy.utils.exceptions import AstropyDeprecationWarning
# Suppress Astropy's internal deprecation notices from cluttering your ILIA console
warnings.filterwarnings('ignore', category=AstropyDeprecationWarning)

from contextlib import contextmanager
from PySide6.QtCore import Qt, QObject, Slot, QEventLoop, QSize
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QFileDialog, QVBoxLayout, QHeaderView, QDialog
from PySide6.QtGui import QDoubleValidator, QIntValidator, QGuiApplication
from PySide6.QtGui import QStandardItemModel, QStandardItem, QFont, QColor
import pandas as pd
import numpy as np
import numpy.ma as ma
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.widgets import RectangleSelector
from matplotlib.patches import Rectangle
import matplotlib.ticker as tck

from scipy import interpolate, signal, spatial, stats
from scipy.signal import savgol_filter
from scipy.ndimage import uniform_filter1d, median_filter
from scipy.optimize import curve_fit
from scipy.interpolate import make_smoothing_spline
from scipy.stats import binned_statistic

from astropy.io import fits
from astropy.table import Table, vstack

from PyAstronomy.pyasl import foldAt
from transitleastsquares import (
    transitleastsquares,
    cleaned_array,
    catalog_info,
    transit_mask)

from ilia_gui_ui import Ui_MainWindow
from ilia_tpf_gui_ui import Ui_tpf_proc
from ilia_tpf import TPFWindow
import ILIA_funcs as ilia

@contextmanager
def busy_cursor():
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    QGuiApplication.processEvents()
    try:
        yield
    finally:
        QGuiApplication.restoreOverrideCursor()

class MainDashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.time = []      # original time from a file
        self.flux = []      # original flux from a file
        self.mt = []        # time of cleaned and preprocessed lc in main plot
        self.mf = []        # flux of cleaned and preprocessed lc in main plot
        self.pmt = []       # time of selected part of main lc ready for periodic analysis
        self.pmf = []       # flux of selected part of main lc ready for periodic analysis
        self.zmt = []       # time of selected part of main lc ready for transit analysis
        self.zmf = []       # flux of selected part of main lc ready for transit analysis
        self.flux_err = []  # original flux error from a file
        self.mf_err = []    # flux_err of cleaned and preprocessed lc in main plot
        self.sf = []        # Selected LS periodogram frequencies to be used
        self.fspl = []

        self.tic_number = ""
        self.sectors = ""
        self.file_path = ""
        self.SplineLambda = "10."
        self.AverMagStr = "0.00"
        self.AverMag = 0.0

        self.x0 = self.x1 = self.y0 = self.y1 = None
        self.x2 = self.x3 = self.y2 = self.y3 = None


        # Instantiate and attach the compiled interface
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.setWindowTitle("ILIA - Interface for Lightcurve Interactive Analysis, Ver. 1.0")

        self.fig = Figure(figsize=(12, 12), constrained_layout=True)
        self.canvas_wid = FigureCanvas(self.fig)
        plt.rcParams['keymap.zoom'] = []
        plt.rcParams['keymap.pan'] = []
        spec = self.fig.add_gridspec(4, 2)
        self.canvas_wid.setFocusPolicy(Qt.StrongFocus)
        #self.canvas_wid.setUpdatesEnabled(False)

        self.ax_main_lc   = self.fig.add_subplot(spec[0, :])    # Main LC
        self.ax_rb_lc  = self.fig.add_subplot(spec[1, 0])       # Red-Blue part of LC
        self.ax_go_lc = self.fig.add_subplot(spec[1, 1])        # Gold-Orange part of LC
        self.ax_ls_per   = self.fig.add_subplot(spec[2, 0])     # LS periodogram
        self.ax_ro_res  = self.fig.add_subplot(spec[2, 1])      # Gold-Orange part residuals
        self.ax_rb_res   = self.fig.add_subplot(spec[3, 0])     # Red-Blue part residuals
        self.ax_pc  = self.fig.add_subplot(spec[3, 1])          # Final Phase Curve

        right_layout = QVBoxLayout(self.ui.frameGraphics)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(5)
        right_layout.addWidget(self.canvas_wid)

        self.plot_toolbar = NavigationToolbar(self.canvas_wid, self.ui.frameGraphics)
        right_layout.addWidget(self.plot_toolbar)
        self.plot_toolbar.mode = ''

        self.vline0 = self.ax_main_lc.axvline(x=0, color='red')
        self.vline1 = self.ax_main_lc.axvline(x=1, color='green')
        self.vline2 = self.ax_main_lc.axvline(x=0.3, color='gold')
        self.vline3 = self.ax_main_lc.axvline(x=0.7, color='orange')

        self.hline0 = self.ax_main_lc.axhline(y=0, color='blue')
        self.hline1 = self.ax_main_lc.axhline(y=2, color='cyan')
        #hline2 = ax_t.axhline(y=zy2, color='orange')

        # 2. Deactivate standard zoom actions inside the Matplotlib backend engine
        if hasattr(self.plot_toolbar, '_actions') and 'zoom' in self.plot_toolbar._actions:
            self.plot_toolbar._actions['zoom'].setChecked(False)
        if hasattr(self.plot_toolbar, 'zoom'):
            # Directly untoggle the active canvas mode
            self.plot_toolbar._active = None

        # Disconnect the standard key handlers completely
        if hasattr(self.canvas_wid, 'manager') and self.canvas_wid.manager is not None:
            self.canvas_wid.canvas.figure.canvas.mpl_disconnect(
                self.canvas_wid.canvas.figure.canvas.manager.key_press_handler_id
            )
            
        # Break any widget lock that holds the cursor as a crosshair
        if hasattr(self.canvas_wid, 'widgetlock'):
            self.canvas_wid.widgetlock.release(self.plot_toolbar)

        self.canvas_wid.flush_events()
        self.canvas_wid.setUpdatesEnabled(True)
        self.canvas_wid.draw_idle() 

        text1 = 'TIC ID = {:s}; Sectors: {:s}'
        self.ax_main_lc.text(0, 1.05,  text1.format(self.tic_number, self.sectors), transform=self.ax_main_lc.transAxes)

        # --- Connecting Line Edit, Menu and Button Actions ---
        self.ui.actionExit.triggered.connect(self.close)

        self.ui.bttnOpenTIC_LC.clicked.connect(self.open_lc_dialog)
        self.ui.bttnRedrawMainLC.clicked.connect(self.redraw_main_lc)
        self.ui.bttnReloadTIC_LC.clicked.connect(self.reload_tic_lc)
        self.ui.bttnSaveLC.clicked.connect(self.save_lc)
        self.ui.bttnLoadTPF.clicked.connect(self.tpf_proc)

        self.ui.bttnNormalize.clicked.connect(self.normalize_lc)
        self.ui.bttnPeriodogram.clicked.connect(self.ls_periodogram)
        self.ui.bttnRescale.clicked.connect(self.rescale)

        self.ui.bttnBuildPC.clicked.connect(self.build_pc)
        self.ui.bttnRebuildPC.clicked.connect(self.rebuild_pc)
        self.ui.bttnDoublePeriod.clicked.connect(self.double_period)
        self.ui.bttnHalfPeriod.clicked.connect(self.half_period)

        self.ui.bttnViewPC.clicked.connect(self.view_pc)
        self.ui.bttnViewLC.clicked.connect(self.view_lc)
        self.ui.bttnViewPureLC.clicked.connect(self.view_pure_lc)
        self.ui.bttnViewPurePuls.clicked.connect(self.view_pure_puls)

        self.ui.tabWidget.setCurrentIndex(0)        
        # Initialize the ListViews
        self.gen_stats = QStandardItemModel()
        self.ui.lvGenStats.setModel(self.gen_stats)
        self.freq_stats = QStandardItemModel()
        self.ui.lvFreqStats.setModel(self.freq_stats)

        self.transit_stats = QStandardItemModel(0,2)
        self.ui.tvTransStat.setModel(self.transit_stats)
        self.ui.tvTransStat.horizontalHeader().setVisible(False)
        self.ui.tvTransStat.verticalHeader().setVisible(False)
        self.ui.tvTransStat.setShowGrid(False)

        header_item = QStandardItem("Transit Parameters")
        header_item.setTextAlignment(Qt.AlignCenter)
        header_item.setEditable(False)
        font = QFont("Calibri", 10)
        font.setBold(True)
        header_item.setFont(font)
        self.transit_stats.setItem(0,0,header_item)
        self.ui.tvTransStat.setSpan(0,0,1,2)
        h_header = self.ui.tvTransStat.horizontalHeader()
        h_header.setSectionResizeMode(QHeaderView.Fixed)
        self.ui.tvTransStat.setColumnWidth(0, 100)
        self.ui.tvTransStat.setColumnWidth(1, 90)

        lbl_period = QStandardItem("Transit Period:")
        lbl_period.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl_period.setEditable(False)  
        font = QFont("Calibri", 9)
        font.setBold(False)
        lbl_period.setFont(font)
        self.transit_stats.setItem(1, 0, lbl_period)

        lbl_epoch = QStandardItem("Primary Epoch:")
        lbl_epoch.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl_epoch.setEditable(False)
        font = QFont("Calibri", 9)
        font.setBold(False)
        lbl_epoch.setFont(font)
        self.transit_stats.setItem(2, 0, lbl_epoch)

        lbl_dur = QStandardItem("Primary Duration:")
        lbl_dur.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl_dur.setEditable(False)
        font = QFont("Calibri", 9)
        font.setBold(False)
        lbl_dur.setFont(font)
        self.transit_stats.setItem(3, 0, lbl_dur)

        self.ui.lineTIC_Number.returnPressed.connect(self.process_tic_input)
        self.ui.lineSectors.returnPressed.connect(self.process_sectors)
        self.ui.lineAverMag.returnPressed.connect(self.process_avermag)
        self.ui.lineSplineLambda.returnPressed.connect(self.process_splinelambda)
        self.ui.lineNewPeriod.returnPressed.connect(self.process_new_period)
        self.ui.lineNewEpoch.returnPressed.connect(self.process_new_epoch)

        # 3. Prevent line edits from permanently locking up the keyboard focus loop
        #self.ui.lineTIC_Number.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        #self.ui.lineSectors.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        #self.ui.lineAverMag.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        # Selection state variables
        self.active_selection = None
        self._drag_start = None
        self._drag_mode = None
        self.rect_normal = None
        self.rect_ctrl = None

        # Pure Matplotlib Event Connections (Press, Drag, Release, Key)
        self.canvas_wid.mpl_connect('button_press_event', self.on_drag_start)
        self.canvas_wid.mpl_connect('motion_notify_event', self.on_drag_move)
        self.canvas_wid.mpl_connect('button_release_event', self.on_drag_end)
        self.canvas_wid.mpl_connect('key_press_event', self.on_keyboard_action)

        self.canvas_wid.draw_idle() 
        self.canvas_wid.setFocus()
    
    def tpf_proc(self):
        if not hasattr(self, "tpf_window") or self.tpf_window is None:
            self.tpf_window = TPFWindow(parent=self)
        # Read TIC number from self.tic_number (or your main UI's TIC QLineEdit if applicable)
        tic = str(self.tic_number).strip()
        if tic:
            self.tpf_window.set_tic_target(tic, auto_search=True)
        self.tpf_window.showMaximized()
        self.tpf_window.raise_()
        self.tpf_window.activateWindow()

    def init_selection_artists(self):
        """Creates animated 2D selection rectangles on ax_main_lc for fast blitting."""
        self.rect_normal = Rectangle(
            (0, 0), 0, 0, fill=True, facecolor='red', alpha=0.25,
            linewidth=0.5, visible=False, zorder=10
        )
        self.rect_ctrl = Rectangle(
            (0, 0), 0, 0, fill=True, facecolor='blue', alpha=0.25,
            linewidth=0.5, visible=False, zorder=10
        )
        self.ax_main_lc.add_patch(self.rect_normal)
        self.ax_main_lc.add_patch(self.rect_ctrl)

    def on_drag_start(self, event):
        if event.button != 1 or event.xdata is None or event.ydata is None:
            return
        if event.inaxes not in (self.ax_main_lc, self.ax_ls_per):
            return

        modifiers = QGuiApplication.keyboardModifiers()
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            mode = 'ctrl'
        elif modifiers & Qt.KeyboardModifier.ShiftModifier:
            mode = 'shift'
        else:
            mode = 'normal'

        # Single click only in self.ax_ls_per (no selection box or blitting)
        if event.inaxes == self.ax_ls_per:
            self._drag_start = None
            self.on_single_click(event, mode)
            return

        # Box selection setup for self.ax_main_lc
        if self.rect_normal is None or self.rect_normal.axes is None:
            self.init_selection_artists()

        self._drag_mode = mode
        self._drag_start = (event.xdata, event.ydata)
        self._drag_start_px = (event.x, event.y)

        # Hide the active rectangle, draw a clean background once, and cache it
        rect = self.rect_ctrl if self._drag_mode == 'ctrl' else self.rect_normal
        other_rect = self.rect_normal if self._drag_mode == 'ctrl' else self.rect_ctrl
        other_rect.set_animated(False)
        other_rect.set_visible(False)
        rect.set_animated(True)
        rect.set_visible(False)

        self.canvas_wid.draw()
        self._bg_cache = self.canvas_wid.copy_from_bbox(self.ax_main_lc.bbox)

        rect.set_xy((event.xdata, event.ydata))
        rect.set_width(0)
        rect.set_height(0)
        rect.set_visible(True)

    def on_drag_move(self, event):
        if self._drag_start is None or event.inaxes != self.ax_main_lc:
            return

        if event.xdata is None or event.ydata is None:
            return

        if self.rect_normal is None or self.rect_normal.axes is None:
            self.init_selection_artists()

        rect = self.rect_ctrl if self._drag_mode == 'ctrl' else self.rect_normal
        if rect is None:
            return

        x0, y0 = self._drag_start
        x1, y1 = event.xdata, event.ydata

        rect.set_xy((min(x0, x1), min(y0, y1)))
        rect.set_width(abs(x1 - x0))
        rect.set_height(abs(y1 - y0))

        # Restore cached background and draw only the animated rectangle
        if self._bg_cache is not None:
            self.canvas_wid.restore_region(self._bg_cache)
            self.ax_main_lc.draw_artist(rect)
            self.canvas_wid.blit(self.ax_main_lc.bbox)

    def on_drag_end(self, event):
        if self._drag_start is None:
            return
        x0, y0 = self._drag_start
        px0, py0 = self._drag_start_px
        x1 = event.xdata if event.xdata is not None else x0
        y1 = event.ydata if event.ydata is not None else y0
        dx_px = abs(event.x - px0) if event.x is not None else 0
        dy_px = abs(event.y - py0) if event.y is not None else 0

        if self.rect_normal is not None:
            self.rect_normal.set_animated(False)
        if self.rect_ctrl is not None:
            self.rect_ctrl.set_animated(False)

        # Single click inside self.ax_main_lc (movement < 5 px)
        if dx_px < 5 and dy_px < 5:
            rect = self.rect_ctrl if self._drag_mode == 'ctrl' else self.rect_normal
            if rect is not None:
                rect.set_visible(False)
            self._drag_start = None
            self._bg_cache = None
            self.canvas_wid.draw_idle()  # Refresh canvas to exit blit state cleanly
            self.canvas_wid.setFocus()
            self.on_single_click(event, self._drag_mode)
            return

        t_min, t_max = min(x0, x1), max(x0, x1)
        f_min, f_max = min(y0, y1), max(y0, y1)

        if self._drag_mode == 'ctrl':
            self.x2, self.x3 = t_min, t_max
            self.y2, self.y3 = f_min, f_max          
            if hasattr(self, 'vline2'):
                self.vline2.set_xdata([t_min, t_min])
            if hasattr(self, 'vline3'):
                self.vline3.set_xdata([t_max, t_max])
        else:
            self.x0, self.x1 = t_min, t_max
            self.y0, self.y1 = f_min, f_max            
            if hasattr(self, 'vline0'):
                self.vline0.set_xdata([t_min, t_min])
            if hasattr(self, 'vline1'):
                self.vline1.set_xdata([t_max, t_max])
            if hasattr(self, 'hline0'):
                self.hline0.set_ydata([f_min, f_min])
            if hasattr(self, 'hline1'):
                self.hline1.set_ydata([f_max, f_max])

        self.active_selection = {
            't_min': t_min, 't_max': t_max,
            'f_min': f_min, 'f_max': f_max,
            'mode': self._drag_mode
        }
        
        self._drag_start = None
        self._bg_cache = None
        self.canvas_wid.draw_idle()
        self.canvas_wid.setFocus()

    def on_single_click(self, event, mode):
        """Handles single mouse clicks without dragging."""

        if event.inaxes is None or event.xdata is None:
            return        
        if event.inaxes == self.ax_ls_per:
            dist, ni = spatial.KDTree(self.f_list).query([event.xdata, event.ydata])
            xx = self.f_list[ni,0]

            if mode == 'ctrl':
                dp=1
                xm = 1
                self.yfit = np.full(len(self.pmt), xm, dtype=float)
                self.sf = self.sf[:0]
                self.Q = self.ls.model_parameters(xx)
                self.freq_stats.clear()

            elif mode == 'shift':
                self.sf.append(xx)
                nyfit = np.asarray(self.ls.model(self.pmt, xx))
                nyfit = nyfit - nyfit.mean()
                if getattr(self, 'yfit', None) is None or len(self.yfit) != len(self.pmt):
                    self.yfit = nyfit
                else:
                    self.yfit = self.yfit + nyfit
                self.Q = self.ls.model_parameters(xx)
                self.add_stat_row(self.ui.lvFreqStats, f"{xx:7.3f}    {1/xx:7.3f}    {np.sqrt(self.Q[1]**2+self.Q[2]**2):7.4f}",
                                alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=14)
            else:
                dp = 1
                self.yfit = np.asarray(self.ls.model(self.pmt, xx))
                self.sf = self.sf[:0]
                self.sf.append(xx)
                self.Q = self.ls.model_parameters(xx)
                self.freq_stats.clear()
                self.add_stat_row(self.ui.lvFreqStats, f"Selected Frequencies",
                                alignment=Qt.AlignCenter, bold=False, color="black", font_size=11, row_height=16)
                self.add_stat_row(self.ui.lvFreqStats, f"  Freq.      Per.        Amp.  ",
                                alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=14)
                self.add_stat_row(self.ui.lvFreqStats, f"{xx:7.3f}    {1/xx:7.3f}    {np.sqrt(self.Q[1]**2+self.Q[2]**2):7.4f}",
                                alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=14)
                              
            resid = self.pmf-self.yfit
            self.update_stat_row(self.ui.lvGenStats, 4, f"Residual Mean:   {np.mean(resid):7.4f}", color="black")
            self.update_stat_row(self.ui.lvGenStats, 5, f"Residual RMS :   {np.nanstd(resid):7.4f}", color="black")            
            ii=1
            for ifi in self.sf:
                txt_freq = 'F= {:8.4f}, P= {:8.4f}, Amp= {:8.4f}, C= {:8.4f}\n'
                #lab1 = Label(win, text = txt_freq.format(ifi, 1/ifi, np.sqrt(Q[1]**2+Q[2]**2), Q[0]))
                #lab1.place(x = 10, y = y0+ii*20)
                #f_labs.append(lab1)
                #ii = ii + 1
                #print(txt_freq)

            if getattr(self, 'pline', None) is not None and self.pline.axes is not None:
                self.pline.remove()
                self.pline = None
            if self.AverMag == 0.:
                self.pline, = self.ax_rb_lc.plot(self.pmt, 
                                np.asarray(self.yfit), marker='.', markersize=0,  linestyle='-', linewidth=1.5, color='red')
            else:
                self.pline, = self.ax_rb_lc.plot(self.pmt,
                                self.AverMag-2.5*np.log10(np.asarray(self.yfit)), marker='.',
                                markersize=0,  linestyle='-', linewidth=1.5, color='red')
    
            self.ax_rb_res.cla()
            self.ax_rb_res.set_xlabel('Red-Blue Time Interval, [d]')
            if self.AverMag == 0.:
                self.ax_rb_res.plot(self.pmt, resid, marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
                self.ax_rb_res.set_ylabel('O-C in Norm. Flux')
            else:
                self.ax_rb_res.plot(self.pmt, 2.5*np.log10(self.pmf)-2.5*np.log10(self.yfit),
                                     marker='.', markersize=2,  markerfacecolor='black',
                                     linestyle='-', linewidth=0.5, color='black')
                self.ax_rb_res.set_ylabel('O-C in mag.')
                self.ax_rb_res.invert_yaxis()


            self.rem_puls(xx)
        
            self.canvas_wid.draw_idle()
            self.canvas_wid.setFocus()
    
    def rem_puls(self, xf):

        if len(self.sf) == 0:
            xm = 1
            self.fitf = [xm]*len(self.zmf)

        elif len(self.sf) == 1:
            self.fitf = self.ls.model(self.zmt, xf)

        else:
            self.nfitf = self.ls.model(self.zmt, xf)
            self.nfitf = self.nfitf - self.nfitf.mean()
            self.fitf = (self.fitf + self.nfitf)
        
        self.mresid = self.zmf - self.fitf      # Residuals of LC second selection and LS periodogram model
        self.prf = self.mresid + 1.             # LC second selection with removed LS peridogram model

        self.ax_ro_res.cla()
        self.ax_ro_res.set_xlabel('Gold-Orange Time Interval, [d]')
        if self.AverMag == 0.:
            self.ax_ro_res.plot(self.zmt, self.prf, marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
            self.ax_ro_res.set_ylabel('LC - Puls., Norm. Flux')
        else:
            self.ax_ro_res.plot(self.zmt, self.AverMag-2.5*np.log10(self.prf), marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
            self.ax_ro_res.set_ylabel('LC - Puls., mag.')
            self.ax_ro_res.invert_yaxis()
        self.ax_ro_res.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f'))
        self.ax_ro_res.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.ax_ro_res.xaxis.set_minor_locator(tck.AutoMinorLocator())        

    def clear_all_selections(self):
        """Hides both 2D selection rectangles and resets active selection coordinates."""
        if self.rect_normal is not None:
            self.rect_normal.set_visible(False)
            self.rect_normal.set_animated(False)

        if self.rect_ctrl is not None:
            self.rect_ctrl.set_visible(False)
            self.rect_ctrl.set_animated(False)

        self.active_selection = None
        self._drag_start = None
        self._bg_cache = None
        self.canvas_wid.draw_idle()
        print("All selection rectangles cleared.")
        
    def on_keyboard_action(self, event):  
        key = event.key   
        if key in (None, 'control', 'shift', 'alt'):
            return
        # Ensure a selection box actually exists before doing math
        if self.active_selection is None:
            QMessageBox.warning(self, "ILIA Warning", "No active selection box! Select a box first.")
            return

        # Extract our saved box boundaries
        if self.active_selection['mode'] == 'ctrl':
            t_min = self.active_selection['t_min']
            t_max = self.active_selection['t_max']
            f_min = self.active_selection['f_min']
            f_max = self.active_selection['f_max']
            #print(t_min, t_max, f_min, f_max)
        else:
            t_min = self.active_selection['t_min']
            t_max = self.active_selection['t_max']
            f_min = self.active_selection['f_min']
            f_max = self.active_selection['f_max']
            #print(t_min, t_max, f_min, f_max)

        #key = event.key.lower()  # Convert to lowercase to prevent Shift/Caps lock confusion
        
        #print(f"Detected key stroke: '{key}'")

        if key == 'delete':           
            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            fe_arr = np.array(self.mf_err) if len(self.mf_err) == len(self.mt) else None
            if len(t_arr) == 0:
                return
            # Identify points inside the 2D bounding layout parameters
            keep_mask = ((t_arr >= t_min) & (t_arr <= t_max)) & ((f_arr >= f_min) & (f_arr <= f_max))
            
            self.mt = list(t_arr[keep_mask])
            self.mf = list(f_arr[keep_mask])
            if fe_arr is not None:
                self.mf_err = list(fe_arr[keep_mask])

            # Clear memory ONLY after successful modification loop
            self.active_selection = None
            
            # Repaint the application main panel lightcurve paths
            self.draw_tic_lc(self.mt, self.mf)

        elif key == 'shift+delete':
            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            fe_arr = np.array(self.mf_err) if len(self.mf_err) == len(self.mt) else None
            if len(t_arr) == 0:
                return
            # Identify points inside the 2D bounding layout parameters
            keep_mask = (t_arr <= t_min) | (t_arr >= t_max)

            self.mt = list(t_arr[keep_mask])
            self.mf = list(f_arr[keep_mask])
            if fe_arr is not None:
                self.mf_err = list(fe_arr[keep_mask])

            # Clear memory ONLY after successful modification loop
            self.active_selection = None
            
            # Repaint the application main panel lightcurve paths
            self.draw_tic_lc(self.mt, self.mf)

        elif key == 'ctrl+delete':
            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            fe_arr = np.array(self.mf_err) if len(self.mf_err) == len(self.mt) else None
            if len(t_arr) == 0:
                return
            # Identify points inside the 2D bounding layout parameters
            #keep_mask = (t_arr <= t_min) | (t_arr >= t_max) | (f_arr <= f_min) | (f_arr >= f_max)
            delete_mask = (t_arr > t_min) & (t_arr < t_max) & (f_arr > f_min) & (f_arr < f_max)
            keep_mask = ~delete_mask
            
            self.mt = list(t_arr[keep_mask])
            self.mf = list(f_arr[keep_mask])
            if fe_arr is not None:
                self.mf_err = list(fe_arr[keep_mask])

            # Clear memory ONLY after successful modification loop
            self.active_selection = None
            
            # Repaint the application main panel lightcurve paths
            self.draw_tic_lc(self.mt, self.mf)
        
        elif key == 'enter':
            if self.active_selection is None:
                QMessageBox.warning(self, "ILIA Warning", "No active selection box! Select a box first.")
                return
            self.ui.tabWidget.setCurrentIndex(1)

            self.ax_rb_lc.cla()
            self.ax_go_lc.cla()
            self.ax_ls_per.cla()
            self.ax_rb_res.cla()
            self.ax_ro_res.cla()
            self.ax_pc.cla()

            self.x2 = float(self.vline2.get_xdata()[0])
            self.x3 = float(self.vline3.get_xdata()[0])
            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            keep_mask = (t_arr >= self.x2) & (t_arr <= self.x3)
            self.zmt = ma.compressed(t_arr[keep_mask])
            self.zmf = ma.compressed(f_arr[keep_mask])

            self.x0 = float(self.vline0.get_xdata()[0])
            self.x1 = float(self.vline1.get_xdata()[0])
            self.y0 = float(self.hline0.get_ydata()[0])
            self.y1 = float(self.hline1.get_ydata()[0])
            self.ix0 = np.where(np.array(self.mt) >= self.x0)[0][0]
            self.ix1 = np.where(np.array(self.mt) <= self.x1)[0][-1]            

            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            keep_mask = ((t_arr >= self.x0) & (t_arr <= self.x1)) & ((f_arr >= self.y0) & (f_arr <= self.y1))
            self.pmt = ma.compressed(t_arr[keep_mask])
            self.pmf = ma.compressed(f_arr[keep_mask])
            
            self.gen_stats.clear()
            h=14
            self.add_stat_row(self.ui.lvGenStats, f"Selected LC Statistics", 
                              alignment=Qt.AlignCenter, bold=False, color="black", font_size=11, row_height=16)            
            self.add_stat_row(self.ui.lvGenStats, f"Total Nobs:         {len(self.mt):>10,d}", 
                              alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=h)
            self.add_stat_row(self.ui.lvGenStats, f"Red block Nobs:  {len(self.pmt):>10,d}",
                              alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=h)
            self.add_stat_row(self.ui.lvGenStats, f"Blue block Nobs: {len(self.zmt):>10,d}",
                               alignment=Qt.AlignLeft, bold=False, color="black", font_size=9, row_height=h)
            
            self.ax_rb_lc.set_xlabel('Red-Blue Time Interval, [d]')
            if self.AverMag == 0.:
                self.ax_rb_lc.plot(self.pmt, self.pmf, marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
                self.ax_rb_lc.set_ylabel('Norm. Flux')
            else:
                self.ax_rb_lc.plot(self.pmt, self.AverMag-2.5*np.log10(self.pmf), marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
                self.ax_rb_lc.set_ylabel('Brightness in mag.')
                self.ax_rb_lc.invert_yaxis()
            self.ax_rb_lc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 

            if self.AverMag == 0.:
                self.ax_go_lc.plot(self.zmt, self.zmf, marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
                self.ax_go_lc.set_ylabel('Norm. Flux')
            else:
                self.ax_go_lc.plot(self.zmt, self.AverMag-2.5*np.log10(self.zmf), marker='.', markersize=2,  markerfacecolor='black', linestyle='-', linewidth=0.5, color='black')
                self.ax_go_lc.set_ylabel('Brightness in mag.')
                self.ax_go_lc.invert_yaxis()
            self.ax_go_lc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f'))

        elif key == 'f':
            # === MATH: FIT LOCAL TRANSIT / CURVE ===
            print("Action: Fitting local curve to the selected lightcurve dip...")
            
            t_arr = np.array(self.mt)
            f_arr = np.array(self.mf)
            inside = (t_arr >= t_min) & (t_arr <= t_max)
            
            if np.any(inside):
                # Calculate transit parameters for this segment (e.g., minimum depth)
                local_min_flux = np.min(f_arr[inside])
                local_epoch = t_arr[inside][np.argmin(f_arr[inside])]
                print(f"Calculated Local Minimum: {local_min_flux:.5f} at Time: {local_epoch:.4f}")
                # You can feed this into your secondary residual subplots here!
            else:
                print("No data points found inside the selected region.")

        elif key=='L':      # Shift + L : linear detrending of selected interval between Red-Blue vlines
            if not self.ax_rb_lc.has_data():
                QMessageBox.warning(self, "ILIA Warning", "Please select a part of a main lightcurve and press ENETR...")
                return
            popt, pcov = curve_fit(ilia.fit_func1, self.pmt, self.pmf)
            fit_mod = ilia.fit_func1(self.mt[self.ix0:self.ix1], *popt)
            self.spline, = self.ax_rb_lc.plot(self.mt[self.ix0:self.ix1], fit_mod, color='r', linewidth=2, linestyle='-')
            self.canvas_wid.draw_idle()
                        
            choice = self.ask_user_action(fit_mod, "ILIA Action", "Apply operation to the selected lightcurve slice?")
            
            if choice == "yes":
                print("Yes was clicked -> applying linear smoothing...")
                self.spline.remove()
                self.mf[self.ix0:self.ix1] = self.mf[self.ix0:self.ix1] - fit_mod + 1.
                self.ax_rb_lc.cla()
                self.ax_go_lc.cla()
                self.draw_tic_lc(self.mt, self.mf)
            elif choice == "no":
                print("No was clicked -> removing linear smoothing model...")
                self.spline.remove()
        
        elif key == 'S':    # Detrending with spline
            if not self.ax_rb_lc.has_data():
                QMessageBox.warning(self, "ILIA Warning", "Please select a part of a main lightcurve and press ENETR...")
                return
            spl = make_smoothing_spline(self.pmt, self.pmf, lam=float(self.SplineLambda))
            fspl = spl(self.mt[self.ix0:self.ix1])
            self.spline, = self.ax_rb_lc.plot(self.mt[self.ix0:self.ix1], fspl, color='r', linewidth=2, linestyle='-')
            self.canvas_wid.draw_idle()
            
            choice = self.ask_user_action(fspl, "ILIA Action", "Apply operation to the selected lightcurve slice?")
            
            if choice == "yes":
                print("Yes was clicked -> applying spline smoothing...")
                self.spline.remove()
                self.mf[self.ix0:self.ix1] = self.mf[self.ix0:self.ix1] - fspl + 1.
                self.ax_rb_lc.cla()
                self.ax_go_lc.cla()
                self.draw_tic_lc(self.mt, self.mf)
            elif choice == "no":
                print("No was clicked -> removing spline smoothing model...")
                self.spline.remove()
        
        elif key == 'escape':
            # === ACTION: CLEAR SELECTION ===
            print("Selection cleared.")
            self.clear_all_selections()
            t_arr = np.asarray(self.mt if len(self.mt) > 0 else self.time, dtype=float)
            f_arr = np.asarray(self.mf if len(self.mf) > 0 else self.flux, dtype=float)

            if len(t_arr) > 0 and len(f_arr) > 0:
                zx0, zx1 = np.nanmin(t_arr), np.nanmax(t_arr)
                zy0, zy1 = np.nanmin(f_arr), np.nanmax(f_arr)

                if hasattr(self, 'vline0'): self.vline0.set_xdata([zx0, zx0])
                if hasattr(self, 'vline1'): self.vline1.set_xdata([zx1, zx1])
                if hasattr(self, 'vline2'): self.vline2.set_xdata([zx0, zx0])
                if hasattr(self, 'vline3'): self.vline3.set_xdata([zx1, zx1])
                if hasattr(self, 'hline0'): self.hline0.set_ydata([zy0, zy0])
                if hasattr(self, 'hline1'): self.hline1.set_ydata([zy1, zy1])

        self.canvas_wid.draw_idle()
    
    def add_stat_row(self, list_view, text, alignment=Qt.AlignLeft, bold=False, color=None, font_size=9, row_height=14):
        """Appends a formatted, read-only row to any target QListView."""
        model = list_view.model()
        if model is None:
            return

        item = QStandardItem(text)
        item.setTextAlignment(alignment)
        item.setEditable(False)
        item.setSizeHint(QSize(0, row_height))

        font = QFont("Calibri", font_size)
        font.setBold(bold)
        item.setFont(font)

        if color is not None:
            item.setForeground(QColor(color))

        model.appendRow(item)

    def update_stat_row(self, list_view, row_index, new_text, color=None):
        """Updates the text (and optional color) of a specific row in QListView."""
        model = list_view.model()
        if model is None or row_index >= model.rowCount() or row_index < 0:
            return

        item = model.item(row_index)
        if item is not None:
            item.setText(new_text)
            if color is not None:
                item.setForeground(QColor(color))

    def equalize_eb_sectors(self, sector_chunks, ref_idx: int = 0):
        """
        Equalize multi-sector lightcurves of eclipsing binaries (with or without pulsations)
        by matching the robust eclipse/variability span (P95 - P2) around median = 1.0.
        Preserves both eclipse depths and pulsation amplitudes simultaneously.
        """
        def eb_span(f_norm: np.ndarray) -> float:
            # P95 captures upper pulsation crests; P2 captures eclipse minima while rejecting single-point glitches
            hi = float(np.nanpercentile(f_norm, 95.0))
            lo = float(np.nanpercentile(f_norm, 2.0))
            span = hi - lo
            return span if (np.isfinite(span) and span > 1e-6) else 1.0

        # First normalize each sector by its out-of-eclipse / upper-half median (or overall median)
        norm_chunks = []
        for t_med, sec_vals, t_arr, f_arr, ferr_arr in sector_chunks:
            # Use upper-75% median so deep primary eclipses don't pull the baseline below 1.0
            p25 = float(np.nanpercentile(f_arr, 25.0))
            oot_mask = f_arr >= p25
            base = float(np.nanmedian(f_arr[oot_mask])) if np.any(oot_mask) else float(np.nanmedian(f_arr))
            if not np.isfinite(base) or base == 0.0:
                base = 1.0
            norm_chunks.append((t_med, sec_vals, t_arr, f_arr / base, ferr_arr / abs(base)))

        _, _, _, f_ref, _ = norm_chunks[ref_idx]
        span_ref = eb_span(f_ref)

        equalized_chunks = []
        for t_med, sec_vals, t_arr, f_norm, ferr_norm in norm_chunks:
            span_s = eb_span(f_norm)
            scale = span_ref / span_s

            f_eq = 1.0 + scale * (f_norm - 1.0)
            ferr_eq = ferr_norm * scale
            equalized_chunks.append((t_med, sec_vals, t_arr, f_eq, ferr_eq))

        return equalized_chunks
    
    def open_lc_dialog(self):
        # 1. Configure the file extensions allowed in your analysis toolkit
        file_filter = "Light Curve Data (*.csv *.fits *.txt);;All Files (*)"

        file_paths, selected_filter = QFileDialog.getOpenFileNames(
            self, "Open Light Curve Dataset(s)", "", file_filter)

        if not file_paths:
            return

        self.file_paths = file_paths
        self.file_path = next(iter(file_paths))

        if len(file_paths) == 1:
            self.statusBar().showMessage(f"File loaded: {self.file_path}")
        else:
            self.statusBar().showMessage(f"Loaded and joined {len(file_paths)} files")
        print(f"Selected file path(s) for processing: {file_paths}")

        sector_chunks = []
        tic_ids = []

        for path in file_paths:
            tic_val = ""
            sec_vals = []
            with open(path, 'r', encoding='utf-8') as f:
                for _ in range(2):
                    line = f.readline().strip()
                    if "TIC ID" in line and "=" in line:
                        _, rhs_tic = line.split("=", 1)
                        tic_val = rhs_tic.replace("TIC", "").strip()
                    elif "Sectors" in line and "=" in line:
                        _, raw_s = line.split("=", 1)
                        for part in raw_s.split(","):
                            s_clean = part.strip()
                            if s_clean:
                                sec_vals.append(s_clean)
                            s_clean = part.strip()
                            if s_clean:
                                sec_vals.append(s_clean)

            if tic_val and tic_val not in tic_ids:
                tic_ids.append(tic_val)

            inlc = pd.read_csv(path, usecols=['t', 'f', 'f_err'], comment='#')
            t_arr = inlc['t'].to_numpy(dtype=float, copy=True)
            f_arr = inlc['f'].to_numpy(dtype=float, copy=True)
            ferr_arr = inlc['f_err'].to_numpy(dtype=float, copy=True)

            valid = np.isfinite(t_arr) & np.isfinite(f_arr)
            t_arr, f_arr, ferr_arr = t_arr[valid], f_arr[valid], ferr_arr[valid]
            if t_arr.size == 0:
                continue

            t_med = float(np.nanmedian(t_arr))
            sector_chunks.append((t_med, sec_vals, t_arr, f_arr, ferr_arr))

        if not sector_chunks:
            return

        # Sort files chronologically by median observation time
        sector_chunks.sort(key=lambda item: item)

        # Equalize eclipse depth and pulsation scale across sectors when 2+ files are opened
        if len(sector_chunks) > 1:
            sector_chunks = self.equalize_eb_sectors(sector_chunks, ref_idx=0)

        ordered_secs = []
        t_list, f_list, ferr_list = [], [], []
        for _, sec_vals, t_arr, f_arr, ferr_arr in sector_chunks:
            for s in sec_vals:
                if s not in ordered_secs:
                    ordered_secs.append(s)
            t_list.append(t_arr)
            f_list.append(f_arr)
            ferr_list.append(ferr_arr)

        self.tic_number = ", ".join(tic_ids)
        self.sectors = ", ".join(ordered_secs)

        self.time = np.concatenate(t_list)
        self.mt = self.time.copy()
        self.flux = np.concatenate(f_list)
        self.mf = self.flux.copy()
        self.flux_err = np.concatenate(ferr_list)
        self.mf_err = self.flux_err.copy()

        self.draw_tic_lc(self.time, self.flux)
    
    def normalize_lc(self):        
        if self.active_selection is None:
            QMessageBox.warning(self, "ILIA Warning", "No active selection box! Select a box first.")
            return

        t_min = self.active_selection['t_min']
        t_max = self.active_selection['t_max']
        
        x0 = np.where(self.mt >= t_min)[0][0]
        x1 = np.where(self.mt <= t_max)[0][-1]+1
    
        median_flux = np.nanmedian(self.mf[x0:x1])
        self.mf[x0:x1] = self.mf[x0:x1] / median_flux
        self.draw_tic_lc(self.mt, self.mf)

    def ls_periodogram(self):
        if self.active_selection is None:
            QMessageBox.warning(self, "ILIA Warning", "No active selection box! Select a box first.")
            return
        if not self.ax_rb_lc.has_data():
            QMessageBox.warning(self, "ILIA Warning", "Please select a part of a main lightcurve and press ENETR...")
            return
        
        sl = 1.     # confidence level scaling factor
        max_f = 50.  # the highest value of frequencies
        
        self.statusBar().setStyleSheet("QStatusBar { background-color: #1565c0; color: #ffffff; font-weight: bold; }")
        self.statusBar().showMessage("Processing selected lightcurve for periodicy with Lomb-Scargle Periodogram...", 5000)
        QApplication.processEvents()

        with busy_cursor():
            self.ls, self.freq, self.power, self.conf_lev, self.f_list, self.mean_flux, self.stdev_flux = ilia.get_power_spec(
                        self.pmt, self.pmf, sl, nterms=1, m_f=max_f)
        
        self.statusBar().setStyleSheet("")
        self.statusBar().clearMessage()        
        self.statusBar().showMessage("Lomb-Scargle Periodogram complete.", 5000)
        self.statusBar().showMessage(f"File loaded: {self.file_path}")

        self.ax_ls_per.cla()
        self.ax_ls_per.plot(self.freq, self.power, color='blue', marker='.', markersize=2, linestyle='-')
        self.ax_ls_per.plot(self.f_list[:,0], self.f_list[:,1], color='red', marker='o', markersize=5, linestyle='')
        self.ax_ls_per.axhline(y=self.conf_lev, color='r', linestyle='dashed')
        self.ax_ls_per.set_xlabel('frequency')
        self.ax_ls_per.set_ylabel('power')
        self.ax_ls_per.set_xlim([0, np.max(self.f_list)])   
        
        self.canvas_wid.draw_idle()

    def build_pc(self):
        pclim1 = 0.
        pclim2 = 2.
        max_p = min(40.0, 0.95 * float(np.nanmax(self.zmt) - np.nanmin(self.zmt)))
        with busy_cursor():
            self.tls_model = transitleastsquares(self.zmt, self.prf)
            self.res_tls = self.tls_model.power(
                period_min=0.2,
                period_max=max(1.0, max_p),
                n_transits_min=1,
                duration_grid_step=1.05,
                inc=80,
                u=[0.2, 0.0],
                transit_template='grazing'
            )
        self.per, self.per_err, self.tt = self.resolve_eb_period_and_t0(self.zmt, self.prf, self.res_tls)
        self.tt = self.res_tls.T0
    
        self.tls_phase = self.res_tls.model_folded_phase+0.5
        self.tls_model = self.res_tls.model_folded_model
        self.tls_pdur = self.res_tls.duration

        with busy_cursor():
            fi0 = foldAt(self.zmt, self.per, self.tt, sortphase=False, centralzero=False)
        x, y = zip(*sorted(zip(fi0, self.prf)))
    
        fi1 = np.append(np.asarray(x), np.asarray(x)+1)
        self.prf1 = np.append(np.asarray(y), np.asarray(y))

        self.fi = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), fi1))
        self.prf2 = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), self.prf1))
    
        self.secondary_phase = self.calc_sec_phase(self.fi, self.prf2, self.per, self.tls_pdur)
        print('TLS Period = ', self.per, 'TLS Duration = ', self.tls_pdur, 'Epoch2 = ', self.tt)

        self.spl = make_smoothing_spline(self.fi, self.prf2, lam=1e-9)
        self.fspl = self.spl(self.fi)
        
        self.ax_pc.cla()
        self.ax_pc.set_xlabel('Gold-Orange Phase Curve')
        if self.AverMag == 0.:
            self.ax_pc.plot(self.fi, self.prf2, color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.plot(self.fi, self.fspl, 'r-', label='Spline fit')   
            self.ax_pc.set_ylabel('Norm. Flux')
        else:
            self.ax_pc.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Brightness in mag.')
            self.ax_pc.invert_yaxis()
        self.ax_pc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax_pc.yaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.ax_pc.xaxis.set_minor_locator(tck.AutoMinorLocator())
        self.canvas_wid.draw_idle()

        font = QFont("Calibri", 9)
        font.setBold(True)

        val_item = QStandardItem(f"{self.per:,.3f} \u00B1{self.per_err:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(1,1,val_item)
        val_item = QStandardItem(f"{self.tt:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(2,1,val_item)

        val_item = QStandardItem(f"{self.tls_pdur:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(3,1,val_item)
        
    def resolve_eb_period_and_t0(self, time: np.ndarray, flux: np.ndarray, res_tls):
        """
        Resolve orbital period P and true primary minimum T0 for both short-period
        and long-period eccentric eclipsing binaries (where secondary eclipse phase != 0.5
        and secondary duration may differ from primary duration).
        Returns (best_period, best_period_err, best_t0).
        """
        t = np.asarray(time, dtype=float)
        f = np.asarray(flux, dtype=float)
        valid = np.isfinite(t) & np.isfinite(f)
        t, f = t[valid], f[valid]

        p_tls = float(res_tls.period)
        p_err = float(res_tls.period_uncertainty)
        t0_tls = float(res_tls.T0)
        baseline = float(np.nanmax(t) - np.nanmin(t))

        periods = np.asarray(res_tls.periods, dtype=float)
        power = np.asarray(res_tls.power, dtype=float)

        # 1. Test candidate multiples [0.5x, 1x, 2x, 3x] using phase-folded dispersion
        best_p = p_tls
        best_mult = 1.0
        best_score = np.inf

        for mult in (0.5, 1.0, 2.0, 3.0):
            p_cand = p_tls * mult
            if p_cand < 0.2 or p_cand > 0.95 * baseline:
                continue

            near = np.abs(periods - p_cand) <= (0.015 * p_cand)
            if np.any(near):
                p_refined = float(periods[near][int(np.argmax(power[near]))])
            else:
                p_refined = p_cand

            ph = ((t - t0_tls) % p_refined) / p_refined
            n_bins = min(60, max(20, t.size // 15))
            bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
            bin_idx = np.digitize(ph, bin_edges) - 1

            residuals = []
            populated_bins = 0
            for b in range(n_bins):
                in_b = f[bin_idx == b]
                if in_b.size >= 3:
                    populated_bins += 1
                    residuals.append(in_b - np.nanmedian(in_b))

            if populated_bins < max(8, n_bins // 4):
                continue

            res_all = np.concatenate(residuals)
            scatter = float(np.nanstd(res_all))
            score = scatter * (1.0 + 0.015 * (mult - 1.0))

            if score < best_score:
                best_score = score
                best_p = p_refined
                best_mult = mult

        best_p_err = p_err * best_mult

        # 2. Find the TRUE deepest primary minimum across [0, 1) using a narrow sliding median
        #    (prevents wide fixed bins from diluting narrow eccentric primary eclipses)
        ph_full = ((t - t0_tls) % best_p) / best_p
        order = np.argsort(ph_full)
        ph_s = ph_full[order]
        f_s = f[order]

        win = min(7, max(3, f_s.size // 200))
        half_w = win // 2
        f_pad = np.concatenate([f_s[-half_w:], f_s, f_s[:half_w]])
        smooth_min_curve = np.array([
            float(np.nanmedian(f_pad[i:i + win])) for i in range(f_s.size)
        ])

        min_idx = int(np.argmin(smooth_min_curve))
        min_bin_phase = float(ph_s[min_idx])

        # 3. Refine T0 locally within ±0.02 in phase around the deepest minimum
        dphi = ((ph_full - min_bin_phase + 0.5) % 1.0) - 0.5
        core = np.abs(dphi) <= 0.02
        if np.sum(core) >= 3:
            f_core = f[core]
            dphi_core = dphi[core]
            oot_level = float(np.nanpercentile(f, 80.0))
            weights = np.clip(oot_level - f_core, 0.0, None) ** 2
            if np.sum(weights) > 0:
                refined_shift = min_bin_phase + float(np.sum(weights * dphi_core) / np.sum(weights))
            else:
                refined_shift = min_bin_phase + float(dphi_core[int(np.argmin(f_core))])
        else:
            refined_shift = min_bin_phase

        # Anchor best_t0 near the start of the dataset at the exact primary minimum
        t0_shifted = t0_tls + refined_shift * best_p
        n_cycles = np.ceil((float(np.nanmin(t)) - t0_shifted) / best_p)
        best_t0 = float(t0_shifted + n_cycles * best_p)

        return best_p, best_p_err, best_t0

    def rescale(self):

        if None in (self.x0, self.x1, self.y0, self.y1, self.x2, self.x3, self.y2, self.y3):
            QMessageBox.warning(self, "ILIA Warning", "Select both a normal box and a Ctrl box first.")
            return

        t_arr = np.asarray(self.mt, dtype=float)
        f_arr = np.asarray(self.mf, dtype=float)

        keep_mask0 = ((t_arr >= self.x0) & (t_arr <= self.x1)) & ((f_arr >= self.y0) & (f_arr <= self.y1))
        keep_mask1 = ((t_arr >= self.x2) & (t_arr <= self.x3)) & ((f_arr >= self.y2) & (f_arr <= self.y3))

        m_flux0 = np.nanmedian(ma.compressed(f_arr[keep_mask0]))
        m_flux1 = np.nanmedian(ma.compressed(f_arr[keep_mask1]))

        if np.isnan(m_flux0) or np.isnan(m_flux1) or m_flux1 == 0:
            QMessageBox.warning(self, "ILIA Warning", "Selected region has no valid data or zero median flux.")
            return

        sc = m_flux0 / m_flux1
        print(sc)
        time_slice = (t_arr >= self.x2) & (t_arr <= self.x3)
        f_arr[time_slice] *= sc

        self.mf = f_arr.tolist() if isinstance(self.mf, list) else f_arr
        self.draw_tic_lc(self.mt, self.mf)

    def rebuild_pc(self):
        self.ax_pc.cla()
        self.per = self.NewPeriod
        self.tt = self.NewEpoch
        pclim1 = 0.
        pclim2 = 2.
        with busy_cursor():
            fi0 = foldAt(self.zmt, self.per, self.tt, sortphase=False, centralzero=False)
        x, y = zip(*sorted(zip(fi0, self.prf)))
    
        fi1 = np.append(np.asarray(x), np.asarray(x)+1)
        self.prf1 = np.append(np.asarray(y), np.asarray(y))

        self.fi = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), fi1))
        self.prf2 = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), self.prf1))

        self.secondary_phase = self.calc_sec_phase(self.fi, self.prf2, self.per, self.tls_pdur)
        print('TLS Period = ', self.per, 'TLS Duration = ', self.tls_pdur, 'Epoch2 = ', self.tt)        

        self.ax_pc.cla()
        self.ax_pc.set_xlabel('Gold-Orange Phase Curve')
        if self.AverMag == 0.:
            self.ax_pc.plot(self.fi, self.prf2, color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Norm. Flux')
        else:
            self.ax_pc.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Brightness in mag.')
            self.ax_pc.invert_yaxis()
        self.ax_pc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax_pc.yaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.ax_pc.xaxis.set_minor_locator(tck.AutoMinorLocator())
        self.canvas_wid.draw_idle()

        font = QFont("Calibri", 9)
        font.setBold(True)

        val_item = QStandardItem(f"{self.per:,.3f} \u00B1{self.per_err:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(1,1,val_item)
        val_item = QStandardItem(f"{self.tt:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(2,1,val_item)

        val_item = QStandardItem(f"{self.tls_pdur:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(3,1,val_item)

    def double_period(self):
        self.ax_pc.cla()
        self.per = self.per*2
        pclim1 = 0.
        pclim2 = 2.
        with busy_cursor():
            fi0 = foldAt(self.zmt, self.per, self.tt, sortphase=False, centralzero=False)
        x, y = zip(*sorted(zip(fi0, self.prf)))
    
        fi1 = np.append(np.asarray(x), np.asarray(x)+1)
        self.prf1 = np.append(np.asarray(y), np.asarray(y))

        self.fi = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), fi1))
        self.prf2 = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), self.prf1))

        self.secondary_phase = self.calc_sec_phase(self.fi, self.prf2, self.per, self.tls_pdur)
        print('TLS Period = ', self.per, 'TLS Duration = ', self.tls_pdur, 'Epoch2 = ', self.tt)        

        self.ax_pc.cla()
        self.ax_pc.set_xlabel('Gold-Orange Phase Curve')
        if self.AverMag == 0.:
            self.ax_pc.plot(self.fi, self.prf2, color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Norm. Flux')
        else:
            self.ax_pc.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Brightness in mag.')
            self.ax_pc.invert_yaxis()
        self.ax_pc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax_pc.yaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.ax_pc.xaxis.set_minor_locator(tck.AutoMinorLocator())
        self.canvas_wid.draw_idle()

        font = QFont("Calibri", 9)
        font.setBold(True)

        val_item = QStandardItem(f"{self.per:,.3f} \u00B1{self.per_err:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(1,1,val_item)
        val_item = QStandardItem(f"{self.tt:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(2,1,val_item)

        val_item = QStandardItem(f"{self.tls_pdur:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(3,1,val_item)

    def half_period(self):
        self.ax_pc.cla()
        self.per = self.per*0.5
        pclim1 = 0.
        pclim2 = 2.
        with busy_cursor():
            fi0 = foldAt(self.zmt, self.per, self.tt, sortphase=False, centralzero=False)
        x, y = zip(*sorted(zip(fi0, self.prf)))
    
        fi1 = np.append(np.asarray(x), np.asarray(x)+1)
        self.prf1 = np.append(np.asarray(y), np.asarray(y))

        self.fi = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), fi1))
        self.prf2 = ma.compressed(ma.masked_where(np.logical_or(fi1<pclim1, fi1>pclim2), self.prf1))
        self.secondary_phase = self.calc_sec_phase(self.fi, self.prf2, self.per, self.tls_pdur)
        print('TLS Period = ', self.per, 'TLS Duration = ', self.tls_pdur, 'Epoch2 = ', self.tt)         

        self.ax_pc.cla()
        self.ax_pc.set_xlabel('Gold-Orange Phase Curve')
        if self.AverMag == 0.:
            self.ax_pc.plot(self.fi, self.prf2, color='black', marker='.', markersize=1, linestyle='')
            #self.ax_pc.plot(self.tls_phase, self.tls_model, 'r-', markersize=1)
            self.ax_pc.set_ylabel('Norm. Flux')
        else:
            self.ax_pc.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), color='black', marker='.', markersize=1, linestyle='')
            self.ax_pc.set_ylabel('Brightness in mag.')
            self.ax_pc.invert_yaxis()
        self.ax_pc.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax_pc.yaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.ax_pc.xaxis.set_minor_locator(tck.AutoMinorLocator())
        self.canvas_wid.draw_idle()
        
        font = QFont("Calibri", 9)
        font.setBold(True)

        val_item = QStandardItem(f"{self.per:,.3f} \u00B1{self.per_err:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(1,1,val_item)
        val_item = QStandardItem(f"{self.tt:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(2,1,val_item)

        val_item = QStandardItem(f"{self.tls_pdur:,.3f}")
        val_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_item.setEditable(False)
        val_item.setFont(font)
        self.transit_stats.setItem(3,1,val_item)      

    def calc_sec_phase(self, p, f, period, dur):

        p_single = p % 1.0
        num_bins = 1000
        bin_medians, bin_edges, _ = stats.binned_statistic(
            p_single, f, statistic='median', bins=num_bins, range=(0.0, 1.0))
        bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2.0

        valid = np.isfinite(bin_medians)
        if np.sum(valid) < 20:
            print("Warning: Not enough valid bins!")
            return None
        flux_interp = np.interp(bin_centers, bin_centers[valid], bin_medians[valid])

        pri_half_width = (dur / period) * 0.60
        pri_half_width = max(pri_half_width, 0.02)

        peaks, props = signal.find_peaks(-flux_interp, prominence=0.002, distance=10)

        valid_peaks = [
            (pk, props['prominences'][i])
            for i, pk in enumerate(peaks)
            if pri_half_width < bin_centers[pk] < (1.0 - pri_half_width)]

        if not valid_peaks:
            print("Warning: No secondary dip found outside primary mask!")
            return None

        best_pk, best_prom = max(valid_peaks, key=lambda x: x[1])
        secondary_phase = float(bin_centers[best_pk])
        secondary_depth = float(1.0 - flux_interp[best_pk])

        #print(f"Primary mask: [0.000..{pri_half_width:.3f}] & [{1.0-pri_half_width:.3f}..1.000]")
        print(f"Secondary minimum: phase={secondary_phase:.5f}, depth={secondary_depth:.5f}, prom={best_prom:.5f}")

        return secondary_phase

    def process_tic_input(self):
        raw_text = self.ui.lineTIC_Number.text()  
        if not raw_text:
            self.statusBar().showMessage("TIC field is empty. Please enter a valid ID.", 3000)
            return
        else:
            self.tic_number = raw_text 
            self.statusBar().showMessage(f"Changing Star Name to {self.tic_number}...",5000)
            self.statusBar().showMessage(f"File loaded: {self.file_path}")
        self.ui.lineTIC_Number.clearFocus()
        self.canvas_wid.setFocus()
    
    def process_sectors(self):
        raw_text = self.ui.lineSectors.text()  
        self.sectors = raw_text 
        self.statusBar().showMessage(f"Sectors Used {self.sectors}...",5000)
        self.statusBar().showMessage(f"File loaded: {self.file_path}")
        self.ui.lineSectors.clearFocus()
        self.canvas_wid.setFocus()

    def process_avermag(self):
        self.AverMagStr = self.ui.lineAverMag.text()
        self.AverMag = float(self.AverMagStr)
        self.ui.lineAverMag.clearFocus()
        self.canvas_wid.setFocus()

    def process_splinelambda(self):
        self.SplineLambdaStr = self.ui.lineSplineLambda.text()
        self.SplineLambda = float(self.SplineLambdaStr)
        self.statusBar().showMessage(f"Spline Smoothing Lambda: {self.SplineLambdaStr}", 5000)
        self.statusBar().showMessage(f"File loaded: {self.file_path}")
        self.ui.lineSplineLambda.clearFocus()
        self.canvas_wid.setFocus()

    def process_new_period(self):
        self.NewPeriodStr = self.ui.lineNewPeriod.text()
        self.NewPeriod = float(self.NewPeriodStr)
        self.statusBar().showMessage(f"New Period assigned: {self.NewPeriodStr}", 5000)
        self.statusBar().showMessage(f"File loaded: {self.file_path}")
        self.ui.lineNewPeriod.clearFocus()
        self.canvas_wid.setFocus()

    def process_new_epoch(self):
        self.NewEpochStr = self.ui.lineNewEpoch.text()
        self.NewEpoch = float(self.NewEpochStr)
        self.statusBar().showMessage(f"New Epoch assigned: {self.NewEpochStr}", 5000)
        self.statusBar().showMessage(f"File loaded: {self.file_path}")
        self.ui.lineNewEpoch.clearFocus()
        self.canvas_wid.setFocus()
    
    def view_pc(self):
        if getattr(self, 'fi', None) is None or getattr(self, 'prf2', None) is None:
            QMessageBox.warning(self, "ILIA Warning", "Please build Phase Curve first.")
            return
        self.spl = make_smoothing_spline(self.fi, self.prf2, lam=1e-9)
        self.fspl = self.spl(self.fi)

        self.pc_win = QDialog(self)
        self.pc_win.setWindowTitle("ILIA - Detailed Phase Curve View")
        layout = QVBoxLayout(self.pc_win)
        
        self.fig2 = Figure(figsize=(10, 9), constrained_layout=True)
        self.canvas2 = FigureCanvas(self.fig2)
        self.toolbar2 = NavigationToolbar(self.canvas2, self.pc_win)
        layout.addWidget(self.toolbar2)
        layout.addWidget(self.canvas2)

        # Use a single GridSpec so constrained_layout spaces top and bottom rows cleanly
        gs = self.fig2.add_gridspec(2, 2, height_ratios=[1.1, 1.0])
        self.ax = self.fig2.add_subplot(gs[0, :])    # Top full-width phase curve
        self.axp = self.fig2.add_subplot(gs[1, 0])   # Bottom-left primary eclipse
        self.axs = self.fig2.add_subplot(gs[1, 1])   # Bottom-right secondary eclipse
    
        self.ax.set_xlabel('Phase')
        if self.AverMag == 0:
            self.ax.plot(self.fi, self.prf2, 'k.', markersize=3)
            self.ax.plot(self.fi, self.fspl, 'r-', label='Spline fit')
            self.ax.set_ylabel('Norm. Flux')
        else:
            self.ax.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), 'k.', markersize=3, label='TESS data')
            self.ax.plot(self.fi, self.AverMag - 2.5 * np.log10(self.fspl), 'r-', label='Spline fit')
            self.ax.set_ylabel('Brightness in mag.')
            self.ax.invert_yaxis()
        self.ax.legend()
        self.ax.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.ax.xaxis.set_minor_locator(tck.AutoMinorLocator())
        
        txt = f'Phase Curve of TIC {self.tic_number}; Period,[d] = {self.per:7.3f}; Epoch,[BTJD d] = {self.tt+2457000:12.3f}'
        self.ax.title.set_text(txt)

        self.axp.set_xlabel('Phase')
        if self.AverMag == 0:
            self.axp.plot(self.fi, self.prf2, 'k.', markersize=3, label='TESS data')
            self.axp.plot(self.fi, self.fspl, 'r-', label='Spline Smoothing')
            self.axp.set_ylabel('Norm. Flux')
        else:
            self.axp.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), 'k.', markersize=3, label='TESS data')
            self.axp.set_ylabel('Brightness in mag.')
            self.axp.invert_yaxis()
        self.axp.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.axp.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.axp.xaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.axp.set_xlim(0.9, 1.1)
 
        self.axs.set_xlabel('Phase')
        if self.AverMag == 0:
            self.axs.plot(self.fi, self.prf2, 'k.', markersize=3, label='TESS data')
            self.axs.plot(self.fi, self.fspl, 'r-', label='Spline Smoothing')
            self.axs.set_ylabel('Norm. Flux')
        else:
            self.axs.plot(self.fi, self.AverMag-2.5*np.log10(self.prf2), 'k.', markersize=3, label='TESS data')
            self.axs.set_ylabel('Brightness in mag.')
            self.axs.invert_yaxis()
        self.ax.legend()
        self.axs.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.axs.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.axs.xaxis.set_minor_locator(tck.AutoMinorLocator()) 
        self.axs.set_xlim(self.secondary_phase-0.1, self.secondary_phase+0.1)

        self.ax.grid()
        self.axp.grid()
        self.axs.grid()

        self.canvas2.draw()
        self.pc_win.showMaximized()

    def view_lc(self):

        self.spl = make_smoothing_spline(self.zmt, self.zmf, lam=1e-6)
        self.fspl = self.spl(self.zmt)

        self.lc_win = QDialog(self)
        self.lc_win.setWindowTitle("ILIA - Light Curve View")
        layout = QVBoxLayout(self.lc_win)
        
        self.fig3 = Figure(figsize=(10, 9), constrained_layout=True)
        self.canvas3 = FigureCanvas(self.fig3)
        self.toolbar3 = NavigationToolbar(self.canvas3, self.lc_win)
        layout.addWidget(self.toolbar3)
        layout.addWidget(self.canvas3)

        gs = self.fig3.add_gridspec(1, 1)
        self.ax = self.fig3.add_subplot(gs[0, :])

        self.ax.set_xlabel('Time (BJD-2457000), [d]')
        if self.AverMag == 0:
            self.ax.plot(self.zmt, self.zmf, 'k.', markersize=3, label='TESS data')
            self.ax.plot(self.zmt, self.fspl, 'r-', linewidth=1, label='Spline fit')        
            self.ax.set_ylabel('Norm. Flux')
        else:
            self.ax.plot(self.zmt, self.AverMag-2.5*np.log10(self.zmf), 'k.', markersize=3, label='TESS data')
            self.ax.plot(self.zmt, self.AverMag - 2.5 * np.log10(self.fspl), 'r-', label='Spline fit')
            self.ax.set_ylabel('Brightness in mag.')
            self.ax.invert_yaxis()
        self.ax.legend()
        self.ax.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.ax.xaxis.set_minor_locator(tck.AutoMinorLocator())

        txt = f'Light Curve of TIC {self.tic_number}'
        self.ax.title.set_text(txt)

        self.ax.grid()

        self.canvas3.draw()
        self.lc_win.showMaximized()

    def view_pure_lc(self):

        self.spl = make_smoothing_spline(self.zmt, self.prf, lam=1e-6)
        self.fspl = self.spl(self.zmt)

        self.lc_win = QDialog(self)
        self.lc_win.setWindowTitle("ILIA - Light Curve View")
        layout = QVBoxLayout(self.lc_win)
        
        self.fig3 = Figure(figsize=(10, 9), constrained_layout=True)
        self.canvas3 = FigureCanvas(self.fig3)
        self.toolbar3 = NavigationToolbar(self.canvas3, self.lc_win)
        layout.addWidget(self.toolbar3)
        layout.addWidget(self.canvas3)

        gs = self.fig3.add_gridspec(1, 1)
        self.ax = self.fig3.add_subplot(gs[0, :])

        self.ax.set_xlabel('Time (BJD-2457000), [d]')
        if self.AverMag == 0:
            self.ax.plot(self.zmt, self.prf, 'k.', markersize=3, label='TESS data')
            self.ax.plot(self.zmt, self.fspl, 'r-', linewidth=1, label='Spline fit')        
            self.ax.set_ylabel('Norm. Flux')
        else:
            self.ax.plot(self.zmt, self.AverMag-2.5*np.log10(self.prf), 'k.', markersize=3, label='TESS data')
            self.ax.plot(self.zmt, self.AverMag - 2.5 * np.log10(self.fspl), 'r-', label='Spline fit')
            self.ax.set_ylabel('Brightness in mag.')
            self.ax.invert_yaxis()
        self.ax.legend()
        self.ax.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.ax.xaxis.set_minor_locator(tck.AutoMinorLocator())

        txt = f'Light Curve of TIC {self.tic_number}'
        self.ax.title.set_text(txt)

        self.ax.grid()

        self.canvas3.draw()
        self.lc_win.showMaximized()

    def view_pure_puls(self):
        
        t_clean = np.asarray(self.zmt, dtype=float)
        f_clean = np.asarray(self.zmf, dtype=float)

        # Match the exact phase convention used when building self.fi ([-0.5, 0.5) vs [0.0, 1.0))
        if np.nanmin(self.fi) < -0.1:
            phase_t = ((t_clean - float(self.tt) + 0.5 * float(self.per)) % float(self.per)) / float(self.per) - 0.5
        else:
            phase_t = ((t_clean - float(self.tt)) % float(self.per)) / float(self.per)

        # Clamp strictly to [min(self.fi), max(self.fi)] to prevent spline boundary extrapolation
        fi_min, fi_max = float(np.nanmin(self.fi)), float(np.nanmax(self.fi))
        phase_clamped = np.clip(phase_t, fi_min, fi_max)

        # Evaluate unfolded binary model in time domain
        binary_model = np.asarray(self.spl(phase_clamped), dtype=float)
        
        # Scale model to match f_clean units if f_clean is not normalized around 1.0
        f_med = float(np.nanmedian(f_clean))
        spl_med = float(np.nanmedian(binary_model))
        if np.isfinite(f_med) and np.isfinite(spl_med) and spl_med != 0.0:
            if abs(f_med - spl_med) > 0.2 * abs(spl_med):
                binary_model = binary_model * (f_med / spl_med)
                spl_med = f_med                

        # Subtract binary eclipse + proximity variations while preserving the mean flux baseline
        self.puls_time = t_clean.copy()
        self.puls_flux = f_clean - (binary_model - spl_med)
        self.puls_flux_err = (
            np.asarray(self.mf_err, dtype=float).copy()
            if getattr(self, "mf_err", None) is not None else np.zeros_like(self.puls_flux)
        )        
        
        self.fyfit = np.full(len(self.puls_time), 1., dtype=float)
        for freq in self.sf:
            self.fyfit += self.ls.model(self.puls_time, freq)-1.
        #fyfit = self.ls.model(self.puls_time, self.sf)

        self.lc_win = QDialog(self)
        self.lc_win.setWindowTitle("ILIA - Light Curve View")
        layout = QVBoxLayout(self.lc_win)
        
        self.fig3 = Figure(figsize=(10, 9), constrained_layout=True)
        self.canvas3 = FigureCanvas(self.fig3)
        self.toolbar3 = NavigationToolbar(self.canvas3, self.lc_win)
        layout.addWidget(self.toolbar3)
        layout.addWidget(self.canvas3)

        gs = self.fig3.add_gridspec(2, 1)
        self.ax = self.fig3.add_subplot(gs[0, :])
        self.axr = self.fig3.add_subplot(gs[1, :])

        self.axr.set_xlabel('Time (BJD-2457000), [d]')
        if self.AverMag == 0:
            self.ax.plot(self.puls_time, self.puls_flux, 'k-', markersize=3, label='Pulse LC')
            self.ax.plot(self.puls_time, self.fyfit, 'r-', linewidth=1.5, label='LS Pulse fit')
            self.ax.set_ylabel('Norm. Flux')

            self.axr.plot(self.puls_time, self.puls_flux-self.fyfit, 'k-', markersize=3)
            self.axr.set_ylabel('Norm. Flux Residuals')

        else:
            self.ax.plot(self.puls_time, self.AverMag-2.5*np.log10(self.puls_flux), 'k.', markersize=3, label='Pulse LC')
            self.ax.plot(self.pmt, self.AverMag - 2.5 * np.log10(self.yfit), 'r-', linewidth=1.5, label='LS Pulse fit')
            self.ax.set_ylabel('Brightness in mag.')
            self.ax.invert_yaxis()
            
            self.axr.plot(self.puls_time, self.AverMag-2.5*np.log10(self.puls_flux-self.fyfit), 'k-', markersize=3)
            self.axr.set_ylabel('Brightness in mag. Residuals')

        self.ax.legend()
        #self.ax.set_ylim(0.95, 1.01)
        self.ax.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f')) 
        self.ax.yaxis.set_minor_locator(tck.AutoMinorLocator())
        self.ax.xaxis.set_minor_locator(tck.AutoMinorLocator())

        txt = f'Pure Pulsation Light Curve of TIC {self.tic_number}'
        self.ax.title.set_text(txt)
        lines = [
            "Lomb-Scargle Pulsations",
            "ID   Freq (d⁻¹)   Period (d)",
            "----------------------------"]
        for idx, pk in enumerate(self.sf, start=1):
            f_val = float(pk)
            p_val = 1.0 / f_val if f_val > 0 else np.nan
            lines.append(f"f{idx:<2d}  {f_val:9.4f}   {p_val:10.5f}")

        table_str = "\n".join(lines)

        self.ax.text(
            0.985, 0.96, table_str, transform=self.ax.transAxes,
            ha="right", va="top", fontsize=8.5, family="monospace",
            color="#111111",
            bbox=dict(
                boxstyle="round,pad=0.45",
                facecolor="#ffffff",
                edgecolor="#333333",
                linewidth=0.9,
                alpha=0.92),
            zorder=10)

        self.ax.grid()

        self.canvas3.draw()
        self.lc_win.showMaximized()

    def draw_tic_lc(self, t, f):
        self.ax_main_lc.cla()
        self.ax_rb_lc.cla()
        self.ax_go_lc.cla()
        self.ax_ls_per.cla()
        self.ax_ro_res.cla()
        self.ax_rb_res.cla()
        self.ax_pc.cla()

        self.ax_main_lc.plot(t, f, color='black', marker='.', markersize=1, linestyle='')
        self.ax_main_lc.set_xlabel('Time [d]')
        self.ax_main_lc.set_ylabel('Original Norm. Flux')
        text1 = 'TIC ID = {:s}; Sectors: {:s}'
        self.ax_main_lc.text(0, 1.05,  text1.format(self.tic_number, self.sectors), transform=self.ax_main_lc.transAxes)

        zx0 = np.nanmin(t)
        zx1 = np.nanmax(t)
        zx2 = zx0
        zx3 = zx1
        zy0 = np.nanmin(f)
        zy1 = np.nanmax(f)
       # print(zx0, zx1, zx2, zx3)
        self.vline0 = self.ax_main_lc.axvline(x=zx0, color='red')
        self.vline1 = self.ax_main_lc.axvline(x=zx1, color='green')
        self.vline2 = self.ax_main_lc.axvline(x=zx2, color='gold')
        self.vline3 = self.ax_main_lc.axvline(x=zx3, color='orange')
    
        self.hline0 = self.ax_main_lc.axhline(y=zy0, color='blue')
        self.hline1 = self.ax_main_lc.axhline(y=zy1, color='cyan')        
        
        self.x0, self.x1 = zx0, zx1
        self.y0, self.y1 = zy0, zy1
        self.x2, self.x3 = zx2, zx3
        self.y2, self.y3 = zy0, zy1        
        
        self.canvas_wid.draw_idle()
        self.ax_main_lc.grid()
        self.ax_rb_lc.grid()
        self.ax_go_lc.grid()
        self.ax_ls_per.grid()
        self.ax_ro_res.grid()
        self.ax_rb_res.grid()
        self.ax_pc.grid()

    def redraw_main_lc(self):
        self.ax_main_lc.clear()
        self.draw_tic_lc(self.time, self.flux)

    def reload_tic_lc(self):
        if self.file_path:
            self.statusBar().showMessage(f"File loaded: {self.file_path}", 5000)
            print(f"Selected file path for processing: {self.file_path}")

            inlc = pd.read_csv(self.file_path, usecols=['t', 'f', 'f_err'], comment='#')
            self.time = inlc['t'].to_numpy(dtype=float, copy=True)
            self.mt = self.time.copy()
            self.flux = inlc['f'].to_numpy(dtype=float, copy=True)
            self.mf = self.flux.copy()
            self.flux_err = inlc['f_err'].to_numpy(dtype=float, copy=True)
            self.mf_err = self.flux_err.copy()
            self.draw_tic_lc(self.time, self.flux)
        else:
            self.statusBar().showMessage("File selection cancelled.", 3000)

    def _write_lc_table(self, target_path: str):
        outlc = Table()
        outlc['t'] = self.mt
        outlc['f'] = self.mf
        outlc['f_err'] = self.mf_err
        outlc.meta['comments'] = [
            f"TESS TIC ID= {self.tic_number}",
            f"Sectors= {self.sectors}"
        ]
        outlc.write(target_path, format='ascii', delimiter=',', overwrite=True)
        self.file_path = target_path
        self.statusBar().showMessage(f"Light Curve saved: {target_path}", 5000)
    
    def save_lc(self):
        # Guard in case self.file_path is empty or was stored as a list
        if isinstance(self.file_path, (list, tuple)):
            self.file_path = next(iter(self.file_path)) if len(self.file_path) > 0 else ""

        if not self.file_path:
            self.save_lc_as()
            return

        # If multiple sectors were joined, default to Save As so you don't overwrite one single-sector file
        if len(getattr(self, "file_paths", [])) > 1:
            self.save_lc_as()
            return

        self._write_lc_table(self.file_path)

    def save_lc_as(self):
        current_path = (
            next(iter(self.file_path)) if isinstance(self.file_path, (list, tuple)) and len(self.file_path) > 0
            else str(getattr(self, "file_path", "") or "")
        )
        base_dir = os.path.dirname(current_path) if current_path else ""

        clean_tic = str(getattr(self, "tic_number", "")).replace("TIC", "").strip()
        clean_secs = str(getattr(self, "sectors", "")).strip()
        sec_compact = clean_secs.replace(" ", "").replace(",", "_")

        tic_tag = f"TIC_{clean_tic}" if clean_tic else "TIC_unknown"
        sec_tag = f"_s{sec_compact}" if sec_compact else ""
        default_name = f"{tic_tag}{sec_tag}.csv"
        initial_path = os.path.join(base_dir, default_name) if base_dir else default_name

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save Light Curve As", initial_path, "CSV Files (*.csv);;All Files (*)"
        )
        if not save_path:
            return

        # Reset file_paths to this single saved file so subsequent Save overwrites this new file cleanly
        self.file_paths = [save_path]
        self._write_lc_table(save_path)
    
    def run_test_preview(self, spline_model):
        fig = plt.figure(3, figsize=(10,6))
        ax = fig.add_subplot(2, 1, 1)
        axr = fig.add_subplot(2, 1, 2)
        ax.plot(self.mt[self.ix0:self.ix1], self.mf[self.ix0:self.ix1], color='black', marker='.', markersize=5, linestyle='')
        ax.plot(self.mt[self.ix0:self.ix1], spline_model, color='r', linewidth=2, linestyle='-')
        ax.set_xlabel('Time, [d]')
        ax.set_ylabel('Flux')
        ax.yaxis.set_major_formatter(tck.FormatStrFormatter('%6.3f'))
        ax.yaxis.set_minor_locator(tck.AutoMinorLocator())
        ax.xaxis.set_minor_locator(tck.AutoMinorLocator())
        axr.plot(self.mt[self.ix0:self.ix1], self.mf[self.ix0:self.ix1]-spline_model, color='black', marker='.', markersize=5, linestyle='')
        #ax.legend("")       
        txt = 'Detrending by Spline. Lambda = {:7.4f}'
        ax.title.set_text(txt.format(float(self.SplineLambda)))
        plt.grid()
        plt.show(block=False)
        win = fig.canvas.manager.window
        win.showNormal()
        win.raise_()
        win.activateWindow()        

    def ask_user_action(self, fspl, title="ILIA Confirmation", text="Proceed with selected region?"):
        """Shows a 4-button dialog inside MainDashboard and returns which button was clicked."""
        self.msg = QMessageBox(self)
        self.msg.setWindowTitle(title)
        self.msg.setText(text)
        self.msg.setIcon(QMessageBox.Icon.Question)
        self.msg.setWindowModality(Qt.WindowModality.NonModal)

        self.btn_yes = self.msg.addButton(QMessageBox.StandardButton.Yes)
        self.btn_no = self.msg.addButton(QMessageBox.StandardButton.No)
        #btn_cancel = self.msg.addButton(QMessageBox.StandardButton.Cancel)
        btn_test = self.msg.addButton("Test", QMessageBox.ButtonRole.ActionRole)
        
        try:
            btn_test.clicked.disconnect()
        except TypeError:
            pass
        btn_test.clicked.connect(lambda: self.run_test_preview(fspl))

        # Wait here until the dialog closes, while keeping the canvas and Test button active
        loop = QEventLoop(self)
        self.msg.finished.connect(loop.quit)
        self.msg.show()
        loop.exec()

        self.canvas_wid.setFocus()
        clicked = self.msg.clickedButton()

        if clicked == self.btn_yes:
            self.sbttn = "yes"
        elif clicked == self.btn_no:
            self.sbttn = "no"
        else:
            self.sbttn = "cancel"

        self.msg.deleteLater()
        return self.sbttn
   
    def exit_application(self):
        """Executes clean shutdown sequences before closing."""
        print("\nClosing workspace pipelines...")
        print("Process finished safely.")
        
        # This tells the window wrapper to close itself down cleanly
        self.close()

if __name__ == "__main__":
    # Initialize the core Qt application environment framework
    app = QApplication(sys.argv)
    
    # Render the parent UI context frame wrapper object
    main_window = MainDashboard()
    main_window.showMaximized()

    sys.exit(app.exec())
