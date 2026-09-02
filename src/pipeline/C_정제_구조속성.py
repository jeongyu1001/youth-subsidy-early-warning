# -*- coding: utf-8 -*-
"""
================================================================================
 C단계 — 구조 정제 + 속성 비교 (스키마 C)
 작성: 2026-07-16
================================================================================

■ 한 문장
  유사도로 뜬 사업쌍을 '구조'로 뜯어, (1) 회계·역할 쪼개기(=한 사업)를 걷어내고
  (2) 남은 쌍이 진짜 같은 사업인지 대상·수단 속성으로 판별한다.

■ 왜 (E단계가 드러낸 문제)
  동일부처 후보 74 상위 대부분이 cos≈1.0인데 중복 아님 — 한 사업의 예산 편성
  (경상보조/자율/이월)·역할 성분(운영비/전담/사업비). 의미신호만으론 못 거름 → 구조로.

■ 부분 1 — 정제(자동)
  · 회계 토큰 제거 후 이름 core가 같으면 → '표면분리'
  · 한쪽이 역할 성분어면 → '역할분리'
  · 둘 다 아니면 → '실질후보'
■ 부분 2 — 속성비교(반자동, '실질후보'만)
  · 대상(재직/신규채용/취약군/산업 등) 축별 충돌 검사 → 상이/유사/미상
  · 수단(보조/융자/보증) 비교
  · 대상 '상이'면 별개(하향), 아니면 숨은중복 후보 유지

■ 입력: 사업쌍_후보.csv(ID 포함), 사업마스터_공모.csv(속성 텍스트)
■ 산출: 사업쌍_C정제.csv
"""
import re
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
DATA = BASE / "Data"
PAIRS = DATA / "사업쌍_후보.csv"
POST = DATA / "사업마스터_공모.csv"

# ── 부분1 사전 ──────────────────────────────────────────────────────────────
# 회계·형식 토큰(제거 후 core 비교) — 예산 편성/형식 구분자
ACC = ["민간경상보조", "자체경상보조", "경상보조", "자본보조", "민경보", "자경보",
       "국고보조", "출연금", "출연", "이월", "추가", "자율", "기금", "직접", "지방", "보조"]
# 역할 성분어(있으면 본사업의 운영/행정 파트)
ROLE = re.compile(r"운영비|운영|사업비|인건비|관리비|전담|지원단|평가|홍보|위탁|모니터링|선발")
PUNCT = re.compile(r"[\s()<>\[\]{}·․.,\-_/]+")


def norm_core(name):
    s = str(name)
    for t in ACC:
        s = s.replace(t, "")
    return PUNCT.sub("", s)


# ── 부분2 대상 축 (충돌 검사) ────────────────────────────────────────────────
TARGET_AXES = {
    "고용상태": {"재직": ["재직"], "구직": ["구직", "미취업", "실업"],
              "신규채용": ["신규채용", "신규 채용"], "취업준비": ["취업준비", "취준"]},
    "창업단계": {"예비": ["예비창업", "예비 창업"], "초기": ["초기창업", "3년 이내", "3년이내"],
              "재창업": ["재창업"]},
    "취약군": {"자립준비": ["자립준비", "보호종료"], "고립은둔": ["고립", "은둔"],
             "가족돌봄": ["가족돌봄", "돌봄청년"], "저소득": ["저소득", "차상위", "기초생활", "기초수급"],
             "장애": ["장애"], "여성": ["여성", "경력단절"]},
    "산업": {"농업": ["농업", "영농", "귀농", "후계농", "농촌", "농업인"], "수산": ["수산", "어업", "귀어"],
           "문화예술": ["문화예술", "예술", "문화"], "소상공": ["소상공", "자영업"]},
    "학적": {"재학": ["재학", "재학생"], "졸업": ["졸업", "졸업생"]},
    "권역": {"국내": ["국내"], "해외": ["해외", "재외"]},
    "시설유형": {"도서관": ["도서관"], "체육": ["체육센터", "체육시설", "생활체육", "국민체육"],
             "문화시설": ["문예회관", "공연장", "미술관", "박물관"], "보육": ["어린이집", "돌봄센터"]},
}
MEANS = {"융자": ["융자", "대출", "정책자금"], "보증": ["보증"], "바우처": ["바우처"], "보조": ["보조금", "지원금", "보조"]}


def detect(text, groups):
    """text에서 groups 중 매칭되는 값 집합 반환."""
    found = set()
    for val, kws in groups.items():
        if any(k in text for k in kws):
            found.add(val)
    return found


def target_verdict(txt_a, txt_b):
    """대상 판정: 축별 충돌 있으면 '상이', 공통값 있고 충돌 없으면 '유사', 없으면 '미상'."""
    conflict, shared, any_detect = False, False, False
    for axis, groups in TARGET_AXES.items():
        va, vb = detect(txt_a, groups), detect(txt_b, groups)
        if va or vb:
            any_detect = True
        if va and vb:
            if va & vb:
                shared = True
            if (va - vb) and (vb - va) and not (va & vb):
                conflict = True   # 같은 축인데 값이 어긋남 (예: 재직 vs 신규채용)
    if conflict:
        return "상이"
    if shared:
        return "유사"
    return "미상" if not any_detect else "부분"


def means_verdict(txt_a, txt_b):
    ma, mb = detect(txt_a, MEANS), detect(txt_b, MEANS)
    la = ma - {"보조"}; lb = mb - {"보조"}   # 융자/보증/바우처 = 특이수단
    if la and lb and not (la & lb):
        return "상이"
    if (la and not lb) or (lb and not la):
        return "상이"
    return "동일(보조계)" if (ma or mb) else "미상"


# ── 서술(내용) 신호 — 3-신호 중 '서술'. boilerplate 제거 후 고유 내용어 비교 ──
BOILER = set("청년 지원 사업 대상 교육 프로그램 운영 통해 위해 위한 지역 관련 활동 제공 경우 "
             "이상 이하 추진 계획 기반 조성 강화 개발 관리 구축 확대 촉진 수행 참여 대한 따른 "
             "통한 중심 맞춤형 안정적 체계적 다양한 사업비 인력 목적 지원금 신청 선정 모집 확충 "
             "실시 마련 사업자 정보 상위 보조 특화 육성 창출 지역별 도내 관내".split())


def tok(t):
    return {w for w in re.findall(r"[가-힣]{2,}", str(t)) if w not in BOILER}


def narrative_verdict(sa, sb):
    """서술 판정(정보용, 자동제외 아님): 고유 내용어 Jaccard.
    ⚠ 어휘 겹침만으론 '별개'와 '연계'를 못 가름(연계쌍이 더 낮은 J를 가지기도) → 정성 보조지표로만."""
    if len(sa) < 4 or len(sb) < 4:
        return "미상"
    j = len(sa & sb) / len(sa | sb)
    return "약함" if j < 0.12 else ("겹침" if j >= 0.20 else "보통")


# ── 노드 속성 집계 ──────────────────────────────────────────────────────────
def load_node_attrs():
    p = pd.read_csv(POST, dtype=str)
    attr = {}
    for did, g in p.groupby("DTLBZ_ID"):
        tags = set()
        for v in g["CMMN_ATRB_NM"].dropna():
            tags |= set(re.split(r"[,/|·\s]+", str(v)))
        tgt = " ".join(pd.Series(g["SPORT_TRGET_CN"].dropna().unique()).head(15).astype(str))
        cont = " ".join(pd.Series(g["SPORT_CN_DC"].dropna().unique()).head(15).astype(str))
        purp = " ".join(pd.Series(g["DDTLBZ_BSNS_PURPS_DC"].dropna().unique()).head(15).astype(str))
        name = g["DTLBZ_NM"].mode().iloc[0] if not g["DTLBZ_NM"].mode().empty else g["DTLBZ_NM"].iloc[0]
        attr[did] = {"name": name, "tgt_text": name + " " + " ".join(tags) + " " + tgt,
                     "means_text": name + " " + cont, "sul": tok(name + " " + purp + " " + cont)}
    return attr


# ── 메인 ────────────────────────────────────────────────────────────────────
def main():
    pr = pd.read_csv(PAIRS, dtype=str)
    pr["cos_sim"] = pd.to_numeric(pr["cos_sim"])
    pr["동시중복후보"] = pr["동시중복후보"].isin(["True", "true", "1"])
    attr = load_node_attrs()

    def classify(r):
        a, b = r["DTLBZ_A"], r["DTLBZ_B"]
        na, nb = attr.get(a, {}), attr.get(b, {})
        ca, cb = norm_core(na.get("name", "")), norm_core(nb.get("name", ""))
        # 부분1 정제
        if ca and cb and ca == cb:
            purge = "표면분리"
        elif ca and cb and (ca in cb or cb in ca) and min(len(ca), len(cb)) >= 4:
            purge = "표면분리(부분)"
        elif ROLE.search(str(na.get("name", ""))) or ROLE.search(str(nb.get("name", ""))):
            purge = "역할분리"
        else:
            purge = "실질후보"
        # 부분2 속성 (실질후보만 판정, 나머지는 '-')
        if purge == "실질후보":
            tv = target_verdict(na.get("tgt_text", ""), nb.get("tgt_text", ""))
            mv = means_verdict(na.get("means_text", ""), nb.get("means_text", ""))
            sv = narrative_verdict(na.get("sul", set()), nb.get("sul", set()))
        else:
            tv, mv, sv = "-", "-", "-"
        real = (purge == "실질후보") and (tv != "상이") and (mv != "상이")  # 서술은 정보용(제외 안 함)
        return pd.Series({"정제유형": purge, "속성판정": tv, "수단판정": mv,
                          "서술판정": sv, "C_실질중복후보": real})

    pr = pd.concat([pr, pr.apply(classify, axis=1)], axis=1)
    pr.to_csv(DATA / "사업쌍_C정제.csv", index=False, encoding="utf-8-sig")

    # ── 요약 (동시중복후보 74 기준) ──
    cand = pr[pr["동시중복후보"] == True]
    print("=" * 72)
    print(f" C단계 결과 — 동시중복후보 {len(cand)} 정제")
    print("=" * 72)
    print("\n[부분1] 정제유형 분포")
    print(cand["정제유형"].value_counts().to_string())
    real = cand[cand["정제유형"].str.startswith("실질")]
    print(f"\n[부분2] 실질후보 {len(real)}건의 속성판정")
    print(real["속성판정"].value_counts().to_string())
    survive = cand[cand["C_실질중복후보"] == True]
    print(f"\n▶ 최종 남은 '진짜 중복후보': {len(survive)}건 (74 → {len(survive)})")
    print(f"   ├ same_dept {int((survive.scope=='same_dept').sum())} / cross_dept {int((survive.scope=='cross_dept').sum())}")

    print("\n[최종 진짜 후보 · 유사도순]")
    for _, r in survive.sort_values("cos_sim", ascending=False).iterrows():
        sz = "규모제외" if r["규모연도"] == "시기분리" else f"{r['규모_보수억']}~{r['규모_상한억']}억({r['규모연도']})"
        print(f"  {r['cos_sim']:.3f} [{r['scope'][:5]}·속성{r['속성판정']}·{r['region_rel']}] {sz}")
        print(f"       A[{str(r['부처_A'])[:7]}] {str(r['사업_A'])[:34]}")
        print(f"       B[{str(r['부처_B'])[:7]}] {str(r['사업_B'])[:34]}")

    print("\n[걸러진 예시 — 표면/역할분리 상위 6]")
    for _, r in cand[~cand["C_실질중복후보"]].sort_values("cos_sim", ascending=False).head(6).iterrows():
        print(f"  {r['cos_sim']:.3f} [{r['정제유형']}] {str(r['사업_A'])[:26]} ↔ {str(r['사업_B'])[:26]}")

    print(f"\n[save] 사업쌍_C정제.csv ({len(pr)}쌍)")


if __name__ == "__main__":
    main()
