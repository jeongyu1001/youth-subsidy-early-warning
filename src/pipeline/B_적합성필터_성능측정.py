# -*- coding: utf-8 -*-
"""
적합성 검증 (2차 멘토링 ②단계): 청년 앵커 집합에서 '청년이 핵심 수혜대상'인 사업 vs
'청년이 부수 언급'인 노이즈를 공식 대상태그(CMMN_ATRB_NM)로 구분·측정한다.

- 청년 앵커 = 코퍼스 text에 '청년' 포함(21,772 DDTLBZ_ID). 임베딩/코퍼스 그대로.
- 적합 판정 근거 = 원본의 CMMN_ATRB_NM(공식 대상태그, JSON 배열)에 '청년' 태그 포함 여부.
  · 적합(핵심)  = 공식 태그에 청년 있음
  · 부수(노이즈) = text엔 청년 있으나 공식 태그엔 청년 없음
결과 요약을 콘솔 출력 + 라벨 CSV 저장(적합성_라벨.csv).
"""
import glob
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "Data"
YEARS = [2024, 2025, 2026]


def log(m): print(m, flush=True)


def main():
    # 1) 청년 앵커 집합 (구축_청년군집.prepare와 동일 규칙)
    corpus = pd.read_csv(DATA / "전체사업_코퍼스.csv", dtype=str)
    corpus["text"] = corpus["text"].fillna("")
    youth = corpus[corpus["text"].str.contains("청년")].copy()
    youth = youth.sort_values(["DDTLBZ_ID", "SRC_YEAR"])
    keep = ["DDTLBZ_ID", "DTLBZ_ID", "DDTLBZ_NM", "JRSD_NM", "text", "TGYL_YEAR_BSNS_AMOUNT"]
    progs = youth.groupby("DDTLBZ_ID", as_index=False)[keep].first()
    progs["kw_창업"] = progs["text"].str.contains("창업")
    log(f"[anchor] 청년 앵커(DDTLBZ_ID) {len(progs)}")

    # 2) 원본에서 공식 대상태그(CMMN_ATRB_NM) 회수
    frames = []
    for y in YEARS:
        f = DATA / f"국고보조사업_원본_{y}.csv"
        log(f"[atrb] 로드 {f.name} ...")
        d = pd.read_csv(f, usecols=["DDTLBZ_ID", "CMMN_ATRB_NM"], dtype=str)
        d = d.groupby("DDTLBZ_ID", as_index=False)["CMMN_ATRB_NM"].first()
        frames.append(d)
    atrb = pd.concat(frames, ignore_index=True).groupby("DDTLBZ_ID", as_index=False)["CMMN_ATRB_NM"].first()
    log(f"[atrb] 태그 회수 {len(atrb)} DDTLBZ_ID")

    m = progs.merge(atrb, on="DDTLBZ_ID", how="left")
    m["CMMN_ATRB_NM"] = m["CMMN_ATRB_NM"].fillna("")
    merged = (m["CMMN_ATRB_NM"] != "").mean() * 100
    log(f"[merge] 태그 매칭률 {merged:.1f}% (미매칭은 태그없음 처리)")

    # 3) 적합/부수 판정
    m["tag_youth"] = m["CMMN_ATRB_NM"].str.contains("청년")
    m["tag_startup"] = m["CMMN_ATRB_NM"].str.contains("창업자")
    m["적합"] = m["tag_youth"]
    m["구분"] = m["적합"].map({True: "적합(핵심 청년)", False: "부수(청년 부수언급)"})

    n = len(m)
    n_fit = int(m["적합"].sum())
    n_noise = n - n_fit
    log("\n===== 적합성 결과 =====")
    log(f"청년 앵커 {n} 중")
    log(f"  적합(공식 청년태그 O): {n_fit}  ({n_fit/n*100:.1f}%)")
    log(f"  부수(청년태그 X, 노이즈): {n_noise}  ({n_noise/n*100:.1f}%)")
    log(f"  그중 창업자 태그: {int(m['tag_startup'].sum())} ({m['tag_startup'].mean()*100:.1f}%)")

    # 4) 부처별 노이즈 비율(상위)
    log("\n--- 부처별 부수(노이즈) 비율 (사업 20건 이상) ---")
    g = m.groupby("JRSD_NM").agg(n=("DDTLBZ_ID", "count"), noise=("적합", lambda s: (~s).mean()))
    g = g[g["n"] >= 20].sort_values("noise", ascending=False)
    for jr, r in g.head(12).iterrows():
        log(f"  {str(jr)[:14]:14s} n={int(r['n']):5d}  노이즈 {r['noise']*100:5.1f}%")

    # 5) 부수(노이즈) 사업의 공식 태그 상위(무엇으로 잡혔나)
    log("\n--- 부수 사업들의 실제 공식 대상태그 상위 8 ---")
    noise = m[~m["적합"]]
    for v, c in noise["CMMN_ATRB_NM"].replace("", "(태그없음)").value_counts().head(8).items():
        log(f"  {c:5d}  {str(v)[:60]}")

    # 6) 부수 사업 사례 (청년이 부수언급인 예)
    log("\n--- 부수 사업 사례 6 (사업명 | 부처) ---")
    for _, r in noise.head(6).iterrows():
        log(f"  · {str(r['DDTLBZ_NM'])[:38]:38s} | {r['JRSD_NM']}")

    out = DATA / "적합성_라벨.csv"
    m[["DDTLBZ_ID", "DDTLBZ_NM", "JRSD_NM", "kw_창업", "CMMN_ATRB_NM",
       "tag_youth", "tag_startup", "적합", "구분"]].to_csv(out, index=False, encoding="utf-8-sig")
    log(f"\n[save] {out.name} ({len(m)}건)")


if __name__ == "__main__":
    main()
