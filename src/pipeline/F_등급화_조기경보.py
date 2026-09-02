# -*- coding: utf-8 -*-
"""
조기경보 등급화 — 명시적 점수표 버전 (2026-07-16, 3차 멘토링 서면코멘트 반영)

입력: KUREv1_내역쌍유사도_{연도}.csv (θ>=0.70 쌍) + 사업마스터_공모.csv(구조 필드)
출력: 각 쌍에 의미적유사성(40)+구조적중첩성(35)+재정제도위험(25)=100점 점수 및
      🔴/🟠/🟡/⚪ 등급 + 증거확신도(높음/보통/낮음) 부여

[재설계 배경 — 서면 코멘트 §1/§2/§3 반영]
기존(하드게이트 캐스케이드) 방식은 "유사도가 높다/구조가 대부분 일치한다" 같은 정성적
표현에 의존해 평가자마다 다른 등급을 매길 위험이 있다는 지적을 받음. 그래서:
1. [§1] 판단 요소를 측정 가능한 점수로 바꾸고 산정 과정을 공개(의미40/구조35/재정25).
   동일사업 연도별 반복·상하위관계·매칭사업·전국사업 지역분산은 위험 가중이 아니라
   "조정요인"(감점)으로 처리.
2. [§2] 위험등급과 증거확신도(높음/보통/낮음)를 분리. 배제규정 텍스트가 없다고 "규정
   없음"으로 단정하지 않고 "확인불가"라는 별도 상태를 둠(데이터 누락 vs 실제 부재 구분).
3. [§3] 적색을 "중복 강력 의심"이 아니라 "최우선 심층검토"로 재정의. 총점 75점 이상
   +필수조건(지역겹침·역할분리아님·독립재원·회계분리아님)을 동시 충족해야만 부여.

[중요한 실측 교훈, 유지]
- same_base_program(DTLBZ_ID 앞 16자리 일치)만으로 하향시키면 flagship 사례(가족돌봄청년
  B0004/고립·은둔청년 B0005)도 base가 같아 잘못 지워지는 회귀가 있었음(2026-07-16 발견).
  → temporal_split(같은 base인데 최초등장연도가 다름 = 한쪽이 나중에 파생)로 정교화해
    구조점수 감점 요인으로만 사용(하드게이트 아님). flagship은 둘 다 2024년 동시 시작이라
    이 감점에 안 걸리고, 청년성장(2024)->직장적응지원(2025) 같은 진짜 회계분리는 걸림.
- 배제규정은 겹치는 지역의 공모만 검사(전국단위 대형사업의 무관 지역 문구에 오염 방지).
- 지역겹침비율은 작은 쪽(min) 기준(코드/comp=222 실측으로 확정된 버그수정).

[2026-07-18 재설계 — 팀원(팀원B·유민) 독립 정성 대조 반영]
1. 재정점수(25점)를 배제규정 단독 채점으로 변경 — 재원흐름(독립병렬)은 서로 다른 DTLBZ를
   비교하는 이 grain에서 항상 성립하는 동어반복이라 변별력 0(팀원이 라벨링 8쌍 대조로 독립
   재확인). fiscal_score()/grade_from_score() 참고.
2. 조치제안에서 🟠(주황)의 "통폐합 검토" 표기를 "정성검증 권고(유사·의심)"로 완화 — 🟠 표본을
   원문 대조했더니 실질 중복 0건(연계7·별개1)이었음. 🔴만 "통폐합 검토"/"부처간 조정 필요"를
   확정적으로 제안한다.

[2026-07-18 앵커 매칭 재설계] 사업명 substring 매칭이 같은 날 두 사람에게서 독립적으로 오매칭
버그를 냈던 것(§2026-07-18 로그 참고)을 계기로, 앵커를 이름이 아니라 DTLBZ_ID 쌍으로 걸도록
바꿨다. load_anchors()/anchor_override() 참고 — 매칭 모호성 자체가 구조적으로 사라진다.

[2026-07-20 4차 멘토링(임보연 멘토) 반영 — 5개 항목]
1. [배점] 의미40/구조35/재정25는 "검증된 배점"이 아니라 "초기 가설"로 서술할 것. 강건성 검증
   결과는 "강건하다"가 아니라 "비교적 강건하다"로 표현. 가중치를 조금씩 바꿔가며 헤드라인
   후보가 유지되는지 보는 민감도분석 용도로만 쓸 것 — 발표자료/문서에 이 톤을 반영.
2. [연도] region_overlap()의 2024+2025 지역 합집합을 제거하고 연도별로 되돌림(아래 참고) —
   "시간정보 누수 위험" 지적 반영. 등급은 연도별로 따로 유지, 2개년 모두 있는 쌍은
   Data/연도별_등급변화추적.csv로 신규중첩/중첩해소/위험상승/위험하락을 별도 관리한다.
   남은 불일치는 "자연스러운 변동"으로 단정하지 않고 연도불안정_원인분석.py로 원인을 확인.
   [2026-07-20(3) 추가] 팀원A가 독립적으로 만든 region_union_meta()를 채택 —
   합집합 겹침 여부를 "기간통합_지역겹침(참고)" 컬럼으로만 남기고 점수 산정에는 안 쓴다
   (region_overlap()과 완전히 분리). 팀원A 버전과 내 버전을 같은 데이터로 실행해
   32개 공통 컬럼 전부 바이트 단위 완전일치 확인 — 로직은 100% 같고, 이전에 있던 앵커
   건수 차이(122/357 vs 124/355)는 언니 쪽 로컬 앵커 CSV가 최신이 아니었던 게 원인이었다.
3. [재원흐름] 이미 25점 배점에서 제외되어 참고용 메타데이터로만 남아 있음(fiscal_score 참고,
   현행 유지) — "중복수급"이라는 단정적 표현은 "중복수혜 가능성/노출도"로 문서 전반에서 통일.
4. [κ=0.687] "목표 0.7에 근접"처럼 완곡하게 쓰지 말고 "목표 미달"로 명시. 2인 라벨링만으로는
   최종검증 근거로 부족하므로 제3의 독립 평가자 검증이 필요 — 아직 미착수, 후속 과제로 명시.
5. [용어] "수동 오버라이드"라는 표현이 "사람이 모델을 임의로 뒤집었다"는 인상을 줄 수 있어
   문서·발표자료에서는 "자동선별 + 근거기반 판정"(2단계 하이브리드 검토)으로 서술. 코드의
   anchor_override() 함수명 자체는 21건의 앵커 데이터와 다른 스크립트가 참조하고 있어 이름은
   유지하되, 사람이 보는 설명 텍스트만 재프레이밍한다.
"""
import re
import difflib
import pandas as pd

ROLE_SUFFIX_PAT = re.compile(
    r"(운영비?|인건비|인력\s*(지원|배치|교육)?|사업비|사업\s*관리비|관리비|전담|지원단|평가|위탁|"
    r"모니터링|홍보|시스템\s*(기능개선|운영)?|경상보조|민경보|자경보|이월|추가\s*지원|추가|"
    r"장려금|지원금|보조금|사업\s*운영|운영\s*지원)"
)
FILLER_PAT = re.compile(r"(지원|사업|운영|관리|추진|현황|현장|의|을|를|및)")


def strip_role_suffix(name: str) -> str:
    """이름에서 역할성분 접미사를 제거해 '기저 사업명(base stem)'을 근사한다."""
    n = re.sub(r"\(.*?\)", "", str(name))
    n = ROLE_SUFFIX_PAT.sub("", n).strip()
    return n


def is_role_separated(name_a: str, name_b: str) -> bool:
    """두 이름이 같은 base stem에서 역할(회계유형·대상모듈·운영vs사업비·지급수단)만 다른지 판정."""
    base_a, base_b = strip_role_suffix(name_a), strip_role_suffix(name_b)
    # [버그수정] "사업관리비"처럼 이름 전체가 회계용어뿐이면 strip 결과가 빈 문자열이 되고,
    # 아래 difflib 분기에서 `base_b or name_b`가 다시 원본(name_b)으로 되돌아가 스트립 자체가
    # 무의미해짐("어선임대비지원 vs 사업관리비" 실측에서 발견, 2026-07-16). 이미 θ>=0.70
    # 유사도 스크리닝을 통과했다는 건 두 이름이 주제적으로 이미 연관됐다는 뜻이라, 한쪽이
    # 순수 회계용어뿐이면 그 자체로 상대 사업의 회계항목일 가능성이 높다고 본다.
    if name_a.strip() and name_b.strip() and (not base_a or not base_b):
        return True
    if base_a and base_b and (base_a == base_b or base_a in base_b or base_b in base_a):
        return True
    clean_a = FILLER_PAT.sub("", base_a or name_a)
    clean_b = FILLER_PAT.sub("", base_b or name_b)
    if not clean_a or not clean_b:
        return False
    if min(len(clean_a), len(clean_b)) < 4:
        return False
    # [정직한 한계 표기, 2026-07-21] 0.75(유사도 컷)와 위 4(최소 글자수)는 팀 설계 선택이다.
    # 이 필터는 채점 이전 하드게이트라 193쌍 라벨 표본과 대상이 겹치지 않아 목적유사도
    # 0.85(판정지침 §8-1)처럼 라벨 대조로 검증하기 어렵다 — 억지로 사후 근거를 만들지
    # 않고 "정량 최적화 대상 아님"으로 정직하게 남긴다.
    ratio = difflib.SequenceMatcher(None, clean_a, clean_b).ratio()
    return ratio >= 0.75


def region_overlap(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str, year: str) -> tuple[bool, int, int, int, float, set]:
    """두 내역사업이 실제로 같은 시군구에서 동시에 존재하는지 + 겹침비율(작은 쪽 기준) + 겹치는 지역 집합.
    [2026-07-20 4차 멘토링 반영 — 연도 합집합 되돌림] 2026-07-18에는 특정 연도 스냅샷만 보면
    등급이 흔들리는 문제(양연도 존재 161쌍 중 39쌍 불일치)를 줄이려고 2024+2025 등록 지역을
    합쳐서(연도 무관 합집합) 계산했었다(19쌍으로 감소). 그런데 멘토가 이 방식은 "시간정보 누수
    위험"이라고 지적했다 — 예: 2024년엔 A가 서울에만, B가 부산에만 있어 안 겹쳤는데 2025년에
    A가 부산으로 확장되면, 합집합 방식은 2024년 행에도 "서울·부산 겹침"을 역으로 반영해버린다.
    멘토 지침: "동일사업이라도 매년 대상·지역·한도가 바뀔 수 있어 연도 간 등급 차이는 오류가
    아니다 — 연도별로 등급을 따로 유지하는 게 정석." 그래서 해당 연도(year)에 실제 등록된 지역만
    보고 계산하도록 되돌린다. 남은 연도 간 불일치는 "자연스러운 변동"으로 단정하지 않고
    연도불안정_원인분석.py에서 개별 원인을 확인한다."""
    m_scope = m[m["SRC_YEAR"] == year]
    a = m_scope[m_scope["DTLBZ_ID"] == dtlbz_a]
    b = m_scope[m_scope["DTLBZ_ID"] == dtlbz_b]
    loc_a = set(zip(a["CTPRVN_NM"].fillna(""), a["SIGNGU_NM"].fillna("")))
    loc_b = set(zip(b["CTPRVN_NM"].fillna(""), b["SIGNGU_NM"].fillna("")))
    overlap = loc_a & loc_b
    n_a, n_b, n_ov = len(loc_a), len(loc_b), len(overlap)
    narrow_ratio = n_ov / min(n_a, n_b) if min(n_a, n_b) else 0.0
    return n_ov > 0, n_a, n_b, n_ov, narrow_ratio, overlap


def region_union_meta(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str) -> str:
    """[2026-07-20 4차 멘토링 반영, 팀원A 구현 채택] 기간통합정보(참고용, 판단에는 미사용) —
    2024·2025 합집합 기준으로 겹쳤는지만 별도 컬럼으로 남긴다. region_overlap()이 연도별로
    되돌아간 뒤에도 "두 해 통틀어 한 번이라도 겹쳤나"는 추세 해석에 유용한 참고정보라, 멘토가
    말한 "지역 합집합은 연도별 점수에 넣지 말고 기간통합정보 정도로만 쓰라"를 그대로 구현한다.
    구조점수·등급 산정에는 전혀 반영되지 않는다."""
    scope = m[m["SRC_YEAR"].isin(["2024", "2025"])]
    a = scope[scope["DTLBZ_ID"] == dtlbz_a]
    b = scope[scope["DTLBZ_ID"] == dtlbz_b]
    la = set(zip(a["CTPRVN_NM"].fillna(""), a["SIGNGU_NM"].fillna("")))
    lb = set(zip(b["CTPRVN_NM"].fillna(""), b["SIGNGU_NM"].fillna("")))
    return "기간통합겹침" if (la & lb) else "기간통합비겹침"


def funding_structure(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str, year: str) -> str:
    """[한계 있음, 문서화용] DDTLBZ_ID(개별 공모) 공유 여부로 재원흐름 근사 시도.
    DDTLBZ_ID는 17,382건 전부 정확히 1개의 DTLBZ_ID에만 속해(2026-07-16 확인) 서로 다른
    DTLBZ를 비교하는 이 grain에서는 항상 '독립병렬'이 나오는 동어반복 — 판별 신호는
    못 되지만, "회계항목만 분리된 것 아니냐"는 반박을 구조적으로 배제하는 근거로 남김."""
    sub = m[m["SRC_YEAR"] == year]
    parents_a = set(sub[sub["DTLBZ_ID"] == dtlbz_a]["DDTLBZ_ID"].dropna())
    parents_b = set(sub[sub["DTLBZ_ID"] == dtlbz_b]["DDTLBZ_ID"].dropna())
    return "공유구조" if (parents_a & parents_b) else "독립병렬"


def same_base_program(dtlbz_a: str, dtlbz_b: str) -> bool:
    """[2026-07-18 명확화] DTLBZ_ID 문자열 앞 16자리(15자리 코드+영문 접두)가 같은지 판정 —
    사업'명'의 글자 유사도가 아니라 정부가 부여한 ID 자체의 구조적 접두 일치다(회계연도·부처
    코드 뒤에 붙는 세부 일련번호만 다름 = 같은 코드 계열에서 파생된 세부 회계항목일 가능성).
    팀원이 "동일base=True인데 DTLBZ가 전부 다르다"고 지적한 건 이 함수를 이름 유사도 휴리스틱
    으로 오해한 것 — DTLBZ_ID 자체를 비교하므로 두 ID가 완전히 다른 문자열이면(이름이 아무리
    비슷해도) 반드시 False다. 출력 컬럼명도 '동일base(ID접두사일치)'로 바꿔 혼동을 없앤다."""
    if len(dtlbz_a) != 20 or len(dtlbz_b) != 20:
        return False
    return dtlbz_a[:16] == dtlbz_b[:16]


def first_year(m: pd.DataFrame, dtlbz_id: str) -> str | None:
    yrs = m[m["DTLBZ_ID"] == dtlbz_id]["SRC_YEAR"].unique()
    return min(yrs) if len(yrs) else None


def identical_purpose(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str, year: str) -> bool:
    """[보강, 2026-07-16] 목적문(DTLBZ_BSNS_PURPS_DC)이 완전히 동일하면 같은 사업의 회계
    분리이거나 예산서 보일러플레이트 재사용일 가능성이 높다 — "청년농업인영농정착지원금
    vs 선발운영비"(둘 다 목적문 "청년 농업인 영농정착 지원"으로 완전 일치, base도 바로
    다음 코드) 실측에서 발견. 하드게이트가 아니라 구조점수 감점 요인으로만 사용 —
    예비농업인교육지원/영농창업특성화대학처럼 목적문은 같아도 실제로는 전달체계가 달라
    완전 확정이 안 되는 사례도 있었기 때문(2026-07-16 §C18 검증)."""
    sub = m[m["SRC_YEAR"] == year]
    pa = sub[sub["DTLBZ_ID"] == dtlbz_a]["DTLBZ_BSNS_PURPS_DC"].dropna()
    pb = sub[sub["DTLBZ_ID"] == dtlbz_b]["DTLBZ_BSNS_PURPS_DC"].dropna()
    if len(pa) == 0 or len(pb) == 0:
        return False
    return pa.iloc[0].strip() == pb.iloc[0].strip()


def temporal_split(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str) -> bool:
    """[핵심 보강, 2026-07-16] same_base_program이어도 두 DTLBZ가 같은 해에 함께
    시작됐으면(flagship: 가족돌봄청년/고립은둔청년 둘 다 2024년 최초등장) 회계분리
    신호로 보지 않는다. 최초등장연도가 다를 때만(청년성장 2024 -> 직장적응지원 2025,
    실제로 2025년에 새로 파생됨을 실측 확인) '한쪽이 나중에 갈라져 나온 것'으로 간주."""
    if not same_base_program(dtlbz_a, dtlbz_b):
        return False
    ya, yb = first_year(m, dtlbz_a), first_year(m, dtlbz_b)
    return ya is not None and yb is not None and ya != yb


def exclusion_state(m: pd.DataFrame, dtlbz_id: str, year: str, regions: set) -> str:
    """[서면 코멘트 §2/§3 반영] 배제규정을 이진이 아니라 3-state로 판정:
    '있음'(겹치는 지역 공모 텍스트에 '중복' 키워드 확인) /
    '없음'(텍스트는 있는데 중복 언급 없음 — 실제로 없다고 볼 근거 있음) /
    '확인불가'(겹치는 지역의 공모에 EXCL_TRGET_CN 텍스트 자체가 없음 — 데이터 누락과
    실제 부재를 구분하지 않으면 "정보 부족 = 위험 높음"으로 잘못 몰릴 수 있음)."""
    sub = m[(m["SRC_YEAR"] == year) & (m["DTLBZ_ID"] == dtlbz_id)]
    loc = list(zip(sub["CTPRVN_NM"].fillna(""), sub["SIGNGU_NM"].fillna("")))
    mask = [l in regions for l in loc]
    excl = sub.loc[mask, "EXCL_TRGET_CN"] if any(mask) else sub["EXCL_TRGET_CN"].iloc[0:0]
    excl_text = excl.fillna("").astype(str)
    non_empty = excl_text[excl_text.str.len() >= 10]
    if len(non_empty) == 0:
        return "확인불가"
    if non_empty.str.contains("중복").any():
        return "있음"
    return "없음"


def combine_exclusion(state_a: str, state_b: str) -> str:
    """A/B 중 하나라도 '있음'이면 있음, 아니면 하나라도 '확인불가'면 확인불가, 아니면 없음."""
    if "있음" in (state_a, state_b):
        return "있음"
    if "확인불가" in (state_a, state_b):
        return "확인불가"
    return "없음"


def same_department(m: pd.DataFrame, dtlbz_a: str, dtlbz_b: str, year: str) -> bool:
    """[L4] 조치 연결용 scope 신호 — 두 내역사업의 소관부처(JRSD_NM)가 같은지."""
    sub = m[m["SRC_YEAR"] == year]
    dept_a = set(sub[sub["DTLBZ_ID"] == dtlbz_a]["JRSD_NM"].dropna())
    dept_b = set(sub[sub["DTLBZ_ID"] == dtlbz_b]["JRSD_NM"].dropna())
    if not dept_a or not dept_b:
        return False
    return bool(dept_a & dept_b)


def budget_estimate(m: pd.DataFrame, dtlbz_id: str, year: str) -> float:
    """[M4용, 2026-07-18 신규] 해당 연도 DTLBZ의 대표 예산(첫값, 합산금지 — L0 규칙과 동일한
    '연도별 대표=첫값' 원칙을 따름). TGYL_YEAR_BSNS_AMOUNT_num이 비어 있으면 0."""
    sub = m[(m["SRC_YEAR"] == year) & (m["DTLBZ_ID"] == dtlbz_id)]["TGYL_YEAR_BSNS_AMOUNT_num"].dropna()
    return float(sub.iloc[0]) if len(sub) else 0.0


# ── 점수 산정 (서면 코멘트 §1 예시 배점: 의미40 + 구조35 + 재정25 = 100) ──────

THETA_LOW = 0.70  # L1 스크리닝 하한(선행 θ밴드 실측 보정 결과)


def semantic_score(sim: float) -> float:
    """의미적 유사성(0~40) — θ_low(0.70)=0점, 1.00=40점으로 선형 스케일."""
    return round(40 * max(0.0, min(1.0, (sim - THETA_LOW) / (1.0 - THETA_LOW))), 1)


def structural_score(narrow_ratio: float, split_flag: bool, purpose_dup: bool) -> float:
    """구조적 중첩성(0~35) — 자동화된 신호는 현재 지역중첩비율뿐(작은 쪽 기준).
    [한계, 증거확신도에 반영] 신청자격·창업단계·지원항목의 세부 중첩은 데이터 미비로
    자동 측정 못 함 — 정성검증 단계에서 보강 필요.
    temporal_split(한쪽이 나중에 파생된 회계분리 신호) 또는 purpose_dup(목적문 완전동일
    — 청년농업인영농정착지원금/선발운영비 실측에서 발견)이면 강하게 감점.
    [정직한 한계 표기, 2026-07-21] ×0.3이라는 감점 배수 자체(왜 0.5나 0.2가 아닌지)는
    팀 설계 선택이며 정량 최적화를 거치지 않았다 — "강하게 감점"이라는 정성적 의도만
    있고 수치 도출 과정은 없다."""
    base = 35 * narrow_ratio
    if split_flag or purpose_dup:
        base *= 0.3
    return round(base, 1)


def fiscal_score(excl_state: str) -> float:
    """재정·제도적 위험(0~25) — 배제(중복수혜 방지)규정 상태만으로 채점.
    [재설계, 2026-07-18] 원래는 재원흐름(독립병렬=15) + 배제규정(0~10)으로 나눠 배점했으나,
    funding_structure()가 항상 '독립병렬'만 반환하는 동어반복(서로 다른 DTLBZ를 비교하는
    이 grain에서는 구조상 항상 성립, 17,382/17,382 전수 확인)이라 변별력이 0임을 팀원이
    라벨링 8쌍 정성 대조로 독립 재확인했다(KURE_등급표_전수점검_20260717.md 의심3).
    재원흐름은 '쌍 등급 근거'에서 완전히 빼고(참고용으로만 CSV에 남김), 25점 전부를
    '동일 수혜자가 두 사업을 동시수급하지 못하게 막는 규정이 있는가'(배제규정)로 채점한다
    — 이게 바로 팀원이 제안한 "재원흐름 대신 중복수혜 방지 여부로" 재정의다.
    [정직한 한계 표기, 2026-07-21] 12.5는 0(있음)과 25(없음)의 정확한 중점 — "확인불가"를
    위험이 있다/없다 어느 쪽으로도 단정하지 않고 불확실성 자체를 점수로 표현한 설계
    선택이다. 다른 수치(예: 15나 10)로 검증한 적은 없어 "왜 정확히 절반이어야 하는가"는
    통계적으로 최적화된 값이 아니라 논리적 기본값(불확실=중간)임을 밝혀둔다."""
    return {"없음": 25.0, "확인불가": 12.5, "있음": 0.0}[excl_state]


def grade_from_score(total: float, role_sep: bool, reg_overlap: bool,
                      split_flag: bool, purpose_dup: bool) -> str:
    """[서면 코멘트 §3] 적색 = '최우선 심층검토'(중복 강력의심 아님). 총점 75 이상
    + 필수조건(회계분리·목적문동일 아님)을 함께 충족해야만 부여.
    [2026-07-18] red_gate에서 funding_struct 조건 제거 — 항상 '독립병렬'인 동어반복이라
    (fiscal_score 재설계 참고) 게이트로서 아무것도 걸러내지 않았음(no-op).

    [정직한 한계 표기, 2026-07-21] 75점은 교수 서면코멘트 PDF p.7에 명시된 값이지만,
    50점(주황)·30점(황색) 컷은 팀이 설정한 실무적 구간이며 75점과 달리 검증된 값이
    아니다. 실제로 두 갈래로 재확인했다: (1) 총점 분포에 30·50 근처 자연공백이 있는지
    817개 전수를 1점 단위로 확인 — 완전히 연속적이라 자연 경계 없음. (2) 193쌍 라벨
    (중복/연계/별개)로 최적 컷을 역산하는 방법도 검토했으나, 이건 "관계유형 라벨을
    위험등급 배점에 그대로 반영하지 말라"는 4차 멘토링 지침(§0 참고)을 그대로 위반하는
    방법이라 채택하지 않았다. 대신 컷 자체의 민감도분석(게이트컷_민감도분석.py)으로
    "50/30을 40~60/20~40 범위에서 흔들어도 헤드라인(comp=222·가족돌봄)은 전부 🟠 유지,
    검토대상 규모만 35~228건으로 크게 변동"함을 확인 — 배점 민감도분석과 동일한
    "순위·헤드라인은 비교적 강건, 절대 컷은 선택 의존적" 결론이다."""
    if role_sep:
        return "⚪ 정상(역할분리)"
    if not reg_overlap:
        return "⚪ 정상(지역비중첩)"
    red_gate = (not split_flag) and (not purpose_dup)
    if total >= 75 and red_gate:
        return "🔴 적색(최우선 심층검토)"
    if total >= 50:
        return "🟠 주황(검토필요)"
    if total >= 30:
        return "🟡 황색(연계·조정 후보)"
    return "🟡 황색(스크리닝단계)"


def confidence_level(excl_state: str, narrow_ratio: float) -> str:
    """[서면 코멘트 §2] 위험등급과 분리된 증거확신도 축(높음/보통/낮음).
    [버그수정, 첫 실행에서 발견] 배제규정 '확인불가' 단독으로 낮음을 매겼더니 EXCL_TRGET_CN
    필드 자체가 원래 희소해서(겹치는 지역 기준 87~88%가 확인불가) 817건 중 740건(90%)이
    전부 '낮음'으로 쏠려 축이 무의미해짐. 지역겹침비율은 원본 공모 데이터에서 직접 집계한
    '하드 팩트'라 배제규정 부재와 다르게 취급 — 지역겹침이 뚜렷(0.1 이하 또는 0.9 이상)하면
    배제규정 정보가 없어도 확신도를 깎지 않는다. 두 신호가 '함께' 약할 때만 낮음으로 판정."""
    region_decisive = narrow_ratio <= 0.1 or narrow_ratio >= 0.9
    if excl_state != "확인불가" and region_decisive:
        return "높음"
    if excl_state == "확인불가" and not region_decisive:
        return "낮음"
    return "보통"


def load_anchors() -> dict:
    """정답 앵커(알려진사례_정답앵커.csv) — DTLBZ_ID 쌍이 일치하면 등급을 강제 보정.
    [2026-07-18 재설계] 기존엔 사업명 부분일치(substring)로 매칭해서 같은 날 두 사람(팀원B·팀원A)이
    각자 독립적으로 오매칭 버그를 발견하는 일이 있었다("_이월" 변형이 원본 앵커에 잘못 끌려들어오는
    문제, 그다음엔 exact-match로 고쳤다가 짧은 핵심어 앵커가 아예 안 걸리는 문제). 근본 원인은
    "이름 문자열로 사업을 특정하려 한 것" 자체였다 — 정부가 이미 20자리 DTLBZ_ID로 각 내역사업을
    유일하게 식별해주므로, 앵커도 이름이 아니라 ID로 걸면 이런 매칭 모호성 자체가 원천 소거된다.
    사업명 칸(사업A/사업B)은 사람이 읽고 확인하는 용도로 남기고, 실제 매칭은 DTLBZ_ID_A/DTLBZ_ID_B
    칸(빈 값이면 이 앵커는 미적용 — sanity/참고용 항목)으로만 한다."""
    try:
        anc = pd.read_csv("Data/알려진사례_정답앵커.csv", dtype=str)
    except FileNotFoundError:
        return {}

    def map_verdict(v: str) -> str | None:
        v = v.strip()
        if v.startswith("조정검토후보") or v.startswith("진짜후보"):
            if "표기변형" in v:
                return "🟡 황색(앵커·표기변형)"
            return "🔴 적색(앵커확정·진짜후보)"
        if v.startswith("위양성"):
            return "⚪ 정상(앵커확정·위양성)"
        if v.startswith("완전동일"):
            return "⚪ 정상(앵커확정·동일사업)"
        if v.startswith("재검증필요"):
            return "🟠 주황(앵커·재검증필요)"
        return None

    out: dict = {}
    sources: dict[frozenset, tuple[str, str]] = {}  # key -> (사례명, 기대판정) — 모순 탐지용
    for _, r in anc.iterrows():
        id_a = str(r.get("DTLBZ_ID_A", "")).strip()
        id_b = str(r.get("DTLBZ_ID_B", "")).strip()
        if not id_a or not id_b or id_a == "nan" or id_b == "nan":
            continue  # ID 미기재 항목(sanity/참고용) — 실제 파이프라인에 적용 안 함
        key = frozenset([id_a, id_b])
        grade = map_verdict(r["기대판정"])
        label = str(r["사례명"]).strip()
        raw_verdict = str(r["기대판정"]).strip()
        if key in sources and sources[key][1] != raw_verdict:
            prev_label, prev_verdict = sources[key]
            raise ValueError(
                f"[앵커 모순] 같은 DTLBZ_ID 쌍({id_a} <-> {id_b})에 서로 다른 판정이 등록됨: "
                f"'{prev_label}'={prev_verdict!r} vs '{label}'={raw_verdict!r}. "
                f"알려진사례_정답앵커.csv에서 둘 중 하나를 지우거나 통일한 뒤 다시 실행하세요."
            )
        sources[key] = (label, raw_verdict)
        out[key] = grade
    return out


def anchor_override(dtlbz_a: str, dtlbz_b: str, anchors: dict) -> str | None:
    """DTLBZ_ID 쌍이 앵커에 등록돼 있으면 보정된 등급을 반환, 없으면 None. ID는 정부가 부여한
    유일 식별자라 이름과 달리 부분일치·표기변형 문제가 애초에 발생하지 않는다."""
    return anchors.get(frozenset([dtlbz_a, dtlbz_b]))


def main():
    m = pd.read_csv("Data/사업마스터_공모.csv", dtype=str)
    anchors = load_anchors()
    print(f"[0] 정답 앵커 {len(anchors)}건 로드", flush=True)
    all_rows = []
    n_overridden = 0
    for year in ["2024", "2025"]:
        pairs = pd.read_csv(f"Data/KUREv1_내역쌍유사도_{year}.csv", dtype=str)
        pairs["sim"] = pairs["sim"].astype(float)
        print(f"[{year}] 입력 쌍 {len(pairs)}건 채점 중...", flush=True)
        for _, r in pairs.iterrows():
            a_id, b_id = r["DTLBZ_ID_A"], r["DTLBZ_ID_B"]
            role_sep = is_role_separated(r["NM_A"], r["NM_B"])
            overlap, n_a, n_b, n_ov, narrow_ratio, ov_regions = region_overlap(m, a_id, b_id, year)
            union_meta = region_union_meta(m, a_id, b_id)
            excl_a = exclusion_state(m, a_id, year, ov_regions)
            excl_b = exclusion_state(m, b_id, year, ov_regions)
            excl_combined = combine_exclusion(excl_a, excl_b)
            fund_struct = funding_structure(m, a_id, b_id, year)
            same_dept = same_department(m, a_id, b_id, year)
            budget_ab = budget_estimate(m, a_id, year) + budget_estimate(m, b_id, year)
            same_base = same_base_program(a_id, b_id)
            split_flag = temporal_split(m, a_id, b_id)
            purpose_dup = identical_purpose(m, a_id, b_id, year)

            sem = semantic_score(r["sim"])
            struct = structural_score(narrow_ratio, split_flag, purpose_dup)
            fisc = fiscal_score(excl_combined)
            total = round(sem + struct + fisc, 1)

            grade = grade_from_score(total, role_sep, overlap, split_flag, purpose_dup)
            conf = confidence_level(excl_combined, narrow_ratio)

            override = anchor_override(a_id, b_id, anchors)
            if override is not None and override != grade:
                grade = override
                n_overridden += 1

            # [조치제안, 2026-07-18 완화] 🔴만 "통폐합 검토"/"부처간 조정 필요"를 확정적으로
            # 제안한다. 🟠는 총점 50~74점 구간이라 아직 확정적 조치를 말할 근거가 부족한데도
            # 기존 코드가 🔴와 똑같이 "통폐합 검토"를 붙이고 있었다 — 팀원이 🟠 표본 8쌍을
            # 원문 대조했더니 실질 중복은 0건(연계7·별개1)이었던 것과 직접 충돌하는 과대표시
            # (KURE_등급표_전수점검_20260717.md 의심1). 🟠는 "정성검증 권고"로만 낮춘다.
            if grade.startswith("🔴"):
                scope_action = "통폐합 검토" if same_dept else "부처간 조정 필요"
            elif grade.startswith("🟠"):
                scope_action = "정성검증 권고(유사·의심)"
            else:
                scope_action = ""

            all_rows.append({
                "year": year, "sim": r["sim"], "NM_A": r["NM_A"], "NM_B": r["NM_B"],
                "의미점수": sem, "구조점수": struct, "재정점수": fisc, "총점": total,
                "등급": grade, "증거확신도": conf,
                "역할분리": role_sep, "지역겹침": overlap, "지역A수": n_a, "지역B수": n_b,
                "겹치는지역수": n_ov, "겹침비율": round(narrow_ratio, 3), "기간통합_지역겹침(참고)": union_meta,
                "배제규정A": excl_a, "배제규정B": excl_b, "재원흐름(참고용,미채점)": fund_struct,
                "동일base(ID접두사일치)": same_base, "회계분리(시차)": split_flag, "목적문동일": purpose_dup,
                "동일부처": same_dept, "조치제안": scope_action, "예산합(참고)": budget_ab,
                "DTLBZ_ID_A": a_id, "DTLBZ_ID_B": b_id,
            })
    out = pd.DataFrame(all_rows).sort_values(["등급", "총점"], ascending=[True, False])

    # ── [2026-07-18 신규] 교수 "4메트릭" 프레임과의 용어 정합 + M4(조치가능성·영향) 신설 ──
    # 교수(2026-07-16)가 심층검증 후보군 로직을 "4가지 메트릭"으로 요구했는데 3개만 제시하고
    # (의미적유사성/구조적중첩성/제도재정위험성) 4번째는 미기재였다. 팀원(팀원B·유민)이 별도
    # 파이프라인에서 M1~M3를 우리 점수와 동일 자산으로 계산하고 M4를 "조치가능성·영향"으로
    # [제안]했다(4메트릭_후보군로직_20260717.md — 4번째는 교수 확인 전까지 확정 아님).
    # 여기서는 우리 등급(🔴🟠🟡⚪)의 산정 로직 자체는 바꾸지 않는다 — 이미 앵커·ablation·2인
    # 라벨링(κ=0.687)으로 검증된 자산이라 구조를 흔들 이유가 없다. 대신 M1~M3를 우리 점수의
    # 별칭(0~1 재척도)으로 병기하고, M4를 새 컬럼으로 추가해 "같은 등급 안에서 뭘 먼저 볼지"
    # 우선순위 정렬에 쓴다 — 팀원 설계(우선순위점수=0.5·M3+0.5·M4)를 그대로 따르되 M3는 우리
    # 재정점수(=팀원 M3와 같은 배제규정 신호)를 재사용한다.
    out["M1_의미유사"] = (out["의미점수"] / 40.0).round(3)
    out["M2_구조중첩"] = (out["구조점수"] / 35.0).round(3)
    out["M3_제도재정위험"] = (out["재정점수"] / 25.0).round(3)
    scope_component = out["동일부처"].map({True: 1.0, False: 0.5})
    budget_rank = out["예산합(참고)"].rank(pct=True)  # 전체쌍 대비 백분위(이상치에 덜 민감)
    out["M4_조치가능성영향[제안]"] = (0.5 * scope_component + 0.5 * budget_rank).round(3)
    out["우선순위점수[제안]"] = (0.5 * out["M3_제도재정위험"] + 0.5 * out["M4_조치가능성영향[제안]"]).round(3)

    out.to_csv("Data/조기경보_등급화_결과.csv", index=False, encoding="utf-8-sig")

    # ── [2026-07-20 4차 멘토링 반영] 연도별 등급 변화추적 — 병합 대신 나란히 비교 ──
    # 멘토: "연도별로 등급을 따로 유지하되, 2개년 모두 있는 쌍은 신규중첩/중첩해소/위험상승/
    # 위험하락/연속고위험 같은 변화 변수로 별도 관리하라." 등급을 하나로 합치지 않고, 두 연도
    # 행을 나란히 놓고 변화 유형만 얹는 방식으로 구현한다. 현재 상태 표시는 최신연도(2025) 우선.
    def _grade_rank(g: str) -> int:
        if g.startswith("🔴"):
            return 5
        if g.startswith("🟠"):
            return 4
        if g.startswith("🟡 황색(연계"):
            return 3
        if g.startswith("🟡"):
            return 2
        return 1

    key_cols = ["DTLBZ_ID_A", "DTLBZ_ID_B"]
    y24 = out[out["year"] == "2024"].set_index(key_cols)
    y25 = out[out["year"] == "2025"].set_index(key_cols)
    both = y24.index.intersection(y25.index)
    track_rows = []
    for k in both:
        r24, r25 = y24.loc[k], y25.loc[k]
        rank24, rank25 = _grade_rank(r24["등급"]), _grade_rank(r25["등급"])
        if rank25 > rank24:
            change = "위험상승"
        elif rank25 < rank24:
            change = "위험하락"
        elif rank24 >= 4:
            change = "연속고위험"
        elif rank24 <= 1:
            change = "연속정상"
        else:
            change = "연속유지(중간)"
        if (not r24["지역겹침"]) and r25["지역겹침"]:
            change += "+신규중첩"
        elif r24["지역겹침"] and (not r25["지역겹침"]):
            change += "+중첩해소"
        track_rows.append({
            "DTLBZ_ID_A": k[0], "DTLBZ_ID_B": k[1], "NM_A": r25["NM_A"], "NM_B": r25["NM_B"],
            "2024등급": r24["등급"], "2025등급": r25["등급"],
            "2024지역겹침": r24["지역겹침"], "2025지역겹침": r25["지역겹침"],
            "2024총점": r24["총점"], "2025총점": r25["총점"],
            "변화유형": change, "현재상태(2025기준)": r25["등급"],
        })
    track = pd.DataFrame(track_rows).sort_values("변화유형")
    track.to_csv("Data/연도별_등급변화추적.csv", index=False, encoding="utf-8-sig")
    n_flip = (track["변화유형"].isin(["위험상승", "위험하락"]) |
              track["변화유형"].str.contains(r"\+")).sum()
    print(f"\n2개년 모두 존재하는 쌍: {len(track)}건, 등급 랭크 변화 또는 지역중첩 변화: {n_flip}건")
    print("변화유형 분포:")
    print(track["변화유형"].value_counts().to_string())

    print(f"\n앵커로 강제보정된 건수: {n_overridden}")
    print(f"저장: Data/조기경보_등급화_결과.csv ({len(out)}행)")
    print("\n등급 분포:")
    print(out["등급"].value_counts().to_string())
    print("\n증거확신도 분포:")
    print(out["증거확신도"].value_counts().to_string())
    print("\n🔴 적색(최우선 심층검토) 전체:")
    red = out[out["등급"].str.startswith("🔴")].sort_values("총점", ascending=False)
    for _, r in red.iterrows():
        print(f"  [{r['year']}] 총점{r['총점']} (의미{r['의미점수']}+구조{r['구조점수']}+재정{r['재정점수']}) "
              f"확신도={r['증거확신도']} | {r['NM_A']} <-> {r['NM_B']}")


if __name__ == "__main__":
    main()