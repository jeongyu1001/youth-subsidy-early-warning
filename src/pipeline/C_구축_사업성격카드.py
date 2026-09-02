# -*- coding: utf-8 -*-
"""
① JSON 사업 성격카드 생성 (+ ③ 수혜대상 연령·성별 세분) — 2026-07-17
- 대상: 내역사업 457개 (사업마스터_내역.csv 노드)
- 원천: 공모 마스터(사업마스터_공모.csv)에서 DTLBZ 단위로 대표 원문 집계
- 산출: Data/사업성격카드_457.json (+ .csv 평면본)
- 근거 규율: 파싱값은 규칙기반 [실측] 파생. 원문 없으면 빈값(추정 금지).
- 멘토(JSON 카드 2회 강조·수혜대상 연령/성별 세분) + 교수(4-메트릭·대시보드) 반영.
"""
import sys, re, json, ast
import pandas as pd
sys.stdout.reconfigure(encoding="utf-8")

MST = "Data/사업마스터_내역.csv"
GONGMO = "Data/사업마스터_공모.csv"

mst = pd.read_csv(MST, dtype=str).fillna("")
gm = pd.read_csv(GONGMO, dtype=str).fillna("")
for c in ["GOVSUBY_num", "LOCGOV_ALOTM_num", "SALM_num"]:
    gm[c] = pd.to_numeric(gm[c], errors="coerce").fillna(0)

# ---------- 파싱 규칙 ----------
AGE_TAGS = ["아동(6~12세)", "청소년(13~18세)", "청년(19~29세)", "사회초년생",
            "중년(30~49세)", "장년(50~64세)", "노년(65세 이상)",
            "고등학생", "대학생", "대학원생"]

def parse_ages(target_txt, tags):
    """연령: 공식 대상태그 연령대 + 원문 '만 XX세' 실측. 단일값은 이상/이하 경계로 표기."""
    brackets = [t for t in tags if t in AGE_TAGS]
    nums = [int(n) for n in re.findall(r"만?\s*(\d{1,2})\s*세", target_txt) if 10 <= int(n) <= 75]
    if not nums:
        return brackets, {}
    lo, hi = min(nums), max(nums)
    if lo != hi:
        return brackets, {"만_최소": lo, "만_최대": hi}
    # 단일값 → 방향 판별 (이하/미만=상한, 이상/초과=하한)
    if re.search(rf"{lo}\s*세?\s*(이하|미만)", target_txt):
        return brackets, {"만_최대": lo}
    if re.search(rf"{lo}\s*세?\s*(이상|초과)", target_txt):
        return brackets, {"만_최소": lo}
    return brackets, {"만_기준": lo}

def parse_gender(txt):
    # 여성 '전용/특정 대상' 패턴만 인정 (단순 '여성' 언급은 무관 처리 — 과포함 방지, §0 규율)
    if re.search(r"여성가장|경력단절\s*여성|여성\s*농업인|여성\s*어업|여성\s*청년|청년\s*여성|"
                 r"여성\s*전용|여성만|여성\s*한정|여성\s*예술|여성\s*장애|여성\s*새터민", txt):
        return "여성(대상)"
    return "무관"

MEANS = [
    ("보조금", r"보조금|국고보조|경상보조|자본보조"),
    ("융자·대출", r"융자|대출|저리|이차보전|자금\s*지원"),
    ("보증", r"보증"),
    ("바우처", r"바우처|이용권"),
    ("현금(수당·장려금·정착·환급·직불)", r"수당|장려금|지원금|정착지원|정착금|보조수당|생활비|환급|직불|직접지불"),
    ("교육·컨설팅·멘토링", r"교육|컨설팅|멘토링|역량|연수|훈련|실습|양성"),
    ("시설·인프라·조성", r"건립|조성|시설|센터|공간|인프라|장비|구축|플랫폼"),
    ("인건비·일자리", r"인건비|인력|채용|고용|일자리|일경험|인턴|취업"),
    ("임대·임차·주거", r"임대|임차|주거\s*지원|매입임대|보금자리"),
    ("R&D·사업화·제작", r"사업화|기술개발|R&D|연구개발|시제품|제작지원|콘텐츠\s*제작|발굴·?육성"),
    ("판로·수출·마케팅", r"수출|무역|판로|마케팅|시장개척|박람회|전시|홍보"),
    ("조사·연구·용역", r"실태조사|연구용역|용역|기획\s*연구|정책\s*연구"),
]
def parse_means(txt):
    return [name for name, pat in MEANS if re.search(pat, txt)]

STARTUP_STAGE = [
    ("예비", r"예비\s*창업|창업\s*예정|창업\s*희망|예비\s*소상공"),
    ("초기", r"초기\s*창업|창업\s*초기|창업\s*(\d)\s*년\s*이내|3년\s*이내\s*창업|업력\s*3년"),
    ("도약·성장", r"도약|성장|스케일업|스케일-업|재도약"),
    ("재창업", r"재창업|재도전|재기"),
]
def parse_stage(txt):
    if not re.search(r"창업|창농|창어|사업화|스타트업", txt):
        return ""  # 창업 사업 아님 → 해당없음
    st = [name for name, pat in STARTUP_STAGE if re.search(pat, txt)]
    return "|".join(st) if st else "미구분(창업 일반)"

def pick_long(series):
    vals = [v for v in series if v.strip()]
    return max(vals, key=len) if vals else ""

# ---------- 카드 생성 ----------
cards = []
for _, row in mst.iterrows():
    did = row["DTLBZ_ID"]
    sub = gm[gm["DTLBZ_ID"] == did]
    rep_year = row["대표연도"]
    subr = sub[sub["SRC_YEAR"] == rep_year] if rep_year and (sub["SRC_YEAR"] == rep_year).any() else sub

    purpose = pick_long(subr["DDTLBZ_BSNS_PURPS_DC"]) or pick_long(subr["DTLBZ_BSNS_PURPS_DC"])
    target = pick_long(subr["SPORT_TRGET_CN"])
    content = pick_long(subr["SPORT_CN_DC"])
    cond = pick_long(subr["SPORT_CND_CN"]) if "SPORT_CND_CN" in subr else ""
    txt = pick_long(subr["text"]) if "text" in subr else ""
    if not target:  # SPORT_TRGET_CN 희소 → 조건/통합텍스트로 대상 원문 보완
        target = cond[:200]
    blob = " ".join([purpose, target, content, cond, txt])   # 수단·창업단계용(넓게)
    tblob = " ".join([target, content, cond])                 # 연령·성별용(대상·조건·내용만, 오탐 방지)

    try:
        tags = ast.literal_eval(row["대상태그"]) if row["대상태그"] else []
    except Exception:
        tags = []
    age_brackets, age_rng = parse_ages(tblob, tags)
    non_age_tags = [t for t in tags if t not in AGE_TAGS and not re.match(r"^\d+\.", t)]

    gov = subr["GOVSUBY_num"].sum() if len(subr) else 0
    loc = subr["LOCGOV_ALOTM_num"].sum() if len(subr) else 0
    if gov > 0 and loc > 0:
        fund_type = "국비+지방비 매칭"
    elif gov > 0:
        fund_type = "국비 단독"
    elif loc > 0:
        fund_type = "지방비"
    else:
        fund_type = "미상"

    has_excl = float(row["제외대상_보유공모율"] or 0) > 0
    has_rule = float(row["제외규정_보유공모율"] or 0) > 0

    card = {
        "id": did,
        "사업명": row["DTLBZ_NM"],
        "소관부처": row["JRSD_NM"],
        "연도": row["years"].split("|") if row["years"] else [],
        "대표연도": rep_year,
        "목적": purpose[:300],
        "지원대상": {
            "원문": target[:200],
            "대상유형": non_age_tags,
            "연령대": age_brackets,
            "연령_실측범위": age_rng,
            "성별": parse_gender(tblob),
        },
        "지원수단": parse_means(blob),
        "창업단계": parse_stage(blob),
        "지역범위": {
            "scope": row["region_scope"],
            "n_시도": int(row["n_시도"] or 0),
            "n_시군구": int(row["n_시군구"] or 0),
        },
        "재원": {
            "유형": fund_type,
            "국비_억": round(float(row["GOVSUBY_대표_억"] or 0), 2),
            "지방비_억": round(float(row["LOCGOV_대표_억"] or 0), 2),
        },
        "중복수혜_방지규정": {"제외대상_명시": has_excl, "제외규정_명시": has_rule},
        "예산규모_대표_억": round(float(row["TGYL_대표_억"] or 0), 2),
        "공모수": int(row["n_공모"] or 0),
    }
    cards.append(card)

with open("Data/사업성격카드_457.json", "w", encoding="utf-8") as f:
    json.dump(cards, f, ensure_ascii=False, indent=2)

# 평면 CSV (검수용)
flat = []
for c in cards:
    flat.append({
        "id": c["id"], "사업명": c["사업명"], "부처": c["소관부처"],
        "연령대": "|".join(c["지원대상"]["연령대"]),
        "연령실측": (f'{c["지원대상"]["연령_실측범위"].get("만_최소","")}~{c["지원대상"]["연령_실측범위"].get("만_최대","")}'
                   if c["지원대상"]["연령_실측범위"] else ""),
        "성별": c["지원대상"]["성별"],
        "대상유형": "|".join(c["지원대상"]["대상유형"]),
        "지원수단": "|".join(c["지원수단"]),
        "창업단계": c["창업단계"], "지역": c["지역범위"]["scope"],
        "재원": c["재원"]["유형"], "규모_억": c["예산규모_대표_억"],
        "제외대상": c["중복수혜_방지규정"]["제외대상_명시"],
        "제외규정": c["중복수혜_방지규정"]["제외규정_명시"],
    })
fdf = pd.DataFrame(flat)
fdf.to_csv("Data/사업성격카드_457.csv", index=False, encoding="utf-8-sig")

# ---------- 요약 ----------
print(f"=== 사업 성격카드 {len(cards)}개 생성 ===")
print("→ Data/사업성격카드_457.json / .csv")
print()
from collections import Counter
print("[지원수단 분포]")
mc = Counter(m for c in cards for m in c["지원수단"])
for k, v in mc.most_common(): print(f"  {v:4d}  {k}")
print(f"\n[창업단계]  {dict(Counter(c['창업단계'] or '해당없음' for c in cards))}")
print(f"\n[연령대 커버]  세분값 있는 카드: {sum(1 for c in cards if c['지원대상']['연령대'])}/{len(cards)}")
print("  연령대 분포:", dict(Counter(b for c in cards for b in c['지원대상']['연령대'])))
print(f"\n[성별]  {dict(Counter(c['지원대상']['성별'] for c in cards))}")
print(f"\n[재원유형]  {dict(Counter(c['재원']['유형'] for c in cards))}")
print(f"[방지규정 명시]  제외대상 {sum(c['중복수혜_방지규정']['제외대상_명시'] for c in cards)} / 제외규정 {sum(c['중복수혜_방지규정']['제외규정_명시'] for c in cards)} (총 {len(cards)})")
print()
print("[샘플 카드 1개]")
print(json.dumps(cards[0], ensure_ascii=False, indent=2))
