# -*- coding: utf-8 -*-
"""
중복수혜 노출도 4단계 (2026-07-20 데이터멘토링 Q3 반영)

멘토(임보연) Q3: "'재원 별도편성'과 '실제 중복수급'은 다른 개념. 수혜자 식별정보·기간·비용항목·
중복금지규정 확인이 필요하며, 없으면 '중복수급'이 아니라 '중복수혜 가능성/노출도'로만 표현.
4단계로 구분: 중복수급 차단확인 / 중복수급 가능 / 정보부족 / 중복수급 확인."

우리 데이터엔 수혜자 식별정보(수급자 데이터)가 비공개라, 멘토 지침대로 명칭을 "중복수혜 노출도"로
제한하고, 실제 확인(4번째 상태)은 판정불가로 둔다. 배제규정 상태 + 지역겹침으로 3단계를 매핑.

입력: Data/조기경보_등급화_결과.csv (배제규정A/B, 지역겹침)
출력: Data/중복수혜노출도_4단계.csv
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd


def combine_excl(a, b):
    s = {str(a).strip(), str(b).strip()}
    if "있음" in s:
        return "있음"
    if "확인불가" in s:
        return "확인불가"
    return "없음"


def exposure(excl, ov):
    # 멘토 4단계에 정직 매핑. 배제규정은 '겹치는 지역 공모'에서만 판정되므로
    # '규정없음+지역비겹침'은 구조적으로 발생 불가 → 3단계만 실측되고, 4번째(실제확인)는
    # 수급자 식별데이터 비공개로 판정불가(항상 0).
    if excl == "있음":
        return "①중복수혜 차단확인(중복금지규정 있음)"
    if excl == "없음" and ov:
        return "②중복수혜 노출가능(규정없음+지역겹침)"
    return "③정보부족(규정 확인불가)"


def main():
    d = pd.read_csv("Data/조기경보_등급화_결과.csv", dtype=str)
    d["ov"] = d["지역겹침"].astype(str).str.strip().isin(["True", "true", "1"])
    d["배제규정_종합"] = [combine_excl(a, b) for a, b in zip(d["배제규정A"], d["배제규정B"])]
    d["중복수혜노출도"] = [exposure(e, o) for e, o in zip(d["배제규정_종합"], d["ov"])]

    out = d[["year", "NM_A", "NM_B", "등급", "배제규정A", "배제규정B", "배제규정_종합",
             "지역겹침", "중복수혜노출도", "DTLBZ_ID_A", "DTLBZ_ID_B"]].copy()
    out.to_csv("Data/중복수혜노출도_4단계.csv", index=False, encoding="utf-8-sig")

    print("=== 중복수혜 노출도 — 멘토 4단계 매핑 (817행) ===")
    print(out["중복수혜노출도"].value_counts().to_string())
    print("④중복수혜 실제확인          0  (수급자 식별데이터 비공개 → 판정불가, 명칭을 '노출도'로 제한)")
    print("\n※ '규정없음+지역비겹침' 상태는 구조적 미발생(배제규정은 겹치는 지역 공모에서만 판정).")
    print("\n=== 🔴🟠 위험쌍 중 노출도 교차 (노출가능이 위험과 겹치나) ===")
    hot = out[out["등급"].str[0].isin(["🔴", "🟠"])]
    print(pd.crosstab(hot["등급"].str[0], hot["중복수혜노출도"]).to_string())
    print("\n저장: Data/중복수혜노출도_4단계.csv")


if __name__ == "__main__":
    main()
