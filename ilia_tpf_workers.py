import numpy as np
import pandas as pd
import lightkurve as lk
import astropy.units as u
from astropy.coordinates import SkyCoord
from PySide6.QtCore import QThread, Signal


class TESSCutSearchWorker(QThread):
    finished_search = Signal(object, str)
    error_occurred = Signal(str)

    def __init__(self, tic_name: str):
        super().__init__()
        self.tic_name = tic_name

    def run(self):
        try:
            search_res = lk.search_tesscut(self.tic_name)
            self.finished_search.emit(search_res, self.tic_name)
        except Exception as e:
            self.error_occurred.emit(str(e))


class TESSCutDownloadWorker(QThread):
    finished_download = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, search_item, cutout_size: int):
        super().__init__()
        self.search_item = search_item
        self.cutout_size = cutout_size

    def run(self):
        try:
            tpf = self.search_item.download(cutout_size=self.cutout_size)
            self.finished_download.emit(tpf)
        except Exception as e:
            self.error_occurred.emit(str(e))


class CatalogOverlayWorker(QThread):
    """Query MAST TIC v8 directly (with VizieR Gaia DR3 fallback) for the TPF sky footprint."""
    finished_catalog = Signal(object, str)
    error_occurred = Signal(str)

    def __init__(self, ra_deg: float, dec_deg: float, radius_arcsec: float, mag_limit: float = 18.0):
        super().__init__()
        self.ra_deg = ra_deg
        self.dec_deg = dec_deg
        self.radius_arcsec = radius_arcsec
        self.mag_limit = mag_limit

    def run(self):
        coord = SkyCoord(ra=self.ra_deg * u.deg, dec=self.dec_deg * u.deg, frame="icrs")
        radius = self.radius_arcsec * u.arcsec
        mast_err = ""

        # 1. Primary: Official MAST TESS Input Catalog (TIC v8)
        try:
            from astroquery.mast import Catalogs
            tbl = Catalogs.query_region(coord, radius=radius, catalog="Tic")
            if tbl is not None and len(tbl) > 0:
                rows = []
                for row in tbl:
                    ra_v = float(row["ra"])
                    dec_v = float(row["dec"])
                    mag_v = float(row["Tmag"])
                    if np.isfinite(ra_v) and np.isfinite(dec_v) and np.isfinite(mag_v) and mag_v <= self.mag_limit:
                        rows.append({
                            "id": f"TIC {row['ID']}",
                            "ra": ra_v,
                            "dec": dec_v,
                            "mag": mag_v,
                            "band": "T",
                        })
                if rows:
                    df = pd.DataFrame(rows).sort_values("mag", ascending=True).reset_index(drop=True)
                    self.finished_catalog.emit(df, "TIC v8 (MAST)")
                    return
        except Exception as e:
            mast_err = str(e)

        # 2. Fallback: VizieR Gaia DR3 mirror
        try:
            from astroquery.vizier import Vizier
            v = Vizier(columns=["Source", "RA_ICRS", "DE_ICRS", "Gmag"], row_limit=500)
            v.ROW_LIMIT = 500
            res = v.query_region(coord, radius=radius, catalog="I/355/gaiadr3")
            if res and len(res) > 0:
                tbl = next(iter(res))
                rows = []
                for row in tbl:
                    ra_v = float(row["RA_ICRS"])
                    dec_v = float(row["DE_ICRS"])
                    mag_v = float(row["Gmag"])
                    if np.isfinite(ra_v) and np.isfinite(dec_v) and np.isfinite(mag_v) and mag_v <= self.mag_limit:
                        rows.append({
                            "id": f"Gaia {row['Source']}",
                            "ra": ra_v,
                            "dec": dec_v,
                            "mag": mag_v,
                            "band": "G",
                        })
                if rows:
                    df = pd.DataFrame(rows).sort_values("mag", ascending=True).reset_index(drop=True)
                    self.finished_catalog.emit(df, "Gaia DR3 (VizieR)")
                    return
        except Exception as viz_err:
            self.error_occurred.emit(f"MAST TIC error: {mast_err}\nVizieR Gaia error: {viz_err}")
            return

        if mast_err:
            self.error_occurred.emit(f"MAST TIC error: {mast_err}")
        else:
            self.finished_catalog.emit(pd.DataFrame(columns=["id", "ra", "dec", "mag", "band"]), "TIC v8 (MAST)")
