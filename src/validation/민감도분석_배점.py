# -*- coding: utf-8 -*-
"""
배점 민감도분석 (2026-07-20, 4차 데이터멘토링 Q1 반영)

멘토(임보연) Q1: "40/35/25는 검증된 배점이 아니라 '초기 가설'. 가중치의 역할은 '뭐가 중요한가'가
아니라 '최저→최고로 바꿨을 때 최종판단이 얼마나 흔들리는가'. 최소 3개 시나리오로 민감도분석 필수.
최상위 후보가 유지되면 '비교적 강건'(그냥 '강건' 금지), 뒤집히면 '배점 의존성 큰 탐색모형'."

이 스크립트는 이미 계산된 정규화 성분(M1 의미·M2 구조·M3 재정, 각 0~1)을 재가중해 3개 시나리오의
총점·점수티어를 다시 계산하고, 상위 후보(검토대상 🟠↑)와 순위가 배점에 얼마나 흔들리는지 잰다.
※ 앵커(점수무관 강제보정)는 배점과 독립이므로 이 분석에서 제외 — '점수 배점의 강건성'만 본다.

입력: Data/조기경보_등급화_결과.csv
출력: Data/민감도분석_배점_결과.csv
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pandas as pd
from itertools import combinations

SCENARIOS = {
    "현행_40_35_25": (0.40, 0.35, 0.25),
    "의미중심_50_30_20": (0.50, 0.30, 0.20),
    "재정중심_30_30_40": (0.30, 0.30, 0.40),
    "구조중심_30_40_30": (0.30, 0.40, 0.30),
}


def score_tier(total, role_sep, reg_overlap, split, purpose):
    """등급화_조기경보.grade_from_score와 동일 게이트/컷 — 앵커만 뺀 순수 점수티어."""
    if role_sep:
        return "⚪"
    if not reg_overlap:
        return "⚪"
    red_gate = (not split) and (not purpose)
    if total >= 75 and red_gate:
        return "🔴"
    if total >= 50:
        return "🟠"
    if total >= 30:
        return "🟡"
    return "🟡"


def main():
    d = pd.read_csv("Data/조기경보_등급화_결과.csv", dtype=str)
    for c in ["M1_의미유사", "M2_구조중첩", "M3_제도재정위험"]:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0)
    b = lambda s: d[s].astype(str).str.strip().isin(["True", "true", "1"])
    role, reg, split, purp = b("역할분리"), b("지역겹침"), b("회계분리(시차)"), b("목적문동일")

    for name, (w1, w2, w3) in SCENARIOS.items():
        tot = 100 * (w1 * d["M1_의미유사"] + w2 * d["M2_구조중첩"] + w3 * d["M3_제도재정위험"])
        d[f"총점__{name}"] = tot.round(1)
        d[f"티어__{name}"] = [score_tier(t, rs, ro, sp, pu)
                              for t, rs, ro, sp, pu in zip(tot, role, reg, split, purp)]

    base = "현행_40_35_25"
    print("=== 시나리오별 점수티어 분포 (앵커 전, 순수 배점 기준) ===")
    for name in SCENARIOS:
        vc = d[f"티어__{name}"].value_counts().reindex(["🔴", "🟠", "🟡", "⚪"]).fillna(0).astype(int).to_dict()
        review = (d[f"티어__{name}"].isin(["🔴", "🟠"])).sum()
        print(f"  {name:20} {vc}  검토대상(🟠↑)={review}")

    print("\n=== 강건성: 현행 대비 티어 변화 & 검토대상 집합 안정성 ===")
    base_review = set(d.index[d[f"티어__{base}"].isin(["🔴", "🟠"])])
    for name in SCENARIOS:
        if name == base:
            continue
        changed = (d[f"티어__{name}"] != d[f"티어__{base}"]).sum()
        rev = set(d.index[d[f"티어__{name}"].isin(["🔴", "🟠"])])
        jac = len(base_review & rev) / len(base_review | rev) if (base_review | rev) else 1.0
        # 순위 상관(총점)
        rho = d[f"총점__{base}"].corr(d[f"총점__{name}"], method="spearman")
        print(f"  {name:20} 티어변경 {changed:3}쌍 | 검토대상 Jaccard {jac:.3f} | 총점 Spearman {rho:.3f}")

    print("\n=== 상위 20위(현행 총점) 후보가 각 시나리오에서도 상위 20 유지되는가 ===")
    top_base = set(d.sort_values(f"총점__{base}", ascending=False).head(20).index)
    for name in SCENARIOS:
        top = set(d.sort_values(f"총점__{name}", ascending=False).head(20).index)
        print(f"  {name:20} 상위20 유지 {len(top_base & top)}/20")

    print("\n=== 헤드라인 comp222(지역산업맞춤형↔지역주도형) 점수티어 (배점 무관해야 방어됨) ===")
    c = d[(d["NM_A"].str.contains("지역산업맞춤형", na=False)) & (d["NM_B"].str.contains("지역주도형", na=False))]
    for _, r in c.iterrows():
        tiers = " / ".join(f"{n.split('_')[0]}:{r[f'티어__{n}']}({r[f'총점__{n}']:.0f})" for n in SCENARIOS)
        print(f"  [{r['year']}] {tiers}")

    keep = ["year", "NM_A", "NM_B", "등급"] + [f"총점__{n}" for n in SCENARIOS] + [f"티어__{n}" for n in SCENARIOS]
    d[keep].to_csv("Data/민감도분석_배점_결과.csv", index=False, encoding="utf-8-sig")
    print("\n저장: Data/민감도분석_배점_결과.csv")


if __name__ == "__main__":
    main()
