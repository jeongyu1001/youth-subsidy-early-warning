# -*- coding: utf-8 -*-
"""
KURE-v1 임베딩 재현 스크립트 (2026-07-16)

원본 스크립트가 저장되지 않아 소실된 것을 재현성 확보를 위해 다시 작성함
(`교수님_답변_2026-07-16.md`, `최종산출물_패키징_2026-07-16.md`에서 이미 밝힌 공백).

실측으로 확인된 설정 그대로 재현:
- 모델: nlpai-lab/KURE-v1 (로컬 캐시에 이미 존재, 2.28GB)
- normalize_embeddings=True (기존 .npy 벡터 노름이 전부 정확히 1.0000이었음, 2026-07-16 확인)
- 입력: 사업마스터_공모.csv의 "text" 컬럼(공모=DDTLBZ 단위, 17,382행)
- instruction 프리픽스 없음(모델카드 기본 사용법 그대로)
"""
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

OUT_EMB = "Data/사업마스터_공모_KUREv1_임베딩_재현.npy"
OUT_IDX = "Data/사업마스터_공모_임베딩_인덱스_재현.csv"


def main():
    m = pd.read_csv("Data/사업마스터_공모.csv", dtype=str)
    texts = m["text"].fillna("").tolist()
    print(f"인코딩 대상: {len(texts)}건", flush=True)

    print("모델 로드 중(nlpai-lab/KURE-v1)...", flush=True)
    model = SentenceTransformer("nlpai-lab/KURE-v1")

    print("인코딩 시작(CPU, 예상 소요 약 90분)...", flush=True)
    emb = model.encode(texts, normalize_embeddings=True, show_progress_bar=True, batch_size=32)
    emb = np.asarray(emb, dtype=np.float32)

    np.save(OUT_EMB, emb)
    idx = m[["DDTLBZ_ID", "DTLBZ_ID", "SRC_YEAR"]].copy()
    idx.to_csv(OUT_IDX, index=False, encoding="utf-8-sig")

    print(f"완료: {OUT_EMB} shape={emb.shape}, {OUT_IDX} ({len(idx)}행)", flush=True)


if __name__ == "__main__":
    main()