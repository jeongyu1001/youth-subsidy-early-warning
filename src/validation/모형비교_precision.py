# -*- coding: utf-8 -*-
"""
모형비교 — 키워드 / TF-IDF / BM25 / KURE-v1 (2026-07-16, 서면 코멘트 §5 반영)

"공식적인 전체 정답지가 없으므로"(서면 코멘트 원문) 완전한 Precision@k 계산은 못하고,
대신 이번 세션에서 실측·교차검증으로 확정한 '진짜후보' 앵커 쌍을 쿼리로 삼아, 각 방법이
그 진짜 파트너를 얼마나 상위 순위로 찾아내는지(Recall@k, MRR)를 비교한다.
2024년 DTLBZ 코퍼스(236건) 기준.
"""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from rank_bm25 import BM25Okapi

YEARS = ["2024", "2025"]  # [보강, 2026-07-16] 앵커 이름 대부분이 정확한 DTLBZ_NM과 안 맞아
# (comp222류 표기 문제와 동일) 추가 쿼리 확보가 어려움 확인 — 대신 확보된 2개 쿼리를
# 2024/2025 두 해에서 재검증해 최소한의 연도 일관성이라도 확인한다.


def build_dtlbz_corpus(m: pd.DataFrame, year: str) -> pd.DataFrame:
    """DTLBZ_ID 단위로 constituent 공모 text를 중복제거 후 이어붙인 대표 텍스트를 만든다."""
    sub = m[m["SRC_YEAR"] == year]
    rows = []
    for dtlbz_id, g in sub.groupby("DTLBZ_ID"):
        texts = g["text"].dropna().unique().tolist()
        rows.append({"DTLBZ_ID": dtlbz_id, "NM": g["DTLBZ_NM"].mode().iloc[0],
                     "text": " ".join(texts)})
    return pd.DataFrame(rows)


def keyword_sim_matrix(texts: list) -> np.ndarray:
    """단순 키워드(공백 토큰) Jaccard 유사도."""
    token_sets = [set(t.split()) for t in texts]
    n = len(texts)
    mat = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            a, b = token_sets[i], token_sets[j]
            union = len(a | b)
            mat[i, j] = len(a & b) / union if union else 0.0
    return mat


def bm25_sim_matrix(texts: list) -> np.ndarray:
    """BM25 — 각 문서를 쿼리로 돌려서 문서×문서 점수 행렬을 만든다."""
    tokenized = [t.split() for t in texts]
    bm25 = BM25Okapi(tokenized)
    n = len(texts)
    mat = np.zeros((n, n))
    for i in range(n):
        scores = bm25.get_scores(tokenized[i])
        mat[i] = scores
    np.fill_diagonal(mat, 0.0)
    return mat


def rank_of_target(sim_row: np.ndarray, self_idx: int, target_idx: int) -> int:
    """자기 자신을 제외하고 유사도 내림차순 정렬했을 때 target의 순위(1-base)."""
    order = np.argsort(-sim_row)
    order = [i for i in order if i != self_idx]
    return order.index(target_idx) + 1


QUERY_TEMPLATE = [
    ("가족돌봄청년 지원 시범사업", "고립·은둔청년 지원 시범사업", "flagship"),
    ("지역산업맞춤형 자치단체 지원 사업(경상보조)", "지역주도형 청년일자리", "comp222"),
]


def run_for_year(m: pd.DataFrame, year: str) -> pd.DataFrame:
    corpus = build_dtlbz_corpus(m, year)
    print(f"[{year}] DTLBZ 코퍼스 {len(corpus)}건")
    nm_to_idx = {}
    for i, nm in enumerate(corpus["NM"]):
        nm_to_idx.setdefault(nm, i)
    texts = corpus["text"].fillna("").tolist()

    query_pairs = [(a, b, tag) for a, b, tag in QUERY_TEMPLATE if a in nm_to_idx and b in nm_to_idx]
    print(f"[{year}] 사용 가능한 쿼리쌍: {len(query_pairs)}건 -> {[q[2] for q in query_pairs]}")

    kw_mat = keyword_sim_matrix(texts)
    tfidf = TfidfVectorizer().fit_transform(texts)
    tfidf_mat = cosine_similarity(tfidf)
    np.fill_diagonal(tfidf_mat, 0.0)
    bm25_mat = bm25_sim_matrix(texts)

    emb = np.load("Data/사업마스터_공모_KUREv1_임베딩.npy")
    idx = pd.read_csv("Data/사업마스터_공모_임베딩_인덱스.csv", dtype=str)
    idx_year = idx[idx["SRC_YEAR"] == year]
    dtlbz_vecs = {}
    for dtlbz_id, g in idx_year.groupby("DTLBZ_ID"):
        rows = g.index.to_numpy()
        dtlbz_vecs[dtlbz_id] = emb[rows].mean(axis=0)
    kure_mat = np.zeros((len(corpus), len(corpus)))
    vec_list = [dtlbz_vecs.get(d) for d in corpus["DTLBZ_ID"]]
    for i in range(len(corpus)):
        for j in range(len(corpus)):
            if i == j or vec_list[i] is None or vec_list[j] is None:
                continue
            va, vb = vec_list[i], vec_list[j]
            kure_mat[i, j] = np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb))

    methods = {"키워드(Jaccard)": kw_mat, "TF-IDF cosine": tfidf_mat, "BM25": bm25_mat, "KURE-v1": kure_mat}

    rows = []
    for name_a, name_b, tag in query_pairs:
        ia, ib = nm_to_idx[name_a], nm_to_idx[name_b]
        row = {"연도": year, "쿼리": tag}
        for method, mat in methods.items():
            row[method] = rank_of_target(mat[ia], ia, ib)
        rows.append(row)
        print(f"[{year}/{tag}] " + " | ".join(f"{k}={v}" for k, v in row.items() if k not in ("연도", "쿼리")))
    return pd.DataFrame(rows), list(methods.keys())


def main():
    m = pd.read_csv("Data/사업마스터_공모.csv", dtype=str)
    all_dfs = []
    method_names = None
    for year in YEARS:
        df, method_names = run_for_year(m, year)
        all_dfs.append(df)
    combined = pd.concat(all_dfs, ignore_index=True)
    if len(combined) < 3:
        print("[경고] 쿼리*연도 조합이 너무 적어(<3) 결과 해석에 주의 필요")

    print(f"\n=== 방법별 요약(쿼리*연도 {len(combined)}개 조합 기준) ===")
    summary = []
    for method in method_names:
        ranks = combined[method].astype(float)
        mrr = (1.0 / ranks).mean()
        summary.append({"방법": method, "평균순위": round(ranks.mean(), 1),
                         "MRR": round(mrr, 3), "Recall@20": (ranks <= 20).mean(),
                         "Recall@50": (ranks <= 50).mean()})
    summary_df = pd.DataFrame(summary)
    print(summary_df.to_string(index=False))
    summary_df.to_csv("Data/모형비교_결과.csv", index=False, encoding="utf-8-sig")
    combined.to_csv("Data/모형비교_쿼리별순위.csv", index=False, encoding="utf-8-sig")
    print("\n저장: Data/모형비교_결과.csv, Data/모형비교_쿼리별순위.csv")


if __name__ == "__main__":
    main()