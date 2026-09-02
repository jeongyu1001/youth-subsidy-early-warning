# -*- coding: utf-8 -*-
"""
================================================================================
 사업 마스터 확장 (스키마 A) — 조기경보 시스템 1단계
 작성: 2026-07-15
================================================================================

■ 이 스크립트가 하는 일 (한 문장)
  "적합 청년 사업"의 흩어진 정보를 한 표로 모으고, 지금까지 안 쓰던 필드
  (제외대상·선정기준·사업규모 등)를 원본에서 회수해 붙여, 다음 단계
  (구조화 속성 C · 재원흐름/배제규정 D · 경보 등급 F)가 바로 쓸 수 있는
  '사업 마스터' 두 개를 만든다.

■ 왜 필요한가
  기존 임베딩 코퍼스는 텍스트 4필드(사업명·목적2·지원내용)만 썼다.
  조기경보 등급을 매기려면 '제외대상(중복수혜 방지 규정)', '선정기준',
  '사업규모', '지방비/기타분담' 같은 필드가 있어야 하는데 지금 표에 없다.
  → 원본 45컬럼에서 이 필드들을 회수해 마스터에 붙인다. (새 외부데이터 불필요)

■ 두 개의 단위 (중요 — 헷갈리기 쉬움)
  · 공모(DDTLBZ_ID)  = "한 번의 공고". 같은 사업이 지역·연도별로 여러 건.
                       제외대상·선정기준 같은 텍스트는 이 공고 단위에 붙어 있다.
  · 내역사업(DTLBZ_ID)= "사업 그 자체". 공모 여러 개를 묶은 상위 단위.
                       탐지·통폐합 판단은 이 단위로 한다(지역복제를 접기 위함).
  → 그래서 마스터를 여러 개 만든다:
     ① 사업마스터_공모.csv        : 공모 단위, 3개년 통합(17,382행). 원천 정보를 잃지 않는 원자 테이블.
     ② 사업마스터_내역_{연도}.csv : 내역사업 단위, 연도별로 완전히 분리(2024/2025/2026 각각).
        [중요] DTLBZ_ID는 연도를 넘어 안정적이지 않다([실측] 같은 사업이 연도마다 다른
        DTLBZ_ID를 받는 사례 확인) → 연도를 섞어 DTLBZ_ID로 묶으면 안 된다. 그래서 내역
        마스터는 연도별로 쪼갠다(2024·2025=주분석, 2026=보조참고·잠정치).

■ 각 필드를 '가장 정확한 출처'에서 가져온다
  · 적합성_전체표.csv 에서 : 범위(적합 여부)·적합성 신호·CMMN_ATRB_NM·SPORT_CND_CN
                            ·정규화 부처(JRSD_NM)·GOVSUBY·TGYL·텍스트
  · 전체사업_코퍼스.csv 에서 : text_idx(임베딩 연결키)
  · 국고보조사업_원본_{연도}.csv 에서(이번에 새로 회수) :
       EXCL_TRGET_CN(제외대상), SLCTN_STDR_DC(선정기준),
       DTLBZ_BSNS_SCALE_DC·DDTLBZ_BSNS_SCALE_DC(사업규모 설명),
       ETC_ALOTM(기타분담금), LOCGOV_ALOTM(지방비), SALM(자부담),
       CTPRVN_NM·SIGNGU_NM(시도·시군구)

■ 산출물 (모두 Data/)
  사업마스터_공모.csv, 사업마스터_내역.csv, 사업마스터_회수현황.csv(요약)

■ 이 단계에서 '하지 않는' 것 (다음 단계 몫)
  · 제외대상 텍스트를 파싱해 '배제규정 있음/없음' 판정 → D단계
  · 지원수단(보조/융자)·창업단계 등 구조화 속성 라벨링 → C단계
  · 경보 등급 산정 → F단계 (멘토 답 후)
  여기서는 '회수해서 붙이고, 얼마나 채워졌는지 확인'까지만 한다.
"""

import glob
import re
from pathlib import Path

import numpy as np
import pandas as pd

# ── 경로 ─────────────────────────────────────────────────────────────────────
BASE = Path(__file__).parent
DATA = BASE / "Data"
YEARS = [2024, 2025, 2026]

FIT_CSV = DATA / "적합성_전체표.csv"        # 범위 + 적합성 + CMMN/COND
CORPUS_CSV = DATA / "전체사업_코퍼스.csv"    # text_idx(임베딩 연결)
RAW_PATTERN = "국고보조사업_원본_{}.csv"     # 이번에 필드 회수할 원본

# 원본에서 회수할 컬럼 (지금까지 마스터에 없던 것들)
RECOVER_COLS = [
    "DDTLBZ_ID",              # 조인 키
    "EXCL_TRGET_CN",          # 제외대상 (← 중복수혜 방지 규정이 여기 들어있음)
    "SLCTN_STDR_DC",          # 선정기준
    "DTLBZ_BSNS_SCALE_DC",    # 내역사업 규모 설명
    "DDTLBZ_BSNS_SCALE_DC",   # 상세사업 규모 설명
    "ETC_ALOTM",              # 기타분담금 (예산 6항목 ④ 포함범위용)
    "LOCGOV_ALOTM",           # 지방비 (재원흐름 D용)
    "SALM",                   # 자부담
    "CTPRVN_NM",              # 시도
    "SIGNGU_NM",              # 시군구
]

# 예산 필드(문자→숫자)
BUDGET_COLS = ["TGYL_YEAR_BSNS_AMOUNT", "GOVSUBY", "LOCGOV_ALOTM", "SALM", "ETC_ALOTM"]

# '실질 텍스트가 있다'고 볼 최소 길이 (없음/유/- 같은 껍데기 값 배제용, 휴리스틱)
MIN_RULE_LEN = 10
TRIVIAL = {"", "없음", "해당없음", "해당사항없음", "유", "무", "-", "n/a", "na", ".", "○"}


def log(m):
    print(m, flush=True)


def to_num(s):
    """문자열 예산 → 숫자. 콤마·공백 제거 후 변환, 실패는 0."""
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.strip(),
        errors="coerce",
    ).fillna(0.0)


def has_text(series):
    """실질 텍스트 존재 여부(bool). NaN/껍데기 값은 False."""
    s = series.fillna("").astype(str).str.strip()
    low = s.str.lower()
    return (s.str.len() > 0) & (~low.isin(TRIVIAL))


def has_rule(series):
    """'규정 수준'의 텍스트(길이 MIN_RULE_LEN 이상) 존재 여부."""
    s = series.fillna("").astype(str).str.strip()
    return has_text(series) & (s.str.len() >= MIN_RULE_LEN)


# ── 1) 범위 = 적합 청년 공모 ────────────────────────────────────────────────
def load_scope():
    """적합성 표에서 pred_적합=True 인 공모만 가져온다 (공모 단위 원자 테이블의 뼈대)."""
    a = pd.read_csv(FIT_CSV, dtype=str)
    a = a[a["pred_적합"].isin(["True", "true", "1"])].copy()
    a = a.drop_duplicates("DDTLBZ_ID")  # 공모 1행 보장
    log(f"[1] 적합 공모: {len(a):,}행 / 내역사업 {a['DTLBZ_ID'].nunique()}개")
    return a


# ── 2) 원본에서 미회수 필드 회수 ────────────────────────────────────────────
def recover_from_raw(scope_ids):
    """
    원본 3개년에서 RECOVER_COLS 를 읽어, 범위(scope) 공모만 남긴다.
    같은 DDTLBZ_ID가 여러 행이면 첫 행 사용(코퍼스 구축과 동일 규칙 .first()).
    """
    scope = set(scope_ids)
    frames = []
    for y in YEARS:
        f = DATA / RAW_PATTERN.format(y)
        df = pd.read_csv(f, usecols=RECOVER_COLS, dtype=str, encoding="utf-8-sig")
        before = len(df)
        df = df[df["DDTLBZ_ID"].isin(scope)]
        log(f"[2] 원본 {y}: {before:,}행 → 범위 매칭 {len(df):,}행")
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True)
    raw = raw.sort_values("DDTLBZ_ID").groupby("DDTLBZ_ID", as_index=False).first()
    log(f"[2] 회수 완료: 고유 공모 {len(raw):,}건에 {len(RECOVER_COLS)-1}개 필드 부착")
    return raw


# ── 3) 코퍼스에서 text_idx(임베딩 연결키) ───────────────────────────────────
def load_text_idx():
    """전체사업_코퍼스.csv가 없으면 text_idx 연결을 건너뛴다(핵심 회수 작업엔 불필요).
    [실측 주의] 이 파일이 현재 프로젝트에 존재하지 않아 빈 매핑으로 대체함 —
    이후 임베딩 재사용이 필요해지면 별도로 복구해야 한다."""
    if not CORPUS_CSV.exists():
        log(f"[3] 경고: {CORPUS_CSV.name} 없음 → text_idx 연결 건너뜀(전부 결측 처리)")
        return pd.DataFrame(columns=["DDTLBZ_ID", "text_idx"])
    c = pd.read_csv(CORPUS_CSV, dtype=str, usecols=["DDTLBZ_ID", "text_idx"])
    c = c.groupby("DDTLBZ_ID", as_index=False)["text_idx"].first()
    return c


# ── 4) 공모 마스터 조립 ─────────────────────────────────────────────────────
def build_posting_master():
    fit = load_scope()
    raw = recover_from_raw(fit["DDTLBZ_ID"])
    tix = load_text_idx()

    m = fit.merge(raw, on="DDTLBZ_ID", how="left", suffixes=("", "_raw2"))
    m = m.merge(tix, on="DDTLBZ_ID", how="left")

    # text_idx 매칭률 보고 (임베딩 연결 누락 점검)
    miss = m["text_idx"].isna().sum()
    log(f"[4] text_idx 매칭 {len(m)-miss:,}/{len(m):,} "
        f"({(1-miss/len(m))*100:.1f}%) — 100% 미만이면 임베딩 없는 공모 존재")

    # 예산 숫자화
    for c in BUDGET_COLS:
        if c in m.columns:
            m[c + "_num"] = to_num(m[c])

    # 회수 필드 '채워짐' 플래그 (회수가 실제로 됐는지 검증 + 다음 단계 준비)
    m["has_excl"] = has_text(m["EXCL_TRGET_CN"])          # 제외대상 텍스트 존재
    m["has_excl_rule"] = has_rule(m["EXCL_TRGET_CN"])     # 규정 수준(10자+)
    m["has_slctn"] = has_text(m["SLCTN_STDR_DC"])         # 선정기준 존재
    m["has_scale"] = has_text(m["DTLBZ_BSNS_SCALE_DC"]) | has_text(m["DDTLBZ_BSNS_SCALE_DC"])

    out = DATA / "사업마스터_공모.csv"
    m.to_csv(out, index=False, encoding="utf-8-sig")
    log(f"[4] 저장: {out.name} ({len(m):,}행, {m.shape[1]}열)")
    return m


# ── 5) 내역사업 마스터로 요약(롤업) ─────────────────────────────────────────
def region_scope(n_ctprvn, n_signgu):
    """
    지역 범위 라벨(휴리스틱 [가정]). 공모가 퍼진 시도/시군구 개수로 근사.
    전국형: 시도 8개 이상 / 광역: 시도 1개·시군구 여럿 / 기초: 시군구 1개 / 미상: 지역정보 없음
    (정교화는 다음 단계에서. 여기선 대략적 분류만.)
    """
    if n_ctprvn == 0:
        return "미상/전국추정"
    if n_ctprvn >= 8:
        return "전국형"
    if n_ctprvn == 1 and n_signgu <= 1:
        return "기초"
    if n_ctprvn == 1:
        return "광역"
    return "다지역"


def rollup_to_dtlbz_single_year(m, year):
    """공모 마스터를 '단일 연도 안에서만' DTLBZ_ID로 롤업한다.

    [재설계 2026-07-15, 사용자 지시] 처음엔 "TGYL을 연도별로 나눠 합산"으로 고쳤지만
    (연도복제 버그 1차 수정), 그 뒤 더 근본적인 문제를 발견했다 — DTLBZ_ID 자체가
    연도를 넘어 안정적이지 않다([실측] "청년농업인영농정착지원금"이 2024년엔
    `201808910700436A0004`, 2025년엔 `202508911200300A0001`로 서로 다른 ID를 받음).
    즉 여러 연도를 한 그룹으로 묶으면 같은 사업이 쪼개지거나(ID가 바뀌면 별도 행),
    반대로 우연히 ID가 재사용되면 다른 사업이 합쳐질 위험이 있다.

    → §11-9~11-11(재구축_단일연도_2025.py)의 이미 검증된 전제를 그대로 따른다:
      "단일 연도 안에서는 DTLBZ_ID가 안정적"이라는 전제만 믿고, 연도별로 완전히
      분리된 마스터를 만든다. 연도를 넘나드는 사업 정체성 통합(같은 사업이 몇 해나
      반복되는지)은 이 함수의 책임이 아니다 — 그건 핵심명 정규화 방식
      (`취약청년3그룹_연차지속성.csv`가 쓴 방식)으로 별도 처리한다.
    """
    sy = m[m["SRC_YEAR"] == year]
    if sy.empty:
        log(f"[5-{year}] 해당 연도 데이터 없음 — 건너뜀")
        return pd.DataFrame()

    rows = []
    for did, s in sy.groupby("DTLBZ_ID"):
        n_ctprvn = s["CTPRVN_NM"].dropna().nunique()
        n_signgu = s["SIGNGU_NM"].dropna().nunique()
        rows.append({
            "DTLBZ_ID": did,
            "DTLBZ_NM": s["DTLBZ_NM"].mode().iloc[0] if not s["DTLBZ_NM"].mode().empty else s["DTLBZ_NM"].iloc[0],
            "JRSD_NM": s["JRSD_NM"].mode().iloc[0],                     # 정규화 부처 대표
            "SRC_YEAR": year,
            "n_공모": len(s),
            # 예산: 같은 연도 내 지역(공모) 분할만 합산 — §11-9에서 실측 검증된 정당한 합산
            "TGYL_억": round(s["TGYL_YEAR_BSNS_AMOUNT_num"].sum() / 1e8, 2),
            "GOVSUBY_억": round(s["GOVSUBY_num"].sum() / 1e8, 2),
            "LOCGOV_억": round(s["LOCGOV_ALOTM_num"].sum() / 1e8, 2),
            # 지역
            "n_시도": n_ctprvn, "n_시군구": n_signgu,
            "region_scope": region_scope(n_ctprvn, n_signgu),
            # 공식 대상태그(집합)
            "대상태그": "|".join(sorted({t for t in s["CMMN_ATRB_NM"].dropna().unique()}))[:120],
            # 회수 필드 커버리지 (다음 D단계가 얼마나 쓸 수 있는지)
            "제외대상_보유공모율": round(s["has_excl"].mean(), 3),
            "제외규정_보유공모율": round(s["has_excl_rule"].mean(), 3),
            "선정기준_보유공모율": round(s["has_slctn"].mean(), 3),
            "사업규모_보유공모율": round(s["has_scale"].mean(), 3),
        })
    d = pd.DataFrame(rows).sort_values("TGYL_억", ascending=False).reset_index(drop=True)
    out = DATA / f"사업마스터_내역_{year}.csv"
    d.to_csv(out, index=False, encoding="utf-8-sig")
    log(f"[5-{year}] 저장: {out.name} ({len(d):,}행, {d.shape[1]}열)")
    return d


# ── 6) 회수 현황 요약 ───────────────────────────────────────────────────────
def summarize(m, tables):
    """tables: {"2024": df, "2025": df, "2026": df} — 2024·2025가 주분석, 2026은 보조참고."""
    log("\n" + "=" * 70)
    log(" 사업 마스터 확장 — 회수 현황 요약")
    log("=" * 70)
    log(f"  공모 마스터  : {len(m):,}행  (단위=DDTLBZ_ID, 3개년 통합)")
    for y, d in tables.items():
        tag = "주분석" if y in ("2024", "2025") else "보조참고(잠정, 비례환산 금지)"
        log(f"  내역 마스터 {y}({tag}): {len(d):,}행  (단위=DTLBZ_ID, {y}년 단일)")

    log("\n  [회수 필드 채워짐 비율 — 공모 기준, 3개년 통합]")
    rep = []
    for label, flag in [("제외대상(any)", "has_excl"),
                        ("제외대상(규정 10자+)", "has_excl_rule"),
                        ("선정기준", "has_slctn"),
                        ("사업규모", "has_scale")]:
        rate = m[flag].mean()
        rep.append({"필드": label, "보유공모": int(m[flag].sum()), "비율%": round(rate * 100, 1)})
        log(f"    - {label:22s}: {int(m[flag].sum()):6,}건 ({rate*100:5.1f}%)")

    for y in ("2024", "2025"):
        d = tables.get(y)
        if d is None or d.empty:
            continue
        log(f"\n  [{y}년 — 지역 범위 분포, 내역사업 기준]")
        log(d["region_scope"].value_counts().to_string())
        log(f"\n  [{y}년 — 예산 상위 5 내역사업, 해당 연도 내 합산만]")
        for _, r in d.head(5).iterrows():
            log(f"    {r['TGYL_억']:9,.1f}억  {str(r['JRSD_NM'])[:8]:8s} 공모{int(r['n_공모']):4d}  "
                f"제외규정보유{r['제외규정_보유공모율']*100:3.0f}%  {str(r['DTLBZ_NM'])[:28]}")

    d2026 = tables.get("2026")
    if d2026 is not None and not d2026.empty:
        log(f"\n  [2026년 — 보조참고, 잠정 현황이라 주분석에 넣지 않음]")
        log(f"    {len(d2026):,}개 내역사업 / TGYL 합계 {d2026['TGYL_억'].sum():,.1f}억"
            f" — 2024·2025와 비교 시 반드시 '잠정치'임을 병기할 것")

    pd.DataFrame(rep).to_csv(DATA / "사업마스터_회수현황.csv", index=False, encoding="utf-8-sig")
    log("\n[6] 저장: 사업마스터_회수현황.csv")
    log("=" * 70)


def main():
    m = build_posting_master()
    tables = {}
    for y in ["2024", "2025", "2026"]:
        tables[y] = rollup_to_dtlbz_single_year(m, y)
    summarize(m, tables)
    log("\n[완료] 다음 단계: D(재원흐름·배제규정 태깅)에서 EXCL_TRGET_CN 파싱 착수")
    log("[안내] 연도별 내역 마스터는 사업마스터_내역_2024.csv / _2025.csv / _2026.csv로 분리 저장됨"
        " — 연도를 넘나드는 사업 정체성 통합이 필요하면 DTLBZ_NM 등으로 별도 매칭 단계를 거칠 것"
        "(DTLBZ_ID로 곧바로 합치지 말 것).")


if __name__ == "__main__":
    main()