# -*- coding: utf-8 -*-
"""
DTLBZ 단위 사업쌍 유사도 생성 스크립트 재현 (2026-07-16)

`Data/KUREv1_내역쌍유사도_{연도}.csv`를 만든 원본 스크립트가 저장되지 않아 소실된 것을
재작성함(`최종산출물_패키징_2026-07-16.md`에서 밝힌 공백). `등급화_조기경보.py`의
comp=222 재현 검증(2026-07-16, 원본 임베딩에서 0.8741 재현 확인)과 동일한 방법론을
그대로 사용한다:
  1. 공모(DDTLBZ) 단위 임베딩을, 같은 연도 안에서 DTLBZ_ID로 묶어 단순평균(재정규화 없음)
  2. 두 DTLBZ 평균벡터 간 코사인 유사도 계산(정규화 안 된 벡터라 분모 노름 나눗셈 필수)
  3. θ>=0.70인 쌍만 저장(L1 스크리닝 하한, θ밴드 실측 보정 결과)

기본 입력은 재현된 임베딩(`구축_KUREv1_임베딩.py` 산출물)이며, 없으면 기존 임베딩으로
자동 대체한다.
"""
import itertools
import os
import numpy as np
import pandas as pd

THETA_LOW = 0.70


def load_embeddings():
    if os.path.exists("Data/사업마스터_공모_KUREv1_임베딩_재현.npy"):
        emb_path = "Data/사업마스터_공모_KUREv1_임베딩_재현.npy"
        idx_path = "Data/사업마스터_공모_임베딩_인덱스_재현.csv"
        print("[입력] 재현된 임베딩 사용")
    else:
        emb_path = "Data/사업마스터_공모_KUREv1_임베딩.npy"
        idx_path = "Data/사업마스터_공모_임베딩_인덱스.csv"
        print("[입력] 기존(원본) 임베딩 사용 — 재현 임베딩이 아직 없음")
    emb = np.load(emb_path)
    idx = pd.read_csv(idx_path, dtype=str)
    return emb, idx


def main():
    emb, idx = load_embeddings()
    m = pd.read_csv("Data/사업마스터_공모.csv", dtype=str)
    nm_lookup = m.drop_duplicates("DTLBZ_ID").set_index("DTLBZ_ID")["DTLBZ_NM"]

    for year in ["2024", "2025"]:
        idx_year = idx[idx["SRC_YEAR"] == year].reset_index()
        dtlbz_vecs = {}
        for dtlbz_id, g in idx_year.groupby("DTLBZ_ID"):
            rows = g["index"].to_numpy()
            dtlbz_vecs[dtlbz_id] = emb[rows].mean(axis=0)

        ids = list(dtlbz_vecs.keys())
        print(f"[{year}] DTLBZ {len(ids)}건, 전체쌍 {len(ids) * (len(ids) - 1) // 2}개 계산 중...")

        rows = []
        for a, b in itertools.combinations(ids, 2):
            va, vb = dtlbz_vecs[a], dtlbz_vecs[b]
            sim = float(np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb)))
            if sim >= THETA_LOW:
                rows.append({
                    "DTLBZ_ID_A": a, "DTLBZ_ID_B": b,
                    "NM_A": nm_lookup.get(a, ""), "NM_B": nm_lookup.get(b, ""),
                    "sim": sim,
                })
        out = pd.DataFrame(rows).sort_values("sim", ascending=False)
        out_path = f"Data/KUREv1_내역쌍유사도_{year}_재현.csv"
        out.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"[{year}] θ>=0.70 쌍 {len(out)}건 저장: {out_path}")


if __name__ == "__main__":
    main()