# -*- coding: utf-8 -*-
"""
모델 A/B 전체 비교 — KR-SBERT vs kf-deberta(금융) vs gte-ko vs BGE-M3 (같은 457 단일텍스트)
작성: 2026-07-16 (멘토 Q7)

관심: (1) 금융도메인(kf-deberta)이 이점 있나 (2) 어느 모델이 오탐 쌍14를 가장 잘 분리하나
      (3) 진짜 유사(쌍12 승계·쌍9)를 유지하나
출력: Data/모델비교_전체_결과.csv
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent
DATA = BASE / "Data"
MODELS = {
    "KR-SBERT": "snunlp/KR-SBERT-V40K-klueNLI-augSTS",
    "kf-deberta금융": "upskyy/kf-deberta-multitask",
    "gte-ko": "upskyy/gte-base-korean",
    "BGE-M3-ko": "upskyy/bge-m3-korean",
}


def main():
    nodes = pd.read_csv(DATA / "노드_대표텍스트_457.csv", dtype=str).fillna("")
    texts = nodes["text"].tolist()
    id2i = {v: i for i, v in enumerate(nodes["DTLBZ_ID"])}
    n = len(texts)
    iu = np.triu_indices(n, k=1)

    from sentence_transformers import SentenceTransformer
    S = {}
    for name, path in MODELS.items():
        print(f"[{name}] 임베딩...", flush=True)
        m = SentenceTransformer(path, trust_remote_code=True)
        e = np.asarray(m.encode(texts, batch_size=32, normalize_embeddings=True), dtype=np.float32)
        S[name] = e @ e.T
        del m

    # C18 후보쌍
    pr = pd.read_csv(DATA / "사업쌍_C정제.csv", dtype=str)
    pr["cos_sim"] = pd.to_numeric(pr["cos_sim"])
    live = pr["동시중복후보"].isin(["True"]) & pr["C_실질중복후보"].isin(["True"])
    c = pr[live].copy(); c["_o"] = (c["scope"] == "same_dept").astype(int)
    c = c.sort_values(["_o", "cos_sim"], ascending=[True, False]).reset_index(drop=True)
    pair_ids = [(k + 1, id2i.get(r["DTLBZ_A"]), id2i.get(r["DTLBZ_B"])) for k, r in c.iterrows()]
    pair_ids = [(k, a, b) for k, a, b in pair_ids if a is not None and b is not None]

    # C18 유사도 테이블
    tbl = {"쌍": [k for k, _, _ in pair_ids]}
    for name in MODELS:
        tbl[name] = [round(float(S[name][a, b]), 3) for _, a, b in pair_ids]
    out = pd.DataFrame(tbl)
    out.to_csv(DATA / "모델비교_전체_결과.csv", index=False, encoding="utf-8-sig")

    # 모델별 요약 지표
    print("\n" + "=" * 78)
    print(f"{'모델':14s} {'쌍14(오탐)':>10s} {'쌍12(승계)':>10s} {'쌍9(진짜)':>9s} "
          f"{'쌍14순위':>8s} {'minC18':>7s} {'corr(KRS)':>9s} {'top30∩':>7s}")
    print("=" * 78)
    krs_top = None

    def top30(name):
        v = S[name][iu]; o = np.argsort(-v)[:30]; return set(zip(iu[0][o], iu[1][o]))
    krs_top = top30("KR-SBERT")
    for name in MODELS:
        col = out[name]
        s14 = col[out["쌍"] == 14].values[0] if 14 in out["쌍"].values else float("nan")
        s12 = col[out["쌍"] == 12].values[0] if 12 in out["쌍"].values else float("nan")
        s9 = col[out["쌍"] == 9].values[0] if 9 in out["쌍"].values else float("nan")
        rank14 = int((col < s14).sum()) + 1  # 1=최하위
        mn = col.min()
        rho = spearmanr(S[name][iu], S["KR-SBERT"][iu]).correlation
        ov = len(top30(name) & krs_top)
        print(f"{name:14s} {s14:>10.3f} {s12:>10.3f} {s9:>9.3f} "
              f"{str(rank14)+'/'+str(len(col)):>8s} {mn:>7.3f} {rho:>9.3f} {ov:>5d}/30")
    print("\n해석: 쌍14순위=1이면 오탐을 최하위로 분리(좋음) / 쌍12·9 높으면 진짜 유지(좋음)")
    print("[save] 모델비교_전체_결과.csv")


if __name__ == "__main__":
    main()
