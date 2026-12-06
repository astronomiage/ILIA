import numpy as np
import matplotlib
from matplotlib.figure import Figure
from matplotlib.colors import LogNorm, PowerNorm, AsinhNorm, Normalize
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from PySide6.QtWidgets import QDialog, QVBoxLayout


class ZoomLCDialog(QDialog):
    """Separate large interactive plot window for inspecting the extracted LC."""
    def __init__(self, time, flux, flux_err, title="Extracted Lightcurve", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        #self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        layout = QVBoxLayout(self)
        fig = Figure(figsize=(10, 4.5), constrained_layout=True)
        canvas = FigureCanvas(fig)
        toolbar = NavigationToolbar(canvas, self)

        ax = fig.add_subplot(111)
        ax.errorbar(
            time, flux, yerr=flux_err,
            fmt='.', markersize=3, elinewidth=0.6, alpha=0.8, color='#1f77b4', ecolor='gray'
        )
        ax.set_xlabel("Time (BTJD)")
        ax.set_ylabel("Flux (e-/s)")
        ax.set_title(title)
        ax.grid(True, alpha=0.25)

        layout.addWidget(canvas)
        layout.addWidget(toolbar)


def get_image_norm(img, mode: str):
    finite_vals = img[np.isfinite(img)]
    if finite_vals.size == 0:
        return Normalize(vmin=0, vmax=1)

    vmin = np.nanpercentile(finite_vals, 2)
    vmax = np.nanpercentile(finite_vals, 99.5)

    if mode == "Log":
        pos_vals = finite_vals[finite_vals > 0]
        lo = np.nanpercentile(pos_vals, 2) if pos_vals.size else 1e-2
        hi = max(lo * 10, vmax)
        return LogNorm(vmin=lo, vmax=hi)
    elif mode == "Sqrt":
        return PowerNorm(gamma=0.5, vmin=max(0, vmin), vmax=vmax)
    elif mode == "Asinh":
        return AsinhNorm(vmin=vmin, vmax=vmax)
    elif mode == "ZScale (99%)":
        return Normalize(vmin=np.nanpercentile(finite_vals, 5), vmax=np.nanpercentile(finite_vals, 99))
    return Normalize(vmin=vmin, vmax=vmax)

def plot_orientation_arrows(ax, tpf, r0: int, r1: int, c0: int, c1: int):
    """Plot North (N) and East (E) WCS orientation arrows on wTPF_Image."""
    if tpf is None:
        return
    try:
        col_offset = getattr(tpf, "column", 0)
        row_offset = getattr(tpf, "row", 0)
        nx = c1 - c0
        ny = r1 - r0
        x0 = col_offset + c0 + 0.18 * nx
        y0 = row_offset + r0 + 0.18 * ny

        coords = tpf.get_coordinates()
        ra_grid, dec_grid = coords[0], coords[1]

        # Handle both 3D (cadence, row, col) and 2D (row, col) coordinate grids
        if ra_grid.ndim == 3:
            ra00 = float(ra_grid[0, r0, c0])
            dec00 = float(dec_grid[0, r0, c0])
            ra10 = float(ra_grid[0, r0, c1 - 1])
            dec10 = float(dec_grid[0, r0, c1 - 1])
        else:
            ra00 = float(ra_grid[r0, c0])
            dec00 = float(dec_grid[r0, c0])
            ra10 = float(ra_grid[r0, c1 - 1])
            dec10 = float(dec_grid[r0, c1 - 1])

        cosdec = np.cos(np.deg2rad(0.5 * (dec10 + dec00)))
        theta = np.arctan((dec10 - dec00) / (cosdec * (ra00 - ra10)))
        if (ra10 - ra00) < 0.0:
            theta += np.pi

        if abs(np.rad2deg(theta)) < 30:
            x0 -= 0.06 * nx
            y0 -= 0.06 * ny

        arrow_len = max(0.8, 0.12 * min(nx, ny))
        x1, y1 = arrow_len * np.cos(theta), arrow_len * np.sin(theta)
        ax.arrow(x0, y0, x1, y1, head_width=0.2, color="white", zorder=6)
        ax.text(x0 + 1.55 * x1, y0 + 1.55 * y1, "E", color="white", ha="center", va="center", fontsize=9, fontweight="bold", zorder=6)

        theta_n = theta + np.pi / 2.0
        x2, y2 = arrow_len * np.cos(theta_n), arrow_len * np.sin(theta_n)
        ax.arrow(x0, y0, x2, y2, head_width=0.2, color="white", zorder=6)
        ax.text(x0 + 1.55 * x2, y0 + 1.55 * y2, "N", color="white", ha="center", va="center", fontsize=9, fontweight="bold", zorder=6)
    except Exception:
        pass
    
def draw_catalog_stars_on_ax(ax, tpf, catalog_df, bounds, tic_id: str):
    """Project TIC / Gaia stars onto wTPF_Image without covering pixels. Returns (artists, target_mag_str)."""
    artists = []
    target_mag_str = ""
    if catalog_df is None or catalog_df.empty or tpf is None:
        return artists, target_mag_str

    try:
        if hasattr(tpf.wcs, "wcs_world2pix"):
             px_x, px_y = tpf.wcs.wcs_world2pix(
                catalog_df["ra"].values, catalog_df["dec"].values, 0)
        else:
            px_x, px_y = tpf.wcs.all_world2pix(
                catalog_df["ra"].values, catalog_df["dec"].values, 0)        
        col_offset = getattr(tpf, "column", 0)
        row_offset = getattr(tpf, "row", 0)
        cols = np.asarray(px_x) + col_offset
        rows = np.asarray(px_y) + row_offset
    except Exception:
        return artists, target_mag_str

    r0, r1, c0, c1 = bounds
    x_min, x_max = col_offset + c0 - 0.5, col_offset + c1 - 0.5
    y_min, y_max = row_offset + r0 - 0.5, row_offset + r1 - 0.5

    mags = catalog_df["mag"].values
    bands = catalog_df["band"].values if "band" in catalog_df.columns else ["G"] * len(mags)
    sizes = np.clip((19.0 - mags) ** 2.1 * 3.5, 18.0, 260.0)

    target_idx = None
    tpf_ra = getattr(tpf, "ra", None)
    tpf_dec = getattr(tpf, "dec", None)
    if tpf_ra is not None and tpf_dec is not None and np.isfinite(tpf_ra) and np.isfinite(tpf_dec):
        sep = np.hypot(
            (catalog_df["ra"].values - float(tpf_ra)) * np.cos(np.deg2rad(float(tpf_dec))),
            catalog_df["dec"].values - float(tpf_dec)
        ) * 3600.0
        if np.min(sep) < 15.0:
            target_idx = int(np.argmin(sep))

    for idx, (x, y, mag, band, sz) in enumerate(zip(cols, rows, mags, bands, sizes)):
        if idx == target_idx:
            target_mag_str = f"{band}={mag:.2f}"

        if not (x_min <= x <= x_max and y_min <= y <= y_max):
            continue

        if idx == target_idx:
            sc = ax.scatter(
                [x], [y], s=max(sz * 1.4, 140), marker="*",
                facecolor="#ffd60a", edgecolor="black", linewidth=0.9, zorder=8
            )
            artists.append(sc)
        else:
            sc = ax.scatter(
                [x], [y], s=sz, marker="o",
                facecolor="#ff9f1c", edgecolor="black", linewidth=0.7, alpha=0.88, zorder=7
            )
            artists.append(sc)

    return artists, target_mag_str

def compute_systematic_reduction(time, flux_cube, flux_err_cube, aperture_mask, background_mask):
    """Extract aperture LC and perform individual pixel subtraction for systematic reduction."""
    n_ap = int(np.sum(aperture_mask))
    n_bkg = int(np.sum(background_mask)) if background_mask is not None else 0

    if n_ap == 0:
        return (
            np.array([]), np.array([]), np.array([]), None,
            "Left-click = Target Aperture (cyan) | Right-click = Background Pixel (red)"
        )

    ap_flux = flux_cube[:, aperture_mask]
    ap_err = flux_err_cube[:, aperture_mask]

    raw_flux = np.nansum(ap_flux, axis=1)
    raw_err = np.sqrt(np.nansum(ap_err ** 2, axis=1))

    if n_bkg > 0:
        bkg_flux = flux_cube[:, background_mask]
        bkg_err = flux_err_cube[:, background_mask]

        if n_bkg == 1:
            single_bkg = bkg_flux[:, 0]
            single_bkg_err = bkg_err[:, 0]
            sky_per_pix = single_bkg.copy()
            net_flux = raw_flux - (n_ap * single_bkg)
            net_err = np.sqrt(raw_err ** 2 + (n_ap * single_bkg_err) ** 2)
        else:
            finite_rows = np.isfinite(raw_flux) & np.all(np.isfinite(bkg_flux), axis=1)
            if np.sum(finite_rows) > n_bkg + 2:
                bkg_med = np.nanmedian(bkg_flux, axis=0, keepdims=True)
                X_design = np.column_stack([
                    np.ones(len(time)),
                    bkg_flux - bkg_med
                ])
                coeffs, _, _, _ = np.linalg.lstsq(X_design[finite_rows], raw_flux[finite_rows], rcond=None)
                sys_component = X_design[:, 1:] @ coeffs[1:]
                sky_per_pix = sys_component / float(n_ap)
                net_flux = raw_flux - sys_component
                net_err = np.sqrt(raw_err ** 2 + np.nansum((bkg_err * coeffs[1:]) ** 2, axis=1))
            else:
                sky_per_pix = np.nansum(bkg_flux, axis=1) / float(n_bkg)
                net_flux = raw_flux - (n_ap * sky_per_pix)
                net_err = raw_err

        title_str = f"Systematic-Reduced LC ({n_ap} target px [cyan], {n_bkg} bkg px [red])"
    else:
        sky_per_pix = None
        net_flux = raw_flux
        net_err = raw_err
        title_str = f"Aperture LC ({n_ap} target px [cyan] | Right-click pixels in red for bkg reduction)"

    valid = np.isfinite(time) & np.isfinite(net_flux)
    return time[valid], net_flux[valid], net_err[valid], sky_per_pix, title_str


def render_pixel_lc_matrix(fig, time, flux_cube, aperture_mask, background_mask,
                           bounds, peak_t0: float, dt: float, tic_id: str, get_style_fn):
    """Render the transit-window polynomial-detrended pixel LC matrix on `fig`."""
    fig.clear()
    ax_to_pixel = {}
    pixel_to_ax = {}

    r0, r1, c0, c1 = bounds
    n_rows = r1 - r0
    n_cols = c1 - c0
    n_bkg = int(np.sum(background_mask)) if background_mask is not None else 0

    _, _, _, sky_per_pix, _ = compute_systematic_reduction(
        time, flux_cube, np.zeros_like(flux_cube), aperture_mask, background_mask
    )

    if sky_per_pix is not None:
        reduced_cube = flux_cube - sky_per_pix[:, None, None]
    else:
        reduced_cube = flux_cube

    mean_img = np.nanmean(reduced_cube, axis=0)
    sub_bkg = mean_img[r0:r1, c0:c1]
    bkg_min = float(np.nanmin(sub_bkg)) if np.any(np.isfinite(sub_bkg)) else 0.0
    bkg_max = float(np.nanmax(sub_bkg)) if np.any(np.isfinite(sub_bkg)) else 1.0
    bkg_span = max(bkg_max - bkg_min, 1e-6)
    colormap = matplotlib.colormaps["viridis"]

    gs = fig.add_gridspec(n_rows, n_cols, wspace=0.0, hspace=0.0)

    oot_global = (np.abs(peak_t0 - time) < 0.5) & (np.abs(peak_t0 - time) > 0.15)
    if np.sum(oot_global) < 5:
        oot_global = np.abs(peak_t0 - time) < dt

    timemask = (time < peak_t0 + dt) & (time > peak_t0 - dt)
    t_win = time[timemask]

    for i in range(n_rows):
        ii = n_rows - 1 - i
        r = r0 + i
        for j in range(n_cols):
            c = c0 + j
            ax = fig.add_subplot(gs[ii, j])
            ax_to_pixel[ax] = (r, c)
            pixel_to_ax[(r, c)] = ax

            val = mean_img[r, c]
            if np.isfinite(val):
                norm_val = np.clip((val - bkg_min) / bkg_span, 0.0, 1.0)
                ax.set_facecolor(colormap(norm_val))
                linecolor = "k" if norm_val > 0.5 else "w"
                transitcolor = "orangered" if norm_val > 0.5 else "gold"
            else:
                ax.set_facecolor("k")
                linecolor = "w"
                transitcolor = "gold"

            pix_flux = reduced_cube[:, r, c]
            m_oot = np.nanmedian(pix_flux[oot_global]) if np.any(np.isfinite(pix_flux[oot_global])) else np.nanmedian(pix_flux)
            if np.isfinite(m_oot) and m_oot != 0 and t_win.size > 0:
                f_win = pix_flux[timemask] / m_oot
                finite_win = np.isfinite(t_win) & np.isfinite(f_win)
                if np.sum(finite_win) > 4:
                    t_fit = t_win[finite_win]
                    f_fit = f_win[finite_win]
                    try:
                        p = np.poly1d(np.polyfit(t_fit, f_fit, 3))
                        f_flat = f_fit / p(t_fit)
                    except Exception:
                        f_flat = f_fit

                    intr_sub = np.abs(peak_t0 - t_fit) < 0.1
                    ax.plot(t_fit, f_flat, color=linecolor, marker=".", markersize=1.2, lw=0)
                    if np.any(intr_sub):
                        ax.plot(t_fit[intr_sub], f_flat[intr_sub], color=transitcolor, marker=".", markersize=1.4, lw=0)
                    ax.set_xlim(peak_t0 - dt, peak_t0 + dt)

            ax.set_xticks([])
            ax.set_yticks([])

            edge, lw, zo = get_style_fn(r, c, default_edge="#222222")
            for spine in ax.spines.values():
                spine.set_edgecolor(edge)
                spine.set_linewidth(lw)
                spine.set_zorder(zo + 1)

    sky_tag = f" | Sky-Reduced ({n_bkg} bkg px)" if n_bkg > 0 else " | Raw Pixel Flux"
    fig.suptitle(f"TIC {tic_id}, T0 = {peak_t0:.4f} ± {dt:.1f} d{sky_tag}", fontsize=9.5, y=0.98)
    return ax_to_pixel, pixel_to_ax
