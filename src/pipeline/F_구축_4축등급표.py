# -*- coding: utf-8 -*-
"""
4축 분리 등급표 (2026-07-20, 4차 데이터멘토링 Q1 반영)

멘토(임보연) Q1: "하나의 총점으로 합치지 말고 4축으로 분리해 등급으로 따로 표현하라 —
①관계유사도 ②중복수혜노출도 ③정책조정필요도 ④근거확신도. (총점 합치면 의미 혼합됨)"

지금 있는 자산으로 만들 수 있는 범위(정직하게):
  ① 관계유사도    = M1_의미유사 (목적·대상·내용 텍스트 임베딩)          — 가능
  ② 중복수혜노출도 = 지역겹침 + 연령겹침 + 중복금지규정(배제규정) 부재   — 부분(3/6: 비용항목·수급자데이터 없음)
  ③ 정책조정필요도 = 부처간 여부(scope) [+ 근거법령 있으면 보정]        — 약함(전달체계·정책공백 없음, 근거법령은 66개만)
  ④ 근거확신도    = 증거확신도 (이미 산정됨)                          — 가능

입력: Data/조기경보_등급화_결과.csv, (라벨링/ or Data/)사업성격카드_457.csv
출력: Data/4축등급표.csv
"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd


def jaccard(a, b):
    sa = set(str(a or "").split("|")); sb = set(str(b or "").split("|"))
    sa.discard(""); sb.discard("")
    if not sa or not sb:
        return None
    return len(sa & sb) / len(sa | sb)


def main():
    d = pd.read_csv("Data/조기경보_등급화_결과.csv", dtype=str)
    d["M1"] = pd.to_numeric(d["M1_의미유사"], errors="coerce").fillna(0)
    d["M3"] = pd.to_numeric(d["M3_제도재정위험"], errors="coerce").fillna(0)  # 1=규정부재(노출↑)/0.5=확인불가/0=규정有
    d["ov"] = d["지역겹침"].astype(str).str.strip().isin(["True", "true", "1"])
    d["부처간"] = ~d["동일부처"].astype(str).str.strip().isin(["True", "true", "1"])

    card_path = "라벨링/사업성격카드_457.csv" if os.path.exists("라벨링/사업성격카드_457.csv") else "Data/사업성격카드_457.csv"
    card = pd.read_csv(card_path, dtype=str).set_index("id")

    def age_ov(a, b):
        if a in card.index and b in card.index:
            j = jaccard(card.loc[a, "연령대"], card.loc[b, "연령대"])
            return None if j is None else (j > 0)
        return None

    # ── 축1: 관계유사도 (M1) ──
    def ax1(m1): return "높음" if m1 >= 0.5 else "보통" if m1 >= 0.2 else "낮음"
    # ── 축2: 중복수혜노출도 (지역+연령+규정부재; 0~3) ──
    def ax2(ov, m3, age):
        s = (1 if ov else 0) + (m3)  # m3: 1/0.5/0
        s += (1 if age is True else 0.5 if age is None else 0)
        return "높음" if s >= 2 else "보통" if s >= 1 else "낮음"
    # ── 축3: 정책조정필요도 (scope 위주) ──
    def ax3(m1, buchgan):
        if m1 < 0.2: return "낮음"
        return "높음" if buchgan else "보통"
    # ── 축4: 근거확신도 (증거확신도 그대로) ──

    rows = []
    for _, r in d.iterrows():
        age = age_ov(r["DTLBZ_ID_A"], r["DTLBZ_ID_B"])
        rows.append({
            "year": r["year"], "NM_A": r["NM_A"], "NM_B": r["NM_B"],
            "①관계유사도": ax1(r["M1"]),
            "②중복수혜노출도": ax2(r["ov"], r["M3"], age),
            "③정책조정필요도": ax3(r["M1"], r["부처간"]),
            "④근거확신도": r["증거확신도"],
            "(참고)기존단일등급": r["등급"],
            "_M1": round(r["M1"], 3), "_지역겹침": "겹침" if r["ov"] else "비겹침",
            "_규정부재(M3)": r["M3"], "_연령겹침": {True: "겹침", False: "비겹침", None: "확인불가"}[age],
            "_scope": "부처간" if r["부처간"] else "동일부처",
        })
    out = pd.DataFrame(rows)
    out.to_csv("Data/4축등급표.csv", index=False, encoding="utf-8-sig")

    LV = {"높음": 3, "보통": 2, "낮음": 1}
    print(f"총 {len(out)}행 (연도별). 4축 분리 등급표 → Data/4축등급표.csv\n")
    for ax in ["①관계유사도", "②중복수혜노출도", "③정책조정필요도", "④근거확신도"]:
        print(f"  {ax}: {out[ax].value_counts().to_dict()}")
    print("\n[2025 기준 상위 — ①관계유사도 높음 & ②노출도 높음 (우선검토)]")
    hi = out[(out["year"] == "2025") & (out["①관계유사도"] == "높음") & (out["②중복수혜노출도"] == "높음")]
    for _, r in hi.head(12).iterrows():
        print(f"  ①{r['①관계유사도']} ②{r['②중복수혜노출도']} ③{r['③정책조정필요도']} ④{r['④근거확신도']} | {r['NM_A'][:20]} ↔ {r['NM_B'][:20]}")
    print("\n저장: Data/4축등급표.csv")


if __name__ == "__main__":
    main()
