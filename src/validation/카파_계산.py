# -*- coding: utf-8 -*-
"""
2인 라벨링 완료 후 Cohen's κ 계산 (서면 코멘트 §4)

평가자1(팀원B)·평가자2(유민) 라벨링 완료본은 `라벨링/라벨링시트_2인검증_2026-07-18.xlsx`
(팀원이 전달, 2026-07-18 수령) — 최초 배포판(`Data/라벨링시트_2인검증_2026-07-16.xlsx`)에
두 평가자가 각자 원문만 보고 독립 판정을 채워 넣은 결과물.
"""
import pandas as pd
from sklearn.metrics import cohen_kappa_score


def main():
    df = pd.read_excel("라벨링/라벨링시트_2인검증_2026-07-18.xlsx", sheet_name="검토시트")
    filled = df.dropna(subset=["▶판정(평가자1)", "▶판정(평가자2)"])
    n_missing = len(df) - len(filled)
    if n_missing:
        print(f"[주의] 아직 안 채운 쌍 {n_missing}건 — 계산에서 제외")
    if len(filled) < 2:
        print("채워진 쌍이 부족합니다. 라벨링을 먼저 완료하세요.")
        return

    kappa = cohen_kappa_score(filled["▶판정(평가자1)"], filled["▶판정(평가자2)"])
    agree_rate = (filled["▶판정(평가자1)"] == filled["▶판정(평가자2)"]).mean()

    print(f"채점 쌍수: {len(filled)}")
    print(f"단순 일치율: {agree_rate:.1%}")
    print(f"Cohen's kappa: {kappa:.3f}  (목표: 0.7 이상)")

    if kappa < 0.7:
        print("\n[해석] κ가 0.7 미만입니다 — 평가자가 잘못한 게 아니라 판정지침이 모호하다는")
        print("신호로 보고, 아래 불일치 쌍부터 같이 검토해 기준을 다듬으세요.")
        mism = filled[filled["▶판정(평가자1)"] != filled["▶판정(평가자2)"]]
        cols = ["쌍ID", "사업A", "사업B", "▶판정(평가자1)", "▶판정(평가자2)"]
        mism[cols].to_csv("Data/라벨링_불일치쌍.csv", index=False, encoding="utf-8-sig")
        print(f"불일치 {len(mism)}건 저장: Data/라벨링_불일치쌍.csv")


if __name__ == "__main__":
    main()