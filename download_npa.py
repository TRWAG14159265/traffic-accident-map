#!/usr/bin/env python3
"""Auto-download NPA A1 (12818) and A2 (13139) CSVs from data.gov.tw API into data/raw/."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

DATASETS = {
    "A1": 12818,
    "A2": 13139,
}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def download_dataset(label: str, dataset_id: int, out_dir: Path) -> None:
    meta_url = f"https://data.gov.tw/api/v2/rest/dataset/{dataset_id}"
    req = urllib.request.Request(meta_url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        meta = json.loads(resp.read().decode("utf-8"))

    result = meta.get("result") or {}
    dists = result.get("distribution") or []
    csv_dists = [
        d for d in dists
        if d.get("resourceDownloadUrl") and any(k in str(d.get("resourceFormat") or "").upper() for k in ("CSV", "ZIP"))
    ]
    if not csv_dists and dists:
        csv_dists = [d for d in dists if d.get("resourceDownloadUrl")][:1]

    if not csv_dists:
        print(f"[WARN] {label} ({dataset_id}): 找不到下載網址，請手動至 https://data.gov.tw/dataset/{dataset_id} 下載")
        return

    print(f"[INFO] {label} ({dataset_id}) 共找到 {len(csv_dists)} 個檔案資源")
    for idx, d in enumerate(csv_dists, 1):
        csv_url = d.get("resourceDownloadUrl")
        suffix = f"_{idx}" if len(csv_dists) > 1 else ""
        out_path = out_dir / f"npa_{label}_{dataset_id}{suffix}.csv"
        print(f"[DL {idx}/{len(csv_dists)}] {label} -> {out_path.name}")
        req2 = urllib.request.Request(csv_url, headers=UA)
        with urllib.request.urlopen(req2, timeout=180) as resp:
            data = resp.read()
        out_path.write_bytes(data)
        print(f"[OK] 已儲存 {out_path} ({len(data)/1024/1024:.2f} MB)")


def main() -> int:
    out_dir = Path("data/raw")
    out_dir.mkdir(parents=True, exist_ok=True)
    for label, ds_id in DATASETS.items():
        try:
            download_dataset(label, ds_id, out_dir)
        except Exception as exc:
            print(f"[ERR] {label} ({ds_id}): {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
