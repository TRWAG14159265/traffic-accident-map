#!/usr/bin/env python3
"""Parse NPA A1/A2 road traffic accident CSVs dropped into data/raw/.

Supports UTF-8-SIG / Big5 / CP950 encodings, auto-deduplicates multi-party rows
for the same crash event, filters 北北基宜桃, and outputs:
- data/cleaned_crashes.parquet
- data/hotspots.json (compact aggregated grid + Top intersections for GitHub Pages)
"""

from __future__ import annotations

import argparse
import io
import json
import re
from pathlib import Path

import pandas as pd

TARGET_CITIES = ("台北市", "新北市", "基隆市", "宜蘭縣", "桃園市")


import zipfile


def read_csv_auto(fp: Path) -> pd.DataFrame:
    raw = fp.read_bytes()
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            csv_members = [
                info for info in zf.infolist()
                if info.filename.lower().endswith(".csv")
                and not any(k in info.filename.lower() for k in ("manifest", "schema", "file.csv"))
            ]
            if not csv_members:
                raise ValueError(f"ZIP 內找不到資料 CSV：{fp} ({zf.namelist()})")
            target = max(csv_members, key=lambda x: x.file_size)
            print(f"  [ZIP] {fp.name} -> {target.filename} ({target.file_size/1024/1024:.2f} MB)")
            raw = zf.read(target.filename)
    for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
        try:
            text = raw.decode(enc)
            df = pd.read_csv(io.StringIO(text), dtype=str, on_bad_lines="skip")
            if len(df.columns) >= 5:
                return df
        except Exception:
            continue
    raise ValueError(f"無法解析 CSV 編碼：{fp}")


def find_col(cols: list[str], patterns: list[str]) -> str | None:
    for pat in patterns:
        for c in cols:
            if re.search(pat, str(c).strip()):
                return c
    return None


def extract_city(loc: str) -> str | None:
    s = str(loc or "").strip().replace("臺", "台")
    for c in TARGET_CITIES:
        if s.startswith(c):
            return c
    return None


def parse_hour(t_str: str) -> int | None:
    digits = re.sub(r"\D", "", str(t_str or ""))
    if len(digits) >= 4:
        hh = int(digits[:2])
        if 0 <= hh <= 23:
            return hh
    return None


def parse_deaths_injuries(val: str) -> tuple[int, int]:
    s = str(val or "")
    md = re.search(r"死亡(\d+)", s)
    mi = re.search(r"受傷(\d+)", s)
    return (int(md.group(1)) if md else 0, int(mi.group(1)) if mi else 0)


def parse_file(fp: Path) -> pd.DataFrame:
    raw = fp.read_bytes()
    csv_blobs: list[tuple[str, bytes]] = []
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for info in zf.infolist():
                low = info.filename.lower()
                if low.endswith(".csv") and not any(k in low for k in ("manifest", "schema", "file.csv")):
                    csv_blobs.append((f"{fp.name}:{info.filename}", zf.read(info.filename)))
            if not csv_blobs:
                print(f"  [SKIP] {fp.name}: ZIP 內找不到資料 CSV")
                return pd.DataFrame()
    else:
        csv_blobs.append((fp.name, raw))

    frames = []
    for label, blob in csv_blobs:
        df = None
        for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
            try:
                text = blob.decode(enc)
                tmp = pd.read_csv(io.StringIO(text), dtype=str, on_bad_lines="skip")
                if len(tmp.columns) >= 5:
                    df = tmp
                    break
            except Exception:
                continue
        if df is None:
            print(f"  [SKIP] {label}: 無法解析編碼")
            continue
        sub = parse_single_df(df, label)
        if not sub.empty:
            frames.append(sub)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def parse_single_df(df: pd.DataFrame, label: str) -> pd.DataFrame:
    cols = [str(c).strip() for c in df.columns]
    df.columns = cols

    col_date = find_col(cols, [r"發生日期", r"發生年度"])
    col_time = find_col(cols, [r"發生時間"])
    col_loc = find_col(cols, [r"發生地點", r"地址"])
    col_lon = find_col(cols, [r"經度", r"GPS經度", r"lon", r"x坐標"])
    col_lat = find_col(cols, [r"緯度", r"GPS緯度", r"lat", r"y坐標"])
    col_di = find_col(cols, [r"死亡受傷人數"])
    col_sev = find_col(cols, [r"事故類別"])
    col_cause = find_col(cols, [r"肇因研判大類別名稱-主要", r"肇因研判子類別名稱-主要", r"主要肇因"])

    if not col_loc or not col_lon or not col_lat:
        print(f"  [SKIP] {label}: 缺少必要欄位（地點/經緯度），目前欄位：{cols[:12]}")
        return pd.DataFrame()

    # Keep only first row per crash event (NPA CSV lists multiple parties per crash)
    out = pd.DataFrame()
    out["date"] = df[col_date].astype(str).str.strip() if col_date else ""
    out["time"] = df[col_time].astype(str).str.strip() if col_time else ""
    out["loc"] = df[col_loc].astype(str).str.strip().str.replace("臺", "台", regex=False)
    out["city"] = out["loc"].map(extract_city)
    out["lon"] = pd.to_numeric(df[col_lon], errors="coerce")
    out["lat"] = pd.to_numeric(df[col_lat], errors="coerce")
    out["cause"] = df[col_cause].fillna("").astype(str).str.strip() if col_cause else ""

    if col_di:
        di = df[col_di].map(parse_deaths_injuries)
        out["deaths"] = di.map(lambda x: x[0])
        out["injuries"] = di.map(lambda x: x[1])
    else:
        out["deaths"] = 0
        out["injuries"] = 0

    default_sev = "A1" if "A1" in label.upper() else "A2"
    if col_sev:
        out["sev"] = df[col_sev].fillna("").astype(str).str.upper().map(lambda s: "A1" if isinstance(s, str) and "A1" in s else "A2")
    elif col_di:
        out["sev"] = out["deaths"].map(lambda d: "A1" if d > 0 else "A2")
    else:
        out["sev"] = default_sev

    out["hour"] = out["time"].map(parse_hour)
    # Filter 北北基宜桃 & valid Taiwan coordinates
    out = out[out["city"].notna() & out["lat"].between(24.2, 25.4) & out["lon"].between(120.8, 122.1)].copy()
    # Deduplicate same crash event
    out = out.drop_duplicates(subset=["date", "time", "loc", "lat", "lon"], keep="first")
    return out.reset_index(drop=True)


def build_hotspots(df: pd.DataFrame, min_a2_grid: int = 3) -> dict:
    # Normalize YYYY-MM & YYYY once
    digits = df["date"].astype(str).str.replace(r"\D", "", regex=True)
    df["ym"] = digits.map(lambda s: f"{s[:4]}-{s[4:6]}" if len(s) >= 6 else "")
    df["year"] = digits.map(lambda s: s[:4] if len(s) >= 4 else "")
    all_yms = sorted([x for x in df["ym"].unique() if re.match(r"^\d{4}-\d{2}$", x)])
    all_years = sorted([x for x in df["year"].unique() if re.match(r"^\d{4}$", x)])

    # 0.001 degree ≈ 100m grid
    df["glat"] = df["lat"].round(3)
    df["glon"] = df["lon"].round(3)

    a1_rows = []
    for _, r in df[df["sev"] == "A1"].iterrows():
        a1_rows.append({
            "city": r["city"], "lat": round(float(r["lat"]), 5), "lon": round(float(r["lon"]), 5),
            "loc": r["loc"], "date": r["date"], "ym": r["ym"],
            "deaths": int(r["deaths"]), "injuries": int(r["injuries"]),
            "cause": r["cause"],
        })

    # Fast vectorized aggregation (no slow per-group Python lambdas on 1M+ rows)
    df["_is_a1"] = (df["sev"] == "A1").astype("int32")
    df["_is_a2"] = (df["sev"] == "A2").astype("int32")
    grp = df.groupby(["city", "glat", "glon"], as_index=False).agg(
        total=("_is_a1", "count"),
        a1=("_is_a1", "sum"),
        a2=("_is_a2", "sum"),
        deaths=("deaths", "sum"),
        injuries=("injuries", "sum"),
    )
    # Extract district per row & exclude official geocoding fallback clusters (>3 distinct districts in one ~100m grid)
    df["_dist"] = (
        df["loc"].astype(str)
        .str.replace(r"^臺", "台", regex=True)
        .str.replace(r"^(台北市|新北市|基隆市|宜蘭縣|桃園市)", "", regex=True)
        .str.extract(r"^([^區鎮鄉市]{1,3}[區鎮鄉市])", expand=False)
        .fillna("")
    )
    dist_nunique = (
        df[df["_dist"].ne("")]
        .groupby(["city", "glat", "glon"], as_index=False)["_dist"]
        .nunique()
        .rename(columns={"_dist": "n_dist"})
    )
    grp = grp.merge(dist_nunique, on=["city", "glat", "glon"], how="left")
    grp["n_dist"] = grp["n_dist"].fillna(0).astype(int)
    fallback_mask = grp["n_dist"] > 3
    fallback_grids = int(fallback_mask.sum())
    fallback_crashes = int(grp.loc[fallback_mask, "total"].sum())
    print(f"  [FILTER] 排除官方預設座標異常集中網格：{fallback_grids} 個（合計 {fallback_crashes:,} 件，混雜 >3 行政區）")

    kept = grp[(grp["a2"] >= min_a2_grid) & (~fallback_mask)].copy()
    df_kept = df.merge(kept[["city", "glat", "glon"]], on=["city", "glat", "glon"], how="inner")

    # Most common location string per kept grid
    loc_counts = df_kept.groupby(["city", "glat", "glon", "loc"], as_index=False).size()
    top_loc = loc_counts.sort_values("size", ascending=False).drop_duplicates(["city", "glat", "glon"])
    kept = kept.merge(top_loc[["city", "glat", "glon", "loc"]], on=["city", "glat", "glon"], how="left")
    kept["loc"] = kept["loc"].fillna("")

    bym_map: dict[tuple, dict[str, list[int]]] = {}
    if not df_kept.empty:
        ym_grp = df_kept.groupby(["city", "glat", "glon", "ym"], as_index=False).agg(
            a1=("_is_a1", "sum"),
            a2=("_is_a2", "sum"),
            d=("deaths", "sum"),
            inj=("injuries", "sum"),
        )
        for r in ym_grp.itertuples(index=False):
            if not r.ym:
                continue
            k = (r.city, r.glat, r.glon)
            bym_map.setdefault(k, {})[r.ym] = [int(r.a1), int(r.a2), int(r.d), int(r.inj)]

    grids = []
    for _, r in kept.iterrows():
        k = (r["city"], r["glat"], r["glon"])
        grids.append({
            "city": r["city"], "lat": float(r["glat"]), "lon": float(r["glon"]),
            "loc": str(r["loc"]), "by_ym": bym_map.get(k, {}),
        })

    # Per-city per-YM totals & hourly stats for instant client-side range filtering
    ym_city_counts: dict[str, dict[str, list[int]]] = {}
    ym_hourly: dict[str, dict[str, list[list[int]]]] = {}
    for c in ["ALL"] + list(TARGET_CITIES):
        sub_c = df if c == "ALL" else df[df["city"] == c]
        ym_city_counts[c] = {}
        ym_hourly[c] = {}
        for ym in all_yms:
            sm = sub_c[sub_c["ym"] == ym]
            a1_n = int((sm["sev"] == "A1").sum())
            a2_n = int((sm["sev"] == "A2").sum())
            ym_city_counts[c][ym] = [a1_n, a2_n, int(sm["deaths"].sum()), int(sm["injuries"].sum())]
            if len(sm) > 0:
                h_a1 = [int(((sm["hour"] == h) & (sm["sev"] == "A1")).sum()) for h in range(24)]
                h_a2 = [int(((sm["hour"] == h) & (sm["sev"] == "A2")).sum()) for h in range(24)]
                ym_hourly[c][ym] = [h_a1, h_a2]

    return {
        "total_crashes": int(len(df)),
        "grid_min_a2": min_a2_grid,
        "fallback_grids": fallback_grids,
        "fallback_crashes": fallback_crashes,
        "date_min": all_yms[0] if all_yms else "",
        "date_max": all_yms[-1] if all_yms else "",
        "yms": all_yms,
        "years": all_years,
        "a1_points": a1_rows,
        "grids": grids,
        "ym_city_counts": ym_city_counts,
        "ym_hourly": ym_hourly,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--out-dir", default="data")
    parser.add_argument("--min-grid", type=int, default=3, help="地圖聚合網格至少幾件 A2 才顯示")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    files = sorted(list(raw_dir.glob("*.csv")) + list(raw_dir.glob("*.zip")))
    if not files:
        print(
            f"[ERR] {raw_dir} 內找不到任何 CSV 檔。\n"
            "請從 data.gov.tw 下載警政署 A1 / A2 道路交通事故 CSV 放到 data\\raw\\：\n"
            "  - 即時 A1：https://data.gov.tw/dataset/12818\n"
            "  - 即時 A2：https://data.gov.tw/dataset/13139\n"
            "  - 或搜尋「傷亡道路交通事故資料」下載年度 CSV（如 113/114 年）"
        )
        return 1

    frames = []
    for fp in files:
        sub = parse_file(fp)
        print(f"  [PARSED] {fp.name}: {len(sub):,} 北北基宜桃事故事件")
        if not sub.empty:
            frames.append(sub)
    if not frames:
        print("[ERR] 所有 CSV 解析結果皆為空。")
        return 1

    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(subset=["date", "time", "loc", "lat", "lon"], keep="first").reset_index(drop=True)
    print(f"[INFO] 合併去重後：{len(df):,} 筆（A1={(df['sev']=='A1').sum():,} / A2={(df['sev']=='A2').sum():,}）")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_dir / "cleaned_crashes.parquet", index=False)

    hotspots = build_hotspots(df, min_a2_grid=args.min_grid)
    (out_dir / "hotspots.json").write_text(json.dumps(hotspots, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] data/hotspots.json ({len(hotspots['grids']):,} grids, {len(hotspots['a1_points']):,} A1 pts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
