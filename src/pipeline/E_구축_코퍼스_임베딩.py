# -*- coding: utf-8 -*-
"""
전체 국고보조사업 코퍼스 구축 → 전체 임베딩 → 시드(청년+창업 필터링본) 확장

배경: 청년+창업 키워드 필터만으로는 재현율이 떨어지므로(팀 결정),
전체 원본(3개년, 고유사업 약 55.4만·고유텍스트 약 40.6만)을 임베딩하고
기존 필터링본을 시드로 삼아 (a) 확장 키워드 (b) 임베딩 유사도 두 경로로
분석 대상 후보를 확장한다. 확장분은 반드시 표본 정성 검증 후 확정할 것.

단계별 실행 (중단 후 재실행하면 완료된 단계는 캐시를 재사용):
  python 구축_코퍼스_시드확장.py --stage corpus   # 1) 3개년 통합 사업 코퍼스 구축
  python 구축_코퍼스_시드확장.py --stage embed    # 2) 고유 텍스트 전체 임베딩 (GPU 자동 감지)
  python 구축_코퍼스_시드확장.py --stage expand   # 3) 시드 확장 → 후보 목록 산출
  python 구축_코퍼스_시드확장.py                   # --stage all (기본): 1→2→3 순차 실행

필요 패키지: pandas, numpy, sentence-transformers (torch 포함)
  pip install pandas numpy sentence-transformers

산출물 (모두 Data/ 안):
  전체사업_코퍼스.csv        고유 사업(DDTLBZ_ID) 단위 3개년 통합 (텍스트+예산+부처)
  코퍼스_고유텍스트.csv      임베딩 대상 고유 텍스트와 인덱스 매핑
  코퍼스_임베딩_partNNN.npy  임베딩 샤드(5만 건 단위, 재개 가능)
  분석대상_확장후보.csv      시드/키워드/유사도 경로별 후보 + 유사도 점수
  확장_유사도분포.csv        비시드 사업의 시드 최대유사도 분포(임계값 결정용)
"""
import argparse
import glob
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "Data"
YEARS = [2024, 2025, 2026]

USECOLS = [
    "DDTLBZ_ID", "DTLBZ_ID", "DTLBZ_NM", "DDTLBZ_NM", "JRSD_NM",
    "DTLBZ_BSNS_PURPS_DC", "DDTLBZ_BSNS_PURPS_DC", "SPORT_CN_DC", "SPORT_TRGET_CN",
    "TGYL_YEAR_BSNS_AMOUNT", "GOVSUBY", "LOCGOV_ALOTM", "SALM",
    "CTPRVN_NM", "SIGNGU_NM", "BSNSYEAR",
]
TEXT_FIELDS = ["DDTLBZ_NM", "DTLBZ_BSNS_PURPS_DC", "DDTLBZ_BSNS_PURPS_DC", "SPORT_CN_DC"]

CORPUS_CSV = DATA / "전체사업_코퍼스.csv"
UNIQ_TEXT_CSV = DATA / "코퍼스_고유텍스트.csv"
EMB_SHARD_PATTERN = str(DATA / "코퍼스_임베딩_part{:03d}.npy")
SHARD_SIZE = 50_000
MODEL_NAME = "snunlp/KR-SBERT-V40K-klueNLI-augSTS"

# 확장 키워드 (청년 관련 + 사업 영역). 필요 시 수정 — 수정하면 보고할 것.
KW_YOUTH = ["청년"]  # '청소년'은 대상이 달라 의도적으로 제외
KW_DOMAIN = ["창업", "창직", "스타트업", "벤처", "일자리", "고용", "취업", "일경험", "구직", "인턴"]


def log(msg):
    print(msg, flush=True)


def build_text(df):
    t = None
    for f in TEXT_FIELDS:
        col = df[f].fillna("").astype(str).str.strip()
        t = col if t is None else t + " " + col
    return t.str.replace(r"\s+", " ", regex=True).str.strip()


# ---------- stage 1: corpus ----------
def stage_corpus():
    if CORPUS_CSV.exists() and UNIQ_TEXT_CSV.exists():
        log(f"[corpus] 캐시 존재 → 건너뜀: {CORPUS_CSV.name}")
        return
    frames = []
    for y in YEARS:
        f = DATA / f"국고보조사업_원본_{y}.csv"
        log(f"[corpus] 로드: {f.name}")
        df = pd.read_csv(f, usecols=USECOLS, dtype=str)
        u = df.sort_values("DDTLBZ_ID").groupby("DDTLBZ_ID", as_index=False).first()
        u["SRC_YEAR"] = y
        frames.append(u)
        log(f"[corpus] {y}: {len(df)}행 → 고유사업 {len(u)}")
    corpus = pd.concat(frames, ignore_index=True)
    corpus["text"] = build_text(corpus)
    corpus = corpus[corpus["text"].str.len() > 0].reset_index(drop=True)

    uniq = corpus[["text"]].drop_duplicates().reset_index(drop=True)
    uniq["text_idx"] = uniq.index
    corpus = corpus.merge(uniq, on="text", how="left")

    corpus.to_csv(CORPUS_CSV, index=False, encoding="utf-8-sig")
    uniq.to_csv(UNIQ_TEXT_CSV, index=False, encoding="utf-8-sig")
    log(f"[corpus] 저장: 사업 {len(corpus)}건, 고유텍스트 {len(uniq)}건")


# ---------- stage 2: embed ----------
def stage_embed(batch_size):
    uniq = pd.read_csv(UNIQ_TEXT_CSV, dtype={"text": str, "text_idx": int})
    texts = uniq["text"].fillna("").tolist()
    n = len(texts)
    n_shards = (n + SHARD_SIZE - 1) // SHARD_SIZE

    from sentence_transformers import SentenceTransformer
    import torch
    device = "cuda" if torch.cuda.is_available() else ("mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
    log(f"[embed] 장치: {device} / 고유텍스트 {n}건 / 샤드 {n_shards}개")
    model = None

    for s in range(n_shards):
        out = Path(EMB_SHARD_PATTERN.format(s))
        lo, hi = s * SHARD_SIZE, min((s + 1) * SHARD_SIZE, n)
        if out.exists():
            arr = np.load(out)
            if arr.shape[0] == hi - lo:
                log(f"[embed] 샤드 {s} 캐시 존재({arr.shape[0]}건) → 건너뜀")
                continue
        if model is None:
            model = SentenceTransformer(MODEL_NAME, device=device)
        log(f"[embed] 샤드 {s} ({lo}~{hi}) 계산 중...")
        emb = model.encode(texts[lo:hi], batch_size=batch_size,
                           show_progress_bar=True, normalize_embeddings=True)
        np.save(out, emb.astype(np.float32))
        log(f"[embed] 샤드 {s} 저장: {out.name}")
    log("[embed] 완료")


def load_embeddings():
    shards = sorted(glob.glob(str(DATA / "코퍼스_임베딩_part*.npy")))
    if not shards:
        log("[오류] 임베딩 샤드가 없습니다. --stage embed 먼저 실행하세요.")
        sys.exit(1)
    return np.concatenate([np.load(s) for s in shards], axis=0)


# ---------- stage 3: expand ----------
def stage_expand(sim_threshold):
    corpus = pd.read_csv(CORPUS_CSV, dtype=str)
    corpus["text_idx"] = corpus["text_idx"].astype(int)
    emb = load_embeddings()
    log(f"[expand] 코퍼스 {len(corpus)}건 / 임베딩 {emb.shape}")

    # 시드 = 기존 청년+창업 필터링본의 DDTLBZ_ID
    seed_ids = set()
    for y in YEARS:
        f = DATA / f"국고보조사업_청년창업필터링_{y}.csv"
        s = pd.read_csv(f, usecols=["DDTLBZ_ID"], dtype=str)
        seed_ids.update(s["DDTLBZ_ID"].dropna())
    corpus["is_seed"] = corpus["DDTLBZ_ID"].isin(seed_ids)
    n_seed_in = corpus["is_seed"].sum()
    log(f"[expand] 시드 ID {len(seed_ids)}개 중 코퍼스 매칭 {n_seed_in}건 "
        f"(매칭률 {n_seed_in / max(len(seed_ids), 1) * 100:.1f}% — 100% 미만이면 보고할 것)")

    # 경로 A: 키워드 확장 (청년 키워드 AND 영역 키워드)
    txt = corpus["text"].fillna("")
    corpus["kw_youth"] = txt.str.contains("|".join(KW_YOUTH))
    corpus["kw_domain"] = txt.str.contains("|".join(KW_DOMAIN))
    corpus["kw_match"] = corpus["kw_youth"] & corpus["kw_domain"]

    # 경로 B: 임베딩 유사도 (시드 고유텍스트에 대한 최대 코사인 유사도)
    seed_tidx = corpus.loc[corpus["is_seed"], "text_idx"].unique()
    seed_emb = emb[seed_tidx]  # (s,768) 정규화됨
    log(f"[expand] 시드 고유텍스트 {len(seed_tidx)}건과 전체 {emb.shape[0]}건 유사도 계산...")
    max_sim = np.zeros(emb.shape[0], dtype=np.float32)
    CH = 20_000
    for lo in range(0, emb.shape[0], CH):
        hi = min(lo + CH, emb.shape[0])
        max_sim[lo:hi] = (emb[lo:hi] @ seed_emb.T).max(axis=1)
        if (lo // CH) % 5 == 0:
            log(f"[expand]   {hi}/{emb.shape[0]}")
    corpus["max_sim_to_seed"] = max_sim[corpus["text_idx"].values]

    # 유사도 분포 저장 (임계값은 이 분포와 정성 검증으로 확정할 것 — 기본값은 잠정치)
    non_seed = corpus[~corpus["is_seed"]]
    qs = np.arange(0.5, 1.0001, 0.02)
    dist = pd.DataFrame({
        "sim_threshold": qs,
        "n_over": [(non_seed["max_sim_to_seed"] >= q).sum() for q in qs],
    })
    dist.to_csv(DATA / "확장_유사도분포.csv", index=False, encoding="utf-8-sig")
    log(f"[expand] 유사도 분포 저장: 확장_유사도분포.csv")

    corpus["sem_match"] = (~corpus["is_seed"]) & (corpus["max_sim_to_seed"] >= sim_threshold)
    corpus["match_type"] = np.select(
        [corpus["is_seed"],
         corpus["kw_match"] & corpus["sem_match"],
         corpus["kw_match"],
         corpus["sem_match"]],
        ["seed", "keyword+semantic", "keyword", "semantic"], default="none")

    cand = corpus[corpus["match_type"] != "none"].copy()
    out_cols = ["DDTLBZ_ID", "DTLBZ_ID", "DDTLBZ_NM", "JRSD_NM", "CTPRVN_NM", "SIGNGU_NM",
                "SRC_YEAR", "TGYL_YEAR_BSNS_AMOUNT", "GOVSUBY", "match_type",
                "kw_youth", "kw_domain", "max_sim_to_seed", "text"]
    cand[out_cols].to_csv(DATA / "분석대상_확장후보.csv", index=False, encoding="utf-8-sig")

    log("[expand] === 결과 요약 ===")
    log(cand["match_type"].value_counts().to_string())
    log(f"[expand] 후보 저장: 분석대상_확장후보.csv ({len(cand)}건, 임계값 {sim_threshold} 잠정)")
    log("[expand] 다음 단계: 확장분(keyword/semantic) 표본을 사람이 검증한 뒤 임계값·대상 확정")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["all", "corpus", "embed", "expand"], default="all")
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--sim-threshold", type=float, default=0.80,
                    help="잠정 임계값. 확장_유사도분포.csv와 정성 검증으로 확정할 것")
    args = ap.parse_args()

    DATA.mkdir(exist_ok=True)
    if args.stage in ("all", "corpus"):
        stage_corpus()
    if args.stage in ("all", "embed"):
        stage_embed(args.batch)
    if args.stage in ("all", "expand"):
        stage_expand(args.sim_threshold)


if __name__ == "__main__":
    main()
