# -*- coding: utf-8 -*-
"""
청년 지원사업 적합성 필터 (정식) — 임베딩 없이 규칙·태그 기반으로 노이즈 제거.

청년 나이 상한 = 39세 (팀 확정). '만 N세 미만' = N-1로 처리(=만 40세 미만은 39세 이하와 동일).

파이프라인:
  ① 원본 3개년 → DDTLBZ_ID 유일화(연도별 첫행 → 연도통합 후 첫행) + 부처 개명 통합
  ② 청년 앵커: text(사업명+상세목적+내역목적+지원내용)에 '청년'
  ③ 적합성 5신호(OR): 공식청년태그 / 사업명 / 내역명 / 지원조건(청년·나이≤39) / 인접태그
출력: Data/적합성_전체표.csv (전건 + 신호 + pred_적합)
"""
import re
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "Data"
YEARS = [2024, 2025, 2026]

YOUTH_AGE_MAX = 39  # 청년 나이 상한 (팀 확정)
JRSD_RENAME = {"여성가족부": "성평등가족부", "환경부": "기후에너지환경부", "산업통상자원부": "산업통상부"}
TEXT_FIELDS = ["DDTLBZ_NM", "DTLBZ_BSNS_PURPS_DC", "DDTLBZ_BSNS_PURPS_DC", "SPORT_CN_DC"]
USECOLS = ["DDTLBZ_ID", "DTLBZ_ID", "DTLBZ_NM", "DDTLBZ_NM", "JRSD_NM",
           "DTLBZ_BSNS_PURPS_DC", "DDTLBZ_BSNS_PURPS_DC", "SPORT_CN_DC", "SPORT_CND_CN",
           "SPORT_TRGET_CN", "CMMN_ATRB_NM", "GOVSUBY", "TGYL_YEAR_BSNS_AMOUNT", "BSNSYEAR"]

def log(m): print(m, flush=True)

# 나이 상한 추출 (수정판): 이하/이내/까지 → N,  미만 → N-1,  범위 A~B세 → B
_LE = re.compile(r"(\d{1,2})\s*세\s*(?:이하|이내|까지)")
_LT = re.compile(r"(\d{1,2})\s*세\s*미만")
_RNG = re.compile(r"(\d{1,2})\s*[~\-∼–]\s*(\d{1,2})\s*세")
def age_youth(s, mx=YOUTH_AGE_MAX):
    caps = [int(x) for x in _LE.findall(s)]
    caps += [int(x) - 1 for x in _LT.findall(s)]      # '미만' = N-1
    caps += [int(b) for _, b in _RNG.findall(s)]
    return any(15 <= c <= mx for c in caps)


def main():
    frames = []
    for y in YEARS:
        f = DATA / f"국고보조사업_원본_{y}.csv"
        log(f"[load] {f.name}")
        d = pd.read_csv(f, usecols=USECOLS, dtype=str)
        d = d.sort_values("DDTLBZ_ID").groupby("DDTLBZ_ID", as_index=False).first()
        d["SRC_YEAR"] = y
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["DDTLBZ_ID", "SRC_YEAR"]).groupby("DDTLBZ_ID", as_index=False).first()

    # 부처 개명 통합
    df["JRSD_NM_raw"] = df["JRSD_NM"]
    df["JRSD_NM"] = df["JRSD_NM"].replace(JRSD_RENAME)

    for c in TEXT_FIELDS + ["DTLBZ_NM", "CMMN_ATRB_NM", "SPORT_CND_CN"]:
        df[c] = df[c].fillna("")
    df["text"] = (df["DDTLBZ_NM"] + " " + df["DTLBZ_BSNS_PURPS_DC"] + " "
                  + df["DDTLBZ_BSNS_PURPS_DC"] + " " + df["SPORT_CN_DC"]).str.replace(r"\s+", " ", regex=True)

    anchor = df[df["text"].str.contains("청년")].copy()
    log(f"[anchor] 청년 앵커(DDTLBZ_ID) {len(anchor)}")

    a = anchor
    a["s_tag"] = a["CMMN_ATRB_NM"].str.contains("청년")
    a["s_name"] = a["DDTLBZ_NM"].str.contains("청년")
    a["s_dtl"] = a["DTLBZ_NM"].str.contains("청년")
    a["s_cond"] = a["SPORT_CND_CN"].str.contains("청년") | a["SPORT_CND_CN"].apply(age_youth)
    a["s_adj"] = a["CMMN_ATRB_NM"].str.contains("대학생|대학원생|사회초년생")
    a["pred_적합"] = a["s_tag"] | a["s_name"] | a["s_dtl"] | a["s_cond"] | a["s_adj"]

    n = len(a)
    log(f"[노이즈] 태그만: 적합 {int(a['s_tag'].sum())} ({a['s_tag'].mean()*100:.1f}%) / 부수 {(~a['s_tag']).mean()*100:.1f}%")
    log(f"[노이즈] 5신호: 적합 {int(a['pred_적합'].sum())} ({a['pred_적합'].mean()*100:.1f}%) / 부수 {(~a['pred_적합']).mean()*100:.1f}%")

    out = DATA / "적합성_전체표.csv"
    a.to_csv(out, index=False, encoding="utf-8-sig")
    log(f"[save] {out.name} ({n})")


if __name__ == "__main__":
    main()
