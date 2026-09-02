# -*- coding: utf-8 -*-
"""
내부 참조 라벨(193쌍) ↔ 외부 제3평가자(248쌍) 공통 구간 카파 재현 스크립트.
보고서 §5-5-3-1의 표·수치를 그대로 재현한다. 팀원 누구 컴퓨터에서 돌려도
동일한 두 입력 파일만 있으면 같은 숫자가 나와야 한다 — 다르게 나오면 로직이
아니라 입력 파일(날짜/버전)이 다른 것이니 그것부터 확인할 것.

입력 파일 (재정데이터 폴더 바로 밑에 있어야 함):
  1) 라벨링시트_2인검증_2026-07-18.xlsx  (내부 참조 라벨, 193쌍 — 시트 '검토시트')
     * 최종 수정일 2026-07-20 12:01 버전이어야 함. 이보다 오래된 사본이면
       카파가 다르게 나온다(0.6873 vs 0.6989 — #173번 쌍의 조정 여부 차이).
  2) 제3평가자_검증표본_판정완료.csv  (외부 제3평가자, 248쌍, 2026-08-02 최종본)
     * 07-28일자 구버전(제3평가자_판정지_248_외부.xlsx)을 쓰면 안 됨 — 그건
       팀이 "잘못 준 파일"로 확인하고 이미 삭제한 파일이다.

출력: 콘솔에 4개 핵심 카파(제3↔평가자1, 제3↔평가자2, 평가자1↔평가자2[69쌍],
평가자1↔평가자2[합의39쌍] 대비 제3평가자)를 그대로 프린트.
"""
import re
from collections import Counter

import openpyxl
import pandas as pd
from sklearn.metrics import cohen_kappa_score

LABEL_XLSX = "라벨링시트_2인검증_2026-07-18.xlsx"
EVAL_CSV = "제3평가자_검증표본_판정완료.csv"
LABELS = ["별개", "연계", "중복", "보류"]


def norm(s):
    if pd.isna(s):
        return ""
    return re.sub(r"\s+", "", str(s)).strip()


def load_193():
    wb = openpyxl.load_workbook(LABEL_XLSX, data_only=True)
    ws = wb["검토시트"]
    header = [c.value for c in ws[1]]
    rows = [dict(zip(header, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    df = pd.DataFrame(rows)
    df["kA"] = df["사업A"].map(norm)
    df["kB"] = df["사업B"].map(norm)
    df["pairkey"] = df.apply(lambda r: tuple(sorted([r["kA"], r["kB"]])), axis=1)
    return df


def load_248():
    df = pd.read_csv(EVAL_CSV)
    df["kA"] = df["NM_A"].map(norm)
    df["kB"] = df["NM_B"].map(norm)
    df["pairkey"] = df.apply(lambda r: tuple(sorted([r["kA"], r["kB"]])), axis=1)
    return df


def report(a, b, name):
    a = pd.Series(a).astype(str).str.strip()
    b = pd.Series(b).astype(str).str.strip()
    simple = (a.values == b.values).mean()
    k = cohen_kappa_score(a, b, labels=LABELS)
    print(f"[{name}] n={len(a)}  단순일치={simple*100:.1f}%  kappa={k:.3f}")
    return k


def main():
    df193 = load_193()
    df248 = load_248()

    # 193쌍 전체 내부 참조 라벨 카파 (헤드라인 수치)
    j1 = df193["▶판정(평가자1)"]
    j2 = df193["▶판정(평가자2)"]
    print("=== 내부 참조 라벨 193쌍 전체 ===")
    report(j1, j2, "평가자1 vs 평가자2 (193쌍 전체)")
    print()

    # 79행 매칭 -> 모호한 pairkey(같은 pairkey인데 193쪽 라벨이 서로 다른 경우) 제외 -> 69행
    set193 = set(df193["pairkey"])
    matched = df248[df248["pairkey"].isin(set193)].copy()
    print(f"248쌍 중 193쌍과 pairkey 겹치는 행: {len(matched)} (보고서 79행과 일치해야 함)")

    grp = df193.groupby("pairkey")
    lookup, ambiguous = {}, []
    for pk, g in grp:
        s1, s2 = set(g["▶판정(평가자1)"]), set(g["▶판정(평가자2)"])
        if len(s1) > 1 or len(s2) > 1:
            ambiguous.append(pk)
        else:
            lookup[pk] = (list(s1)[0], list(s2)[0])
    print(f"모호한 pairkey(내부 라벨 내에서도 값이 갈림) 제외: {len(ambiguous)}건")

    matched = matched[matched["pairkey"].isin(lookup.keys())].copy()
    matched["j1"] = matched["pairkey"].map(lambda pk: lookup[pk][0])
    matched["j2"] = matched["pairkey"].map(lambda pk: lookup[pk][1])
    matched = matched.rename(columns={"▶판정(별개/연계/중복/보류)": "j3"})
    print(f"최종 분석 대상: {len(matched)}행 (보고서 69쌍과 일치해야 함)")
    print()

    print("=== 공통 구간 3쌍 비교 (69행 기준) ===")
    report(matched["j3"], matched["j1"], "제3평가자 vs 평가자1")
    report(matched["j3"], matched["j2"], "제3평가자 vs 평가자2")
    report(matched["j1"], matched["j2"], "평가자1 vs 평가자2 (69행 부분집합 한정)")
    print()

    print("범주별 사용 빈도(69행):")
    for col, name in [("j3", "제3평가자"), ("j1", "평가자1"), ("j2", "평가자2")]:
        print(f"  {name}: {dict(Counter(matched[col]))}")
    print()

    # 참고용: 평가자1=평가자2 합의 부분집합만 제3평가자와 비교
    agree = matched[matched["j1"] == matched["j2"]]
    print(f"=== 참고 — 평가자1·평가자2 합의 부분집합({len(agree)}행) vs 제3평가자 ===")
    if len(agree) > 0:
        report(agree["j3"], agree["j1"], "제3평가자 vs 합의라벨")
    print("\n주의: 이 합의 부분집합은 대표성이 낮음(쉬운 사례 과대포함 가능) — 참고용으로만 인용.")


if __name__ == "__main__":
    main()
