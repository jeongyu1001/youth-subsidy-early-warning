# -*- coding: utf-8 -*-
"""
내역사업(DTLBZ) 단위 유사·중복 탐지 (2026-07-14, 사용자 지시)
— 지역·연도 복제를 먼저 접고(공모 DDTLBZ → 내역사업 DTLBZ 대표 1노드) 그래프 재구성.

배경: 공모(DDTLBZ) 단위 그래프는 "한 사업×수백 지역"이 거대 clique가 돼 blob 왜곡(§11-8).
      내역사업당 대표 1노드로 접으면 지역복제 clique가 구조적으로 소거된다.
      적합 17,382 공모 → 고유 내역사업 457개.

노드   = 적합 청년 내역사업(DTLBZ). 대표 임베딩 = 소속 공모 임베딩 평균(재정규화).
예산   = 내역사업 예산 = 소속 공모 TGYL/GOVSUBY 합(지역·연도 분할이라 합산; §진단 근거).
        ⚠혼합(총괄행+지역행) 케이스는 상한 과대 가능 — 정성검증서 보정.
간선   = 서로 다른 내역사업 간 코사인 ≥ θ.
계층   = same_dept(동일부처 통폐합 후보) / cross_dept(부처간).
역할필터= 내역사업명이 역할성분어(운영/사업비/전담 등)면 B로 분리(통폐합 오탐).
분류   = A_코드분산(정규화명 동일) / C_유사실질(이름 다름) / B_역할.

산출: Data/내역사업_중복후보.csv, Data/내역사업_θ스윕.csv
"""
import glob, re
from pathlib import Path
import numpy as np, pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

BASE=Path(__file__).parent; DATA=BASE/"Data"
CORPUS=DATA/"전체사업_코퍼스.csv"
ROLE=re.compile(r"운영|행정|경비|인건비|관리비|사업비|전담|지원단|평가|위탁|모니터링|홍보")
def norm(s): return re.sub(r"[\s()<>\[\].·․,\-_/]+","",str(s))
def eok(x): return round(x/1e8,1)
def log(m): print(m,flush=True)

def load_emb():
    return np.concatenate([np.load(s) for s in sorted(glob.glob(str(DATA/"코퍼스_임베딩_part*.npy")))],axis=0)

def build_nodes():
    a=pd.read_csv(DATA/"적합성_전체표.csv",dtype=str,
        usecols=["DDTLBZ_ID","DTLBZ_ID","DTLBZ_NM","JRSD_NM","GOVSUBY","TGYL_YEAR_BSNS_AMOUNT","pred_적합"])
    a=a[a["pred_적합"].isin(["True","true","1"])].drop_duplicates("DDTLBZ_ID")
    a["TGYL"]=pd.to_numeric(a["TGYL_YEAR_BSNS_AMOUNT"],errors="coerce").fillna(0)
    a["GOV"]=pd.to_numeric(a["GOVSUBY"],errors="coerce").fillna(0)
    corp=pd.read_csv(CORPUS,dtype=str,usecols=["DDTLBZ_ID","text_idx"])
    corp["text_idx"]=corp["text_idx"].astype(int)
    tidx=corp.groupby("DDTLBZ_ID",as_index=False)["text_idx"].first()
    a=a.merge(tidx,on="DDTLBZ_ID",how="left")
    miss=a["text_idx"].isna().sum()
    log(f"[공모] 적합 {len(a)} / text_idx 매칭 {len(a)-miss} ({(1-miss/len(a))*100:.1f}%)")
    a=a[a["text_idx"].notna()].copy(); a["text_idx"]=a["text_idx"].astype(int)

    # 부처 유일성 점검
    jr=a.groupby("DTLBZ_ID")["JRSD_NM"].nunique()
    log(f"[점검] 내역사업당 부처 수 >1: {(jr>1).sum()}개 (대개 1이어야 정상)")

    emb=load_emb()
    log(f"[emb] {emb.shape}")
    rows=[]; vecs=[]
    for did,s in a.groupby("DTLBZ_ID"):
        v=emb[s["text_idx"].values].astype(np.float32).mean(axis=0)   # 대표 = 평균
        n=np.linalg.norm(v);  v=v/n if n>0 else v
        vecs.append(v)
        rows.append({"DTLBZ_ID":did,"DTLBZ_NM":s["DTLBZ_NM"].iloc[0],
                     "JRSD_NM":s["JRSD_NM"].mode().iloc[0],"n_공모":len(s),
                     "TGYL":s["TGYL"].sum(),"GOV":s["GOV"].sum()})
    nodes=pd.DataFrame(rows).reset_index(drop=True)
    P=np.vstack(vecs).astype(np.float32)
    log(f"[내역사업 노드] {len(nodes)} · 대표벡터 {P.shape}")
    return nodes,P

def edges(P,floor):
    n=len(P); S=P@P.T
    iu=np.triu_indices(n,k=1)
    sim=S[iu]; m=sim>=floor
    return iu[0][m],iu[1][m],sim[m]

def classify(names):
    role=[bool(ROLE.search(str(x))) for x in names]
    subst=[x for x,r in zip(names,role) if not r]
    if len(set(map(norm,subst)))>=2: return "C_유사실질"
    if len(subst)>=2: return "A_코드분산"   # 실질 ≥2인데 정규화 동일
    if len(set(map(norm,subst)))==1 and len(subst)>=1 and len(names)>=2:
        return "A_코드분산" if len(subst)>=2 else "B_역할"
    return "B_역할"

def components(nodes,src,dst):
    n=len(nodes)
    _,lab=connected_components(csr_matrix((np.ones(len(src),np.int8),(src,dst)),shape=(n,n)),directed=False)
    nd=nodes.copy(); nd["comp"]=lab
    out=[]
    for cid,s in nd.groupby("comp"):
        if len(s)<2: continue
        names=s["DTLBZ_NM"].astype(str).tolist()
        # 역할성분 분리
        s2=s.copy(); s2["role"]=s2["DTLBZ_NM"].apply(lambda x:bool(ROLE.search(str(x))))
        subst=s2[~s2["role"]]
        n_부처=s["JRSD_NM"].nunique()
        if subst["DTLBZ_ID"].nunique()>=2:
            typ="A_코드분산" if subst["DTLBZ_NM"].apply(norm).nunique()==1 else "C_유사실질"
            bud=subst["TGYL"].sum(); gov=subst["GOV"].sum(); ni=subst["DTLBZ_ID"].nunique()
        else:
            typ="B_역할"; bud=0; gov=0; ni=subst["DTLBZ_ID"].nunique()
        out.append({"comp":cid,"유형":typ,"계층":"cross_dept" if n_부처>=2 else "same_dept",
                    "부처":"|".join(sorted(set(s["JRSD_NM"]))),"n_내역":len(s),"n_실질내역":ni,
                    "n_공모":int(s["n_공모"].sum()),"실질예산_억":eok(bud),"실질국고_억":eok(gov),
                    "내역사업들":" | ".join(names[:6])})
    return pd.DataFrame(out)

def main():
    nodes,P=build_nodes()

    # θ 스윕
    src0,dst0,sim0=edges(P,0.88)
    log("\n=== θ 스윕(내역사업 단위) ===")
    rows=[]
    for th in [0.88,0.90,0.92,0.95,0.97]:
        m=sim0>=th; s,d=src0[m],dst0[m]
        C=components(nodes,s,d)
        kept=C[C.유형!="B_역할"]; sdd=kept[kept.계층=="same_dept"]
        rows.append({"θ":th,"간선":int(m.sum()),"성분":len(C),
                     "A+C군":len(kept),"same_dept군":len(sdd),
                     "same_dept예산억":round(sdd.실질예산_억.sum()),"cross군":int((kept.계층=='cross_dept').sum())})
    sw=pd.DataFrame(rows); log(sw.to_string(index=False))
    sw.to_csv(DATA/"내역사업_θ스윕.csv",index=False,encoding="utf-8-sig")

    # 본 실행 θ=0.90 (내역사업 단위는 이미 지역복제 접혔으니 완화 가능)
    TH=0.90
    m=sim0>=TH; C=components(nodes,src0[m],dst0[m])
    kept=C[C.유형!="B_역할"].sort_values("실질예산_억",ascending=False)
    B=C[C.유형=="B_역할"]
    sdd=kept[kept.계층=="same_dept"]; crs=kept[kept.계층=="cross_dept"]
    log("\n"+"="*66); log(f"[내역사업 단위 결과 · θ={TH}]"); log("="*66)
    log(f"  전체 내역사업 노드 {len(nodes)} → 중복후보 성분(≥2내역) {len(C)}")
    for t in ["A_코드분산","C_유사실질"]:
        d=kept[kept.유형==t]; log(f"  {t:10s} 군{len(d):3d} 실질내역{int(d.n_실질내역.sum()):4d} 예산{d.실질예산_억.sum():8,.0f}억 국고{d.실질국고_억.sum():8,.0f}억")
    log(f"  {'A+C 정비대상':10s} 군{len(kept):3d} 실질내역{int(kept.n_실질내역.sum()):4d} 예산{kept.실질예산_억.sum():8,.0f}억 국고{kept.실질국고_억.sum():8,.0f}억")
    log(f"    ├ same_dept(통폐합후보) 군{len(sdd)} 예산{sdd.실질예산_억.sum():,.0f}억")
    log(f"    └ cross_dept(부처간)    군{len(crs)} 예산{crs.실질예산_억.sum():,.0f}억")
    log(f"  {'B 역할제외':10s} 군{len(B)}")
    blob=kept[kept.n_내역>20]
    log(f"  blob(>20내역): {len(blob)}군  ← 0이면 지역복제 접기로 blob 소거 성공")

    log("\n  [정비대상 상위 15 · 예산순]")
    for _,r in kept.head(15).iterrows():
        log(f"   {r['실질예산_억']:8,.1f}억 [{r['유형'][:1]}·{r['계층'][:4]}] {r['부처'][:10]:10s} 내역{int(r['n_내역'])}공모{int(r['n_공모'])}: {str(r['내역사업들'])[:70]}")

    kept.to_csv(DATA/"내역사업_중복후보.csv",index=False,encoding="utf-8-sig")
    log(f"\n[save] 내역사업_중복후보.csv ({len(kept)}군), 내역사업_θ스윕.csv")

if __name__=="__main__":
    main()
