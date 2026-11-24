"""Acquire the BTS Reporting Carrier On-Time Performance archive for January 2023.

Order of attempts:
  1. A local ZIP at the configured path (manual download is the supported route).
  2. An HTTP download from the official PREZIP URL (often blocked in sandboxes).

Manual step if both fail:
  Open https://www.transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2023_1.zip
  in a browser and save it to data/raw/.

Writes outputs/tables/acquisition_log.csv with file size, SHA-256 and member list.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import urllib.request
import zipfile

import pandas as pd

from common import load_config, p


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def acquire(cfg: dict, try_download: bool = True) -> dict:
    zpath = p(cfg["data"]["bts_zip"])
    status = "local_file"
    if not zpath.exists():
        if not try_download:
            raise FileNotFoundError(f"{zpath} missing. Manual step: download {cfg['data']['bts_url']}")
        try:
            urllib.request.urlretrieve(cfg["data"]["bts_url"], zpath)
            status = "downloaded"
        except Exception as e:  # network blocked etc.
            raise FileNotFoundError(
                f"Download failed ({e}). Manual step: open {cfg['data']['bts_url']} in a browser "
                f"and save it as {zpath}") from e
    with zipfile.ZipFile(zpath) as z:
        members = [(i.filename, i.file_size, f"{i.date_time[0]}-{i.date_time[1]:02d}-{i.date_time[2]:02d}")
                   for i in z.infolist()]
    rec = {
        "source": "BTS Reporting Carrier On-Time Performance (1987-present), 2023-01",
        "url": cfg["data"]["bts_url"], "status": status, "path": str(zpath.relative_to(p())),
        "bytes": zpath.stat().st_size, "sha256": sha256(zpath),
        "members": "; ".join(f"{n} ({s:,} B, {d})" for n, s, d in members),
        "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    pd.DataFrame([rec]).to_csv(p("outputs", "tables", "acquisition_log.csv"), index=False)
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args()
    r = acquire(load_config(a.config), try_download=not a.no_download)
    for k, v in r.items():
        print(f"{k:10s} {v}")
