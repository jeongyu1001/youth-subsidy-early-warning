# -*- coding: utf-8 -*-
"""
D단계 — 재원흐름 분류 (스키마 D)
작성: 2026-07-16

멘토 Q2: 국비 교부→지방비 매칭=한 사업(공유구조, 중복 아님) vs 독립 병렬편성(중복 후보).
각 사업의 국비(GOVSUBY)·지방비(LOCGOV) 대표연도 값으로 재원유형을 태깅하고,
사업쌍마다 재원관계(공유가능/독립병렬/불명)를 판별한다.

입력: 사업마스터_내역.csv, 사업쌍_C정제.csv
출력: 사업쌍_D재원.csv
"""
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "Data"


def funding_type(gov, loc):
    """국비/지방비 비중으로 재원유형."""
    tot = gov + loc
    if tot <= 0:
        return "불명", 0.0
    loc_share = loc / tot
    if loc_share < 0.05:
        return "국비단독", loc_share
    if loc_share > 0.60:
        return "지방비중심", loc_share
    return "국비+지방비매칭", loc_share


def main():
    d = pd.read_csv(DATA / "사업마스터_내역.csv", dtype=str)
    for c in ["GOVSUBY_대표_억", "LOCGOV_대표_억", "TGYL_대표_억"]:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    prof = {}
    for _, r in d.iterrows():
        ft, ls = funding_type(r["GOVSUBY_대표_억"], r["LOCGOV_대표_억"])
        prof[r["DTLBZ_ID"]] = {"ft": ft, "loc_share": round(ls, 2),
                               "gov": r["GOVSUBY_대표_억"], "loc": r["LOCGOV_대표_억"]}

    print("[전체 457 내역사업 재원유형]")
    print(pd.Series([v["ft"] for v in prof.values()]).value_counts().to_string())

    pr = pd.read_csv(DATA / "사업쌍_C정제.csv", dtype=str)
    pr["cos_sim"] = pd.to_numeric(pr["cos_sim"])
    live = pr["동시중복후보"].isin(["True"]) & pr["C_실질중복후보"].isin(["True"])
    c = pr[live].copy()
    c["_o"] = (c["scope"] == "same_dept").astype(int)
    c = c.sort_values(["_o", "cos_sim"], ascending=[True, False]).reset_index(drop=True)

    rows = []
    for i, r in c.iterrows():
        pa, pb = prof.get(r["DTLBZ_A"], {}), prof.get(r["DTLBZ_B"], {})
        fa, fb = pa.get("ft", "불명"), pb.get("ft", "불명")
        # 재원관계 판별
        if fa == "불명" or fb == "불명":
            rel = "불명"
        elif fa == "지방비중심" or fb == "지방비중심":
            rel = "공유가능(매칭측 존재)"   # 한쪽이 지방비중심 → 중앙-지방 매칭 구성 가능
        elif pa.get("gov", 0) > 0 and pb.get("gov", 0) > 0:
            rel = "독립병렬(중복투입 후보)"    # 둘 다 독립 국비 편성
        else:
            rel = "불명"
        rows.append({
            "쌍ID": i + 1, "scope": "부처간" if r["scope"] == "cross_dept" else "동일부처",
            "유사도": f"{r['cos_sim']:.3f}", "재원관계": rel,
            "사업_A": r["사업_A"], "A_재원": fa, "A_국비억": pa.get("gov", 0), "A_지방비억": pa.get("loc", 0),
            "사업_B": r["사업_B"], "B_재원": fb, "B_국비억": pb.get("gov", 0), "B_지방비억": pb.get("loc", 0),
        })
    out = pd.DataFrame(rows)
    out.to_csv(DATA / "사업쌍_D재원.csv", index=False, encoding="utf-8-sig")

    print("\n[C18 쌍 재원관계 분포]")
    print(out["재원관계"].value_counts().to_string())
    print("\n[쌍별]")
    for _, r in out.iterrows():
        print(f"  쌍{r['쌍ID']} [{r['scope']}] {r['재원관계']}")
        print(f"     A[{r['A_재원']}] 국비{r['A_국비억']:.0f}·지방{r['A_지방비억']:.0f}  {r['사업_A'][:24]}")
        print(f"     B[{r['B_재원']}] 국비{r['B_국비억']:.0f}·지방{r['B_지방비억']:.0f}  {r['사업_B'][:24]}")
    print(f"\n[save] 사업쌍_D재원.csv")


if __name__ == "__main__":
    main()
