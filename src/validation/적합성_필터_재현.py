#!/usr/bin/env python
# coding: utf-8
"""정유민 팀 적합성 필터 재현 + 정밀도/재현율 검증 (요청 스펙 그대로 구현)."""

import re
import numpy as np
import pandas as pd
from pathlib import Path

DATA_DIR = Path(".") / "Data"
YEARS = [2024, 2025, 2026]

DEPT_RENAME = {
    "여성가족부": "성평등가족부",
    "환경부": "기후에너지환경부",
    "산업통상자원부": "산업통상부",
}

# ── 0. 전처리 ──────────────────────────────────────────────
year_dfs = []
for year in YEARS:
    df = pd.read_csv(DATA_DIR / f"국고보조사업_원본_{year}.csv", dtype=str, encoding="utf-8-sig")
    df["JRSD_NM"] = df["JRSD_NM"].replace(DEPT_RENAME)
    df_uniq = df.sort_values(["DDTLBZ_ID"]).groupby("DDTLBZ_ID", as_index=False).first()
    print(f"[{year}] 원본 {len(df)}행 → DDTLBZ_ID 유일화 {len(df_uniq)}건")
    year_dfs.append(df_uniq)

combined = pd.concat(year_dfs, ignore_index=True)
programs = combined.sort_values(["DDTLBZ_ID"]).groupby("DDTLBZ_ID", as_index=False).first()
print(f"3개년 결합 후 DDTLBZ_ID 유일화: {len(programs)}건")

for col in ["DDTLBZ_NM", "DTLBZ_NM", "DDTLBZ_BSNS_PURPS_DC", "DTLBZ_BSNS_PURPS_DC",
            "SPORT_CN_DC", "CMMN_ATRB_NM", "SPORT_CND_CN", "SPORT_TRGET_CN"]:
    programs[col] = programs[col].fillna("")

# ── 1. 청년 앵커 ──────────────────────────────────────────
programs["anchor_text"] = (
    programs["DDTLBZ_NM"] + " " + programs["DTLBZ_BSNS_PURPS_DC"] + " "
    + programs["DDTLBZ_BSNS_PURPS_DC"] + " " + programs["SPORT_CN_DC"]
)
anchor_mask = programs["anchor_text"].str.contains("청년", regex=False)
anchor = programs[anchor_mask].copy()
print(f"\n청년 앵커(3개년 통합): {len(anchor)}건")

# ── 2. 적합성 신호 ────────────────────────────────────────
UP = re.compile(r"(\d{1,2})\s*세\s*(?:이하|미만|이내|까지)")
RNG = re.compile(r"(\d{1,2})\s*[~\-∼–]\s*(\d{1,2})\s*세")


def age_le39(s: str) -> bool:
    caps = [int(x) for x in UP.findall(s)] + [int(b) for _, b in RNG.findall(s)]
    return any(15 <= c <= 39 for c in caps)


anchor["s_tag"] = anchor["CMMN_ATRB_NM"].str.contains("청년", regex=False)
anchor["s_name"] = anchor["DDTLBZ_NM"].str.contains("청년", regex=False)
anchor["s_dtl"] = anchor["DTLBZ_NM"].str.contains("청년", regex=False)
anchor["s_cond"] = anchor["SPORT_CND_CN"].str.contains("청년", regex=False) | anchor["SPORT_CND_CN"].apply(age_le39)
anchor["s_adj"] = anchor["CMMN_ATRB_NM"].str.contains("대학생|대학원생|사회초년생", regex=True)

anchor["적합"] = anchor["s_tag"] | anchor["s_name"] | anchor["s_dtl"] | anchor["s_cond"] | anchor["s_adj"]

n_total = len(anchor)
n_fit = anchor["적합"].sum()
n_noise = n_total - n_fit
print(f"적합: {n_fit}건 ({n_fit/n_total*100:.1f}%) / 부수: {n_noise}건 ({n_noise/n_total*100:.1f}%)")

# ── 3. 노이즈 감축 측정 ──────────────────────────────────
tag_only_fit_rate = anchor["s_tag"].sum() / n_total
all_fit_rate = n_fit / n_total
print(f"\n태그만 적합률: {tag_only_fit_rate*100:.1f}% (노이즈 {(1-tag_only_fit_rate)*100:.1f}%)")
print(f"5종 전체 적합률: {all_fit_rate*100:.1f}% (노이즈 {(1-all_fit_rate)*100:.1f}%)")

# ── 결과 저장 (4단계 검증에서 재사용) ──────────────────────
anchor.to_csv(DATA_DIR / "적합성_전체표_재현.csv", index=False, encoding="utf-8-sig")
print(f"\n저장: {DATA_DIR / '적합성_전체표_재현.csv'} ({len(anchor)}건)")