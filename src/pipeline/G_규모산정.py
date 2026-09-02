"""
G단계(규모 추정) — 청년지원사업 본체(817쌍) 적용.
지금까지 `규모산정_연도규칙_장애인검증.py`로 장애인지원사업(비교군, 379건)에서만 방법론을
검증했고, 정작 우리 표적인 청년지원사업엔 적용한 적이 없었다(2026-07-18 프로젝트 전수 점검에서
발견한 갭). 같은 "②③ 규칙"(팀원 제안, 장애인검증 스크립트 docstring 원문 그대로)을
`Data/조기경보_등급화_결과.csv`(정본 F단계 출력)의 🔴+🟠(133쌍, 규모추정 우선순위 대상)에
적용한다.

규칙(장애인검증과 동일):
  - 2026은 "존재 여부"에만 쓰고 규모(예산) 산정에는 안 쓴다(잠정 데이터라 비례환산 금지).
  - 사업쌍 규모 산정 연도 = 두 사업이 공통으로 존재하는 완료연도(2024/2025) 중 최신.
  - 공통 완료연도가 없으면 "시기분리(승계 가능성)"로 규모 산정에서 제외.
  - 규모는 min(작은 예산)~max(예산 합)의 범위로 제시.

예산은 DTLBZ 단위 대표값(`등급화_조기경보.py`의 budget_estimate()와 동일 원칙 = 연도별 첫값,
합산 아님 — 같은 DTLBZ의 여러 DDTLBZ(공모) 행이 같은 총사업비를 반복 기재하므로 합산하면
중복계산됨)을 그대로 재사용한다.
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd

DATA = "Data"
COMPLETED_YEARS = ["2024", "2025"]  # 2026은 잠정 -> 완료연도 아님


def budget_estimate(m: pd.DataFrame, dtlbz_id: str, year: str) -> float:
    """[실측 수정] 등급화_조기경보.py의 budget_estimate()는 '첫값'(합산 금지) 원칙인데,
    이건 M4(우선순위 정렬용 근사치)엔 괜찮지만 G단계 규모추정엔 안 맞는다 — comp=222로
    직접 검증한 결과 TGYL_YEAR_BSNS_AMOUNT_num은 DDTLBZ(개별 공모=지역별 배정)마다 다른
    실제 배정액이지, DTLBZ 전체가 반복 기재한 총액이 아니었다(실측: comp=222 2024년 A는
    15개 지역 공모에 각각 다른 금액이 배정, 첫 행만 보면 실제 총액의 일부만 잡힘 → 산정불가
    오류 발생). 그래서 G단계는 DTLBZ_ID의 해당 연도 전체 DDTLBZ 공모 배정액을 합산한다."""
    sub = m[(m["SRC_YEAR"] == year) & (m["DTLBZ_ID"] == dtlbz_id)]["TGYL_YEAR_BSNS_AMOUNT_num"].dropna()
    return float(sub.sum()) if len(sub) else 0.0


def year_set(m: pd.DataFrame, dtlbz_id: str) -> set:
    return set(m[m["DTLBZ_ID"] == dtlbz_id]["SRC_YEAR"].unique())


def sizing(m: pd.DataFrame, id_a: str, id_b: str) -> dict:
    ya, yb = year_set(m, id_a), year_set(m, id_b)
    has_2026 = ("2026" in ya) or ("2026" in yb)
    common_completed = (ya & set(COMPLETED_YEARS)) & (yb & set(COMPLETED_YEARS))

    if not common_completed:
        return {
            "구분": "시기분리(승계 가능성, 규모 제외)",
            "산정연도": None, "규모_하한_억": None, "규모_상한_억": None,
            "2026_신규등장(잠정)": has_2026,
        }

    sizing_year = max(common_completed)  # 최신 완료연도 우선(2025>2024)
    budgets = [budget_estimate(m, id_a, sizing_year), budget_estimate(m, id_b, sizing_year)]
    budgets_pos = [b for b in budgets if b > 0]
    if len(budgets_pos) < 2:
        return {
            "구분": "공통연도 있으나 해당연도 예산 0(산정불가)",
            "산정연도": sizing_year, "규모_하한_억": None, "규모_상한_억": None,
            "2026_신규등장(잠정)": has_2026,
        }
    lower = min(budgets_pos) / 1e8
    upper = sum(budgets_pos) / 1e8
    return {
        "구분": "동시존재(공통연도 있음, 규모 산정)",
        "산정연도": sizing_year, "규모_하한_억": round(lower, 2), "규모_상한_억": round(upper, 2),
        "2026_신규등장(잠정)": has_2026,
    }


def main():
    m = pd.read_csv(f"{DATA}\\사업마스터_공모.csv", dtype=str)
    m["TGYL_YEAR_BSNS_AMOUNT_num"] = pd.to_numeric(m["TGYL_YEAR_BSNS_AMOUNT_num"], errors="coerce")

    grade = pd.read_csv(f"{DATA}\\조기경보_등급화_결과.csv", dtype=str)
    hot = grade[grade["등급"].str.contains("적색|주황", na=False)].copy()
    # 쌍 단위 dedup(연도별 중복행 제거) — DTLBZ_ID 쌍이 규모산정의 실제 단위
    hot["pair_key"] = hot.apply(lambda r: frozenset([r["DTLBZ_ID_A"], r["DTLBZ_ID_B"]]), axis=1)
    pairs = hot.drop_duplicates(subset="pair_key")
    print(f"규모추정 대상(🔴+🟠, 쌍 단위 dedup): {len(pairs)}건")

    rows = []
    for _, r in pairs.iterrows():
        res = sizing(m, r["DTLBZ_ID_A"], r["DTLBZ_ID_B"])
        res.update({
            "등급": r["등급"], "NM_A": r["NM_A"], "NM_B": r["NM_B"],
            "DTLBZ_ID_A": r["DTLBZ_ID_A"], "DTLBZ_ID_B": r["DTLBZ_ID_B"],
        })
        rows.append(res)

    result = pd.DataFrame(rows)
    result.to_csv(f"{DATA}\\청년_규모산정_연도규칙적용.csv", index=False, encoding="utf-8-sig")

    print("\n=== 구분별 건수 ===")
    print(result["구분"].value_counts().to_string())

    sized = result[result["구분"] == "동시존재(공통연도 있음, 규모 산정)"]
    print(f"\n=== 규모 산정 가능 {len(sized)}건: 하한/상한 합계 ===")
    print(f"하한 합계: {sized['규모_하한_억'].sum():.1f}억")
    print(f"상한 합계: {sized['규모_상한_억'].sum():.1f}억")

    print(f"\n=== 등급별 규모산정 가능 건수 ===")
    print(pd.crosstab(result["등급"], result["구분"]).to_string())

    print("\n=== 규모 상위 10건 ===")
    pd.set_option("display.max_colwidth", 30)
    print(sized.sort_values("규모_상한_억", ascending=False)
          [["등급", "NM_A", "NM_B", "산정연도", "규모_하한_억", "규모_상한_억"]]
          .head(10).to_string(index=False))

    print(f"\n저장: Data/청년_규모산정_연도규칙적용.csv ({len(result)}행)")


if __name__ == "__main__":
    main()
