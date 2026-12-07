"""생명보험 페이지 HTML(탭별 표/차트 자리) 생성. 데이터는 life_data.py, 그리는 건 kis_charts.js(저축은행·증권사·카드사·부동산신탁과 공용).

항목은 신평사(한신평/한기평/NICE) 생명보험 자료의 합집합을 따르되 숫자는 전부 FISIS. 비교선: 생명보험 전체(점선, FISIS 22개사 합산).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kis_charts import PERIOD_PRESETS, _table_html  # noqa: E402
from life_data import ALL_LABEL  # noqa: E402
from sec_charts import _grade_rank  # noqa: E402

TAB_LABELS = ["주요 지표", "최근 실적", "수익성", "보험영업", "보험부채·CSM", "자산건전성", "자본적정성", "유동성", "운용자산",
              "재무상태표", "손익계산서", "전체 리스트"]
COLUMNS = 3
DATA_ID = "kis-data-life"
LIST_ID = "kisCompanyList-life"

BREAK_NOTE = "2023년부터 IFRS17·K-ICS가 적용돼서 2022년까지의 값과 그대로 비교하기 어려워요. "


def _r(name, unit, key, indent=0, bold=False, fy=None):
    return (name, unit, fy or key, key, indent, bold)


def _flow_row(name, key, indent=0, bold=False):
    return (name, "eok", f"is_{key}_ltm", f"is_{key}", indent, bold)


BS_ROWS = [
    _r("운용자산", "eok", "bs_oper", 0, True), _r("현금및예치금", "eok", "bs_cash", 1), _r("유가증권", "eok", "bs_sec", 1),
    _r("대출채권(순)", "eok", "bs_loan", 1), _r("부동산", "eok", "bs_re", 1),
    _r("비운용자산", "eok", "bs_nonop"), _r("특별계정자산", "eok", "bs_special"), _r("총자산", "eok", "bs_asset", 0, True),
    _r("책임준비금", "eok", "bs_reserve", 0, True), _r("보험계약부채", "eok", "bs_ins_l", 1), _r("재보험계약부채", "eok", "bs_reins_l", 1),
    _r("투자계약부채", "eok", "bs_inv_l", 1), _r("계약자지분조정", "eok", "bs_pha"), _r("기타부채", "eok", "bs_oth_l"),
    _r("특별계정부채", "eok", "bs_spec_l"), _r("총부채", "eok", "bs_liab", 0, True),
    _r("자본금", "eok", "bs_capital"), _r("자본잉여금", "eok", "bs_capsur"), _r("신종자본증권", "eok", "bs_hybrid"),
    _r("이익잉여금", "eok", "bs_earn"), _r("해약환급금준비금", "eok", "bs_surr", 1), _r("대손준비금", "eok", "bs_bdres", 1),
    _r("자본조정", "eok", "bs_capadj"), _r("기타포괄손익누계액", "eok", "bs_oci"), _r("자기자본", "eok", "bs_equity", 0, True),
]

IS_ROWS = [
    ("보험손익", "ins", 0, True), ("보험수익(재보험수익 포함)", "ins_rev", 1, False), ("보험비용(재보험·기타사업비용 포함)", "ins_cost", 1, False),
    ("투자손익", "inv", 0, True), ("투자수익", "inv_rev", 1, False), ("투자비용", "inv_cost", 1, False),
    ("책임준비금전입액(2022년까지)", "resv", 0, False), ("영업이익", "op", 0, True), ("영업외손익", "nonop", 0, False),
    ("법인세차감전순이익", "pretax", 0, False), ("법인세비용", "tax", 0, False), ("당기순이익", "ni", 0, True),
]

NOTE_IS = (BREAK_NOTE + "2023년부터 보험수익 = 보험수익 + 재보험수익, 보험비용 = 보험서비스비용 + 재보험서비스비용 + 기타사업비용이에요. "
           "2022년까지는 보험영업수익·비용이고(보험료수익과 지급보험금이 그대로 들어가요) 책임준비금전입액이 따로 차감돼서 보험손익이 마이너스로 크게 나올 수 있어요.")

TAB_TABLES = {
    "주요 지표": {
        "title": "주요 지표 (단위: 억원, %, 배)",
        "note": "연도(12월) 열은 해당 연도 값(손익·보험료는 4개 분기 합계), 4분기 전·당분기 열은 해당 분기 값이에요. " + BREAK_NOTE
                + "비율 정의는 각 하위탭 표 아래 설명을 참고하세요.",
        "rows": [
            _r("총자산", "eok", "bs_asset", 0, True), _r("자기자본", "eok", "bs_equity"), _r("보험계약마진(CSM)", "eok", "li_csm"),
            _flow_row("수입보험료", "pm_total"), _flow_row("보험손익", "ins"), _flow_row("투자손익", "inv"), _flow_row("당기순이익", "ni", 0, True),
            _r("ROA", "pct", "pf_roa"), _r("ROE", "pct", "pf_roe"), _r("운용자산이익률", "pct", "pf_yield"),
            _r("가중부실자산비율", "pct", "aq_wnpl"), _r("고정이하자산비율", "pct", "aq_subr"),
            _r("지급여력비율(규제)", "pct", "cp_solv", 0, True), _r("지급여력비율(경과조치 전)", "pct", "cp_solv_pre"),
            _r("레버리지배율 (배)", "x", "cp_lev"), _r("유동성비율", "pct", "lq_ratio"), _r("총자산 점유율", "pct", "ms_asset"),
        ],
    },
    "수익성": {
        "title": "수익성 (단위: 억원, %)",
        "note": "금액은 연초부터 해당 분기까지의 누계예요(연도 12월 열은 연간). 총자산세전이익률·ROA·ROE는 누계를 연환산하고 총자산·자기자본은 (직전 결산말+해당 시점) 평균으로 계산했어요. "
                "보험손익/보험수익은 2023년부터만 계산해요. 운용자산이익률·보험금지급률·사업비율·위험보험료대 사망보험금 비율은 FISIS 경영효율지표 값이고, 생명보험 전체는 "
                "운용자산(이익률)·수입보험료(나머지) 가중평균이에요. 사업비율과 사망보험금 비율은 2022년까지만 있어요. " + NOTE_IS,
        "rows": [
            _r("보험수익", "eok", "is_ins_rev_ytd"), _r("보험비용", "eok", "is_ins_cost_ytd"), _r("보험손익", "eok", "is_ins_ytd", 0, True),
            _r("투자수익", "eok", "is_inv_rev_ytd"), _r("투자비용", "eok", "is_inv_cost_ytd"), _r("투자손익", "eok", "is_inv_ytd", 0, True),
            _r("책임준비금전입액(2022년까지)", "eok", "is_resv_ytd"), _r("영업이익", "eok", "is_op_ytd", 0, True),
            _r("법인세차감전순이익", "eok", "is_pretax_ytd"), _r("당기순이익", "eok", "is_ni_ytd", 0, True),
            _r("총자산세전이익률", "pct", "pf_roa_pre"), _r("총자산순이익률(ROA)", "pct", "pf_roa"), _r("자기자본순이익률(ROE)", "pct", "pf_roe"),
            _r("보험손익/보험수익", "pct", "pf_insm"), _r("운용자산이익률", "pct", "pf_yield"), _r("보험금지급률", "pct", "pf_payout"),
            _r("사업비율(2022년까지)", "pct", "pf_expense"), _r("사망보험금/위험보험료(2022년까지)", "pct", "pf_mort"),
        ],
    },
    "보험영업": {
        "title": "수입보험료·상품구성 (단위: 억원, %)",
        "note": "금액은 연초부터 해당 분기까지의 누계예요(연도 12월 열은 연간). 2022년까지 보장성·저축성은 일반계정 전체(단체 포함), 2023년부터는 일반계정 개인 기준이라 "
                "2023년부터 '단체·기타'가 생겨요. 상품구성 비중은 수입보험료 전체(일반+특별계정) 대비예요. 점유율은 FISIS 생보사 22곳 합계 대비 비중(누계)이고, "
                "월납 점유율은 월납보험료(초회+2회 이후) 기준이에요.",
        "rows": [
            _r("수입보험료", "eok", "is_pm_total_ytd", 0, True), _r("일반계정", "eok", "is_pm_gen_ytd", 1), _r("특별계정", "eok", "is_pm_special_ytd", 1),
            _r("보장성", "eok", "is_pm_prot_ytd"), _r("저축성", "eok", "is_pm_sav_ytd"), _r("퇴직연금", "eok", "is_pm_ret_ytd"),
            _r("변액보험", "eok", "is_pm_var_ytd"), _r("단체·기타", "eok", "is_pm_other_ytd"),
            _r("초회보험료", "eok", "is_pm_first_ytd"), _r("월납보험료", "eok", "is_pm_month_ytd"),
            _r("보장성 비중", "pct", "mix_prot"), _r("저축성 비중", "pct", "mix_sav"), _r("퇴직연금 비중", "pct", "mix_ret"),
            _r("변액보험 비중", "pct", "mix_var"), _r("단체·기타 비중", "pct", "mix_other"),
            _r("수입보험료 증가율(전년 동기 대비)", "pct", "gr_prem"), _r("수입보험료 점유율", "pct", "ms_prem"),
            _r("보장성보험료 점유율", "pct", "ms_prot"), _r("월납보험료 점유율", "pct", "ms_month"), _r("보험수익 점유율", "pct", "ms_rev"),
        ],
    },
    "보험부채·CSM": {
        "title": "보험부채·CSM (단위: 억원, %, 배) - 2023년부터",
        "note": "IFRS17 기준이라 2023년부터 있어요. 최선추정·위험조정은 보험계약부채의 잔여보장요소와 발생사고요소 합계예요. "
                "CSM/보험부채 = CSM ÷ (잔여보장요소의 최선추정+위험조정+CSM + 실적배당형 특별계정 보험계약부채)예요(한기평 방식: 발생사고부채·보험료배분접근법 부채 제외). "
                "CSM증가율은 전년말 대비, CSM 점유율은 FISIS 생보사 합계 대비 비중이에요.",
        "rows": [
            _r("책임준비금", "eok", "bs_reserve", 0, True), _r("보험계약부채", "eok", "bs_ins_l", 1), _r("재보험계약부채", "eok", "bs_reins_l", 1),
            _r("투자계약부채", "eok", "bs_inv_l", 1),
            _r("최선추정(BEL)", "eok", "li_bel"), _r("위험조정(RA)", "eok", "li_ra"), _r("보험계약마진(CSM)", "eok", "li_csm", 0, True),
            _r("보험료배분접근법 적용", "eok", "li_paa"), _r("특별계정 보험계약부채", "eok", "li_spec"),
            _r("CSM/보험부채", "pct", "li_csmr", 0, True), _r("CSM증가율(전년말 대비)", "pct", "gr_csm"),
            _r("CSM/자기자본 (배)", "x", "li_csm_eq"), _r("CSM 점유율", "pct", "ms_csm"),
        ],
    },
    "자산건전성": {
        "title": "자산건전성·자산위험 (단위: 억원, %)",
        "note": "가중부실자산비율 = 가중부실자산(고정 20%+회수의문 50%+추정손실 100%) ÷ 건전성분류대상자산, 고정이하자산비율 = 고정이하분류자산 ÷ 분류대상자산, "
                "연체율 = 1개월 이상 연체 대출채권 ÷ 대출채권, 충당금/고정이하대출 = 대출채권 대손충당금 ÷ 고정이하 대출채권이에요. "
                "안전자산비중 = (현금및예치금+국공채+특수채+금융채+보험약관대출) ÷ 운용자산, 위험자산비중 = (수익증권+기타유가증권+신용대출+기타대출) ÷ 운용자산이에요(한기평 산식을 FISIS에 적용). "
                "보험약관대출은 2023년부터 대출채권이 아니라 책임준비금에서 차감돼요.",
        "rows": [
            _r("건전성분류대상자산", "eok", "aq_total"), _r("고정이하자산", "eok", "aq_sub", 0, True), _r("가중부실자산", "eok", "aq_wasset"),
            _r("대출채권(분류 대상)", "eok", "aq_loan_total"), _r("고정이하 대출채권", "eok", "aq_loan_sub"), _r("대출채권 대손충당금", "eok", "ln_allow"),
            _r("연체 대출채권", "eok", "aq_delamt"),
            _r("가중부실자산비율", "pct", "aq_wnpl", 0, True), _r("고정이하자산비율", "pct", "aq_subr"), _r("고정이하여신비율(대출채권)", "pct", "aq_loan_subr"),
            _r("대출채권 연체율", "pct", "aq_delr"), _r("부동산담보대출 연체율", "pct", "aq_delr_re", 1), _r("신용대출 연체율", "pct", "aq_delr_cr", 1),
            _r("충당금/고정이하대출", "pct", "aq_cov"), _r("안전자산비중", "pct", "aq_safer"), _r("위험자산비중", "pct", "aq_riskr"),
        ],
    },
    "자본적정성": {
        "title": "자본적정성 (단위: 억원, %, 배)",
        "note": "지급여력비율 = 지급여력금액 ÷ 지급여력기준금액이에요. 2022년까지는 RBC, 2023년부터는 K-ICS 기준이에요. '규제' 비율은 경과조치를 적용한 회사는 적용 후, 아니면 적용 전 값이고, "
                "지급여력금액·기준금액·잉여자본도 같은 기준이에요. 레버리지배율은 2022년까지 (일반계정자산-미상각신계약비) ÷ 자기자본, 2023년부터 총자산 ÷ 자기자본이에요(한기평 산식). "
                "자기자본이 0 이하인 회사·시점의 레버리지는 비워 둬요.",
        "rows": [
            _r("지급여력금액", "eok", "cp_avail"), _r("지급여력기준금액", "eok", "cp_req"), _r("잉여자본", "eok", "cp_surplus"),
            _r("지급여력비율(규제)", "pct", "cp_solv", 0, True), _r("지급여력비율(경과조치 전)", "pct", "cp_solv_pre"),
            _r("자기자본", "eok", "bs_equity", 0, True), _r("자본금", "eok", "bs_capital", 1), _r("신종자본증권", "eok", "bs_hybrid", 1),
            _r("이익잉여금", "eok", "bs_earn", 1), _r("해약환급금준비금", "eok", "bs_surr", 1), _r("기타포괄손익누계액", "eok", "bs_oci", 1),
            _r("레버리지배율 (배)", "x", "cp_lev"), _r("자기자본비율(자기자본/총자산)", "pct", "cp_eqr"), _r("(자기자본+CSM)/총자산", "pct", "cp_csm_adj"),
        ],
    },
    "유동성": {
        "title": "유동성 (단위: 억원, %)",
        "note": "유동성비율 = 잔존만기 3개월 이내 유동성자산 ÷ 직전 1년간 월평균 지급보험금의 3개월분이에요. 2022년부터 국공채는 잔존만기와 관계없이 유동성자산에 들어가서 2022.Q4부터 비율이 크게 뛰어요. "
                "차입부채 = 차입금+사채예요.",
        "rows": [
            _r("유동성자산", "eok", "lq_assets"), _r("평균지급보험금(3개월분)", "eok", "lq_pay"), _r("유동성비율", "pct", "lq_ratio", 0, True),
            _r("현금및예치금", "eok", "bs_cash"), _r("현금및예치금/운용자산", "pct", "iv_cash_r"), _r("차입부채", "eok", "bs_borrow"),
        ],
    },
    "운용자산": {
        "title": "운용자산 구성 (단위: 억원, %)",
        "note": "비중은 운용자산(일반계정) 대비예요. 유가증권은 측정범주(당기손익·기타포괄손익·상각후원가·관계종속, 2022년까지는 당기손익·매도가능·만기보유·관계종속)를 합쳐 종류별로 다시 묶었어요. "
                "관계·종속기업투자의 '기타'는 수익증권에 넣었어요. 대출채권은 대손충당금 차감 후 순액이고 아래 세부 대출 항목은 차감 전 금액이에요.",
        "rows": [
            _r("운용자산", "eok", "bs_oper", 0, True), _r("현금및예치금", "eok", "bs_cash"), _r("유가증권", "eok", "bs_sec", 0, True),
            _r("주식·출자금", "eok", "iv_stock", 1), _r("국공채·특수채", "eok", "iv_gov", 1), _r("금융채", "eok", "iv_fin", 1), _r("회사채", "eok", "iv_corp", 1),
            _r("수익증권", "eok", "iv_fund", 1), _r("외화유가증권", "eok", "iv_fx", 1), _r("기타유가증권", "eok", "iv_etc", 1),
            _r("대출채권(순)", "eok", "bs_loan", 0, True), _r("보험약관대출(2022년까지)", "eok", "ln_policy", 1), _r("부동산담보대출", "eok", "ln_re", 1),
            _r("신용대출", "eok", "ln_cr", 1), _r("지급보증대출", "eok", "ln_guar", 1), _r("기타대출", "eok", "ln_etc", 1),
            _r("부동산", "eok", "bs_re"),
            _r("현금및예치금 비중", "pct", "iv_cash_r"), _r("유가증권 비중", "pct", "iv_sec_r"), _r("주식·출자금 비중", "pct", "iv_stock_r", 1),
            _r("국공채·특수채 비중", "pct", "iv_gov_r", 1), _r("금융채 비중", "pct", "iv_fin_r", 1), _r("회사채 비중", "pct", "iv_corp_r", 1),
            _r("수익증권 비중", "pct", "iv_fund_r", 1), _r("외화유가증권 비중", "pct", "iv_fx_r", 1), _r("기타유가증권 비중", "pct", "iv_etc_r", 1),
            _r("대출채권 비중", "pct", "iv_loan_r"), _r("부동산 비중", "pct", "iv_re_r"),
        ],
    },
    "재무상태표": {
        "title": "재무상태표 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. " + BREAK_NOTE
                + "보험계약부채 세부·해약환급금준비금은 2023년부터 있어요. 자료: FISIS(업무보고서).",
        "rows": BS_ROWS,
    },
    "손익계산서": {
        "title": "손익계산서 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 4개 분기 합계, 4분기 전·당분기 열은 해당 분기 금액(당분기)이에요. " + NOTE_IS,
        "rows": [(n, "eok", f"is_{k}_ltm", f"is_{k}", i, b) for n, k, i, b in IS_ROWS],
    },
}

EXTRA_TABLES = {
    "보험영업": [{
        "title": "보험계약 (일반계정, 단위: 억원, %)",
        "note": "보유계약은 해당 분기 말 금액, 신계약은 연초부터의 누계 금액이에요. 신계약률 = 신계약금액 ÷ 연초 보유계약금액, 효력상실해약률 = 효력상실·해약금액 ÷ (연초 보유계약+신계약금액)이고 "
                "분기 값은 연환산하지 않은 누계 기준이라 12월 말 값끼리 비교하세요. 생명보험 전체는 보유계약금액 가중평균이에요.",
        "rows": [
            _r("신계약금액", "eok", "is_ct_new_ytd"), _r("보유계약금액", "eok", "ct_hold", 0, True), _r("보장성 보유계약", "eok", "ct_hold_prot", 1),
            _r("보장성 보유계약 비중", "pct", "ct_protr"), _r("신계약률", "pct", "ct_newr"), _r("효력상실해약률", "pct", "ct_lapse"),
        ],
    }],
}

SECTION_TITLES = {
    "key": "주요 지표 추이 (비교선: 생명보험 전체)", "perf_trend": "회사별 추이", "pf": "수익성 추이 (비교선: 생명보험 전체)",
    "biz": "보험영업 (비교선: 생명보험 전체)", "li": "보험부채·CSM", "aq": "자산건전성·자산위험 (회색 선: 생명보험 전체)",
    "cp": "자본적정성 (회색 선: 생명보험 전체)", "lq": "유동성 (회색 선: 생명보험 전체)", "inv": "운용자산 (회색 선: 생명보험 전체)",
    "bs": "재무상태표 (단위: 억원)", "is": "손익계산서 (단위: 억원, 당분기)",
}

BLUE, RED, GRAY, ORANGE, GREEN, NAVY, GOLD, PURPLE = "#2980B9", "#E8312F", "#A6A6A6", "#ED7D31", "#70AD47", "#1F3864", "#F5B301", "#8E44AD"


def _row_charts(rows):
    out, parent = [], ""
    for name, unit, fy, key, indent, bold in rows:
        if indent == 0:
            parent = name
        title = name if indent == 0 else f"{parent} - {name}"
        out.append((key, title, "억원", "bar", None))
    return out


def _c(key, title, metric, unit="%", gray=True):
    extra = {"k": metric}
    if gray:
        extra["gray"] = True
    return (key, title, unit, "cmp3", extra)


def _a(key, title, metric, unit="%"):
    return (key, title, unit, "allco", {"k": metric, "pair": 1})


SECTIONS = {
    "key": [
        _c("key_roa", "ROA", "pf_roa", gray=False), _c("key_roe", "ROE", "pf_roe", gray=False), _c("key_yield", "운용자산이익률", "pf_yield", gray=False),
        _c("key_wnpl", "가중부실자산비율", "aq_wnpl"), _c("key_del", "대출채권 연체율", "aq_delr"), _c("key_csmr", "CSM/보험부채", "li_csmr"),
        _c("key_solv", "지급여력비율(규제)", "cp_solv"), _c("key_lev", "레버리지배율", "cp_lev", "배"), _c("key_lq", "유동성비율", "lq_ratio"),
    ],
    "perf_trend": [
        ("pr_ni", "당기순이익", "억원", "bar", None), ("pr_ins", "보험손익", "억원", "bar", None), ("pr_inv", "투자손익", "억원", "bar", None),
        ("pr_dual", "당기순이익 / ROA", "억원 / %", "dual", {"bar": "is_ni", "line": "pf_roa_q", "bn": "당기순이익", "ln": "ROA(우, 분기 연율화)"}),
        ("pr_prem", "수입보험료", "억원", "bar", None),
        _c("pr_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False),
    ],
    "pf": [
        ("pf_c_ins", "보험손익", "억원", "bar", None), ("pf_c_inv", "투자손익", "억원", "bar", None), ("pf_c_ni", "당기순이익", "억원", "bar", None),
        ("pf_c_rev", "보험수익", "억원", "bar", None), ("pf_c_cost", "보험비용", "억원", "bar", None), ("pf_c_op", "영업이익", "억원", "bar", None),
        _c("pf_c_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False), _c("pf_c_roa4", "ROA (4분기 누적)", "pf_roa_4", gray=False),
        _c("pf_c_roe", "ROE (분기 연율화)", "pf_roe_q", gray=False),
        _c("pf_c_pre", "총자산세전이익률", "pf_roa_pre", gray=False), _c("pf_c_insm", "보험손익/보험수익", "pf_insm", gray=False),
        _c("pf_c_yield", "운용자산이익률", "pf_yield", gray=False),
        _c("pf_c_payout", "보험금지급률", "pf_payout", gray=False), _c("pf_c_exp", "사업비율 (2022년까지)", "pf_expense", gray=False),
        _c("pf_c_mort", "사망보험금/위험보험료 (2022년까지)", "pf_mort", gray=False),
    ],
    "biz": [
        ("biz_mix", "수입보험료 구성 (분기)", "억원", "stack",
         [("is_pm_prot", "보장성", BLUE), ("is_pm_sav", "저축성", GOLD), ("is_pm_ret", "퇴직연금", GREEN), ("is_pm_var", "변액", RED),
          ("is_pm_other", "단체·기타", GRAY)]),
        ("biz_prem", "수입보험료 (분기)", "억원", "bar", None),
        _c("biz_growth", "수입보험료 증가율 (전년 동기)", "gr_prem", gray=False),
        _c("biz_prot", "보장성 비중", "mix_prot", gray=False), _c("biz_sav", "저축성 비중", "mix_sav", gray=False),
        _c("biz_ret", "퇴직연금 비중", "mix_ret", gray=False),
        _c("biz_protr", "보장성 보유계약 비중", "ct_protr", gray=False), _c("biz_newr", "신계약률 (누계)", "ct_newr", gray=False),
        _c("biz_lapse", "효력상실해약률 (누계)", "ct_lapse", gray=False),
        _a("biz_ms", "수입보험료 점유율 - 회사별", "ms_prem"), _a("biz_msprot", "보장성보험료 점유율 - 회사별", "ms_prot"),
        _a("biz_msmonth", "월납보험료 점유율 - 회사별", "ms_month"),
    ],
    "li": [
        ("li_stack", "보험부채 구성 (BEL·RA·CSM)", "조원", "stackj", {"bars": [
            {"k": "li_bel", "n": "최선추정", "c": "#2B2D6E"}, {"k": "li_ra", "n": "위험조정", "c": "#92C1D6"}, {"k": "li_csm", "n": "CSM", "c": "#ED7D31"}]}),
        ("li_csm_bar", "보험계약마진(CSM)", "억원", "bar", None),
        _c("li_csmr_c", "CSM/보험부채", "li_csmr", gray=False),
        _c("li_gr", "CSM증가율 (전년말 대비)", "gr_csm", gray=False), _c("li_eq", "CSM/자기자본", "li_csm_eq", "배", gray=False),
        _c("li_adj", "(자기자본+CSM)/총자산", "cp_csm_adj", gray=False),
        _a("li_csmr_all", "CSM/보험부채 - 회사별", "li_csmr"), _a("li_ms_all", "CSM 점유율 - 회사별", "ms_csm"),
        _a("li_gr_all", "CSM증가율 - 회사별", "gr_csm"),
    ],
    "aq": [
        _c("aq_c_wnpl", "가중부실자산비율", "aq_wnpl"), _c("aq_c_sub", "고정이하자산비율", "aq_subr"), _c("aq_c_del", "대출채권 연체율", "aq_delr"),
        _c("aq_c_cov", "충당금/고정이하대출", "aq_cov"), _c("aq_c_safe", "안전자산비중", "aq_safer"), _c("aq_c_risk", "위험자산비중", "aq_riskr"),
    ],
    "cp": [
        _c("cp_c_solv", "지급여력비율(규제)", "cp_solv"), _c("cp_c_pre", "지급여력비율(경과조치 전)", "cp_solv_pre"),
        _c("cp_c_lev", "레버리지배율", "cp_lev", "배"), _c("cp_c_eqr", "자기자본비율", "cp_eqr"),
    ],
    "lq": [
        _c("lq_c_ratio", "유동성비율", "lq_ratio"), _c("lq_c_cash", "현금및예치금/운용자산", "iv_cash_r"),
        ("lq_c_borrow", "차입부채 (차입금+사채)", "억원", "bar", None),
        _a("lq_c_all", "유동성비율 - 회사별", "lq_ratio"),
    ],
    "inv": [
        ("inv_stack", "운용자산 구성", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_cash", "n": "현금·예치금", "c": "#2B2D6E"}, {"k": "iv_gov", "n": "국공채·특수채", "c": "#4472C4"},
            {"k": "iv_fin", "n": "금융채", "c": "#8FAADC"}, {"k": "iv_corp", "n": "회사채", "c": "#92C1D6"},
            {"k": "iv_stock", "n": "주식·출자금", "c": "#E8312F"}, {"k": "iv_fund", "n": "수익증권", "c": "#ED7D31"},
            {"k": "iv_fx", "n": "외화증권", "c": "#F5B301"}, {"k": "iv_etc", "n": "기타증권", "c": "#BFBFBF"},
            {"k": "bs_loan", "n": "대출채권", "c": "#70AD47"}, {"k": "bs_re", "n": "부동산", "c": "#8E44AD"}]}),
        _c("inv_yield", "운용자산이익률", "pf_yield"), _c("inv_gov", "국공채·특수채 비중", "iv_gov_r"),
        _c("inv_corp", "회사채 비중", "iv_corp_r"), _c("inv_fund", "수익증권 비중", "iv_fund_r"), _c("inv_fx", "외화유가증권 비중", "iv_fx_r"),
        _c("inv_stock", "주식·출자금 비중", "iv_stock_r"), _c("inv_loan", "대출채권 비중", "iv_loan_r"), _c("inv_re", "부동산 비중", "iv_re_r"),
    ],
    "bs_top": [
        ("bt_asset", "총자산 구성 추이", "조원", "stackj", {"bars": [
            {"k": "bs_oper", "n": "운용자산", "c": "#2B2D6E"}, {"k": "bs_nonop", "n": "비운용자산", "c": "#FFE699"},
            {"k": "bs_special", "n": "특별계정자산", "c": "#92C1D6"}]}),
        ("bt_liab", "부채·자본 구성 추이", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_reserve", "n": "책임준비금", "c": "#2B2D6E"}, {"k": "bs_pha", "n": "계약자지분조정", "c": "#BFBFBF"},
            {"k": "bs_oth_l", "n": "기타부채", "c": "#FFE699"}, {"k": "bs_spec_l", "n": "특별계정부채", "c": "#92C1D6"},
            {"k": "bs_equity", "n": "자기자본", "c": "#E8312F"}]}),
        ("bt_equity", "자기자본 추이", "억원", "bar", None),
    ],
    "bs": _row_charts(BS_ROWS),
    "is": _row_charts([(n, "eok", k, "is_" + k, i, b) for n, k, i, b in IS_ROWS]),
}
SERIES_KEY = {"pr_ni": "is_ni", "pr_ins": "is_ins", "pr_inv": "is_inv", "pr_prem": "is_pm_total",
              "pf_c_ins": "is_ins", "pf_c_inv": "is_inv", "pf_c_ni": "is_ni", "pf_c_rev": "is_ins_rev", "pf_c_cost": "is_ins_cost",
              "pf_c_op": "is_op", "biz_prem": "is_pm_total", "li_csm_bar": "li_csm", "lq_c_borrow": "bs_borrow", "bt_equity": "bs_equity"}
PAIRED = {"aq", "cp"}   # 차트마다 회사별 비교 차트를 같은 순서로 아래에 붙이는 탭
# 고정이하 대출이 거의 없는 회사는 비율이 수만 %까지 튀어서, 회사별 차트는 축 상한을 둔다
ALLCO_YMAX = {"aq_cov": {"ymax": 1000}, "cp_lev": {"ymax": 60}}

CHART_NOTES = {
    "pr_dual": "막대: 당기순이익(당분기, 좌축), 선: ROA(우축, 당분기 순이익 ×4 ÷ 총자산 분기 평잔).",
    "pf_c_ins": "차트의 손익은 모두 분기 개별 금액이에요(표는 연초부터의 누계). 2022년까지와 2023년부터는 회계기준이 달라 수준이 크게 달라요.",
    "pf_c_roa": "ROA = 당분기 당기순이익 ×4 ÷ 총자산 분기 평잔. 표의 ROA(누계 연환산)와 값이 달라요.",
    "pf_c_insm": "2023년부터만 계산해요.",
    "pf_c_payout": "FISIS 경영효율지표 값이에요. 생명보험 전체는 수입보험료 가중평균이에요.",
    "biz_mix": "2023년부터 보장성·저축성이 개인 기준으로 바뀌어 '단체·기타'가 생겨요.",
    "biz_newr": "연초부터의 누계 비율이라 해마다 1분기에 낮게 시작해요.",
    "biz_ms": "회사별 차트는 신평사가 개별 자료를 내는 14개사를 그려요(위에서 다른 회사를 고르면 함께 표시). 점유율 분모는 생보사 전체예요.",
    "li_stack": "보험계약부채의 최선추정·위험조정·CSM이에요(2023년부터).",
    "aq_c_cov_all": "고정이하 대출이 아주 적은 회사는 비율이 수만 %까지 올라가서 세로축을 1,000%에서 잘랐어요(값은 위에서 회사를 고르면 볼 수 있어요).",
    "cp_c_lev_all": "자기자본이 거의 없는 시점의 회사는 배율이 급등해서 세로축을 60배에서 잘랐어요.",
    "aq_c_safe": "(현금및예치금+국공채+특수채+금융채+보험약관대출) ÷ 운용자산. 약관대출이 2023년부터 자산에서 빠져 2022년까지보다 낮아져요.",
    "aq_c_risk": "(수익증권+기타유가증권+신용대출+기타대출) ÷ 운용자산. 주식은 넣지 않아요.",
    "cp_c_solv": "2022년까지 RBC, 2023년부터 K-ICS(경과조치 적용사는 적용 후)예요.",
    "cp_c_lev": "2022년까지 (일반계정자산-미상각신계약비) ÷ 자기자본, 2023년부터 총자산 ÷ 자기자본.",
    "lq_c_ratio": "2022.Q4부터 국공채를 만기와 관계없이 유동성자산에 넣어서 비율이 크게 뛰어요.",
    "inv_stack": "선택 대상의 운용자산(일반계정) 구성이에요.",
    "bt_asset": "선택 대상의 총자산 구성이에요.",
}

# 회사별 비교 막대에서 고를 수 있는 지표
CBAR_KEY = [
    ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"), ("pf_yield", "운용자산이익률", "%"), ("cp_solv", "지급여력비율(규제)", "%"),
    ("cp_solv_pre", "지급여력비율(경과조치 전)", "%"), ("cp_lev", "레버리지배율", "배"), ("li_csmr", "CSM/보험부채", "%"),
    ("aq_wnpl", "가중부실자산비율", "%"), ("aq_delr", "대출채권 연체율", "%"), ("aq_safer", "안전자산비중", "%"), ("aq_riskr", "위험자산비중", "%"),
    ("mix_prot", "보장성 비중", "%"), ("lq_ratio", "유동성비율", "%"), ("bs_asset", "총자산", "억원"), ("bs_equity", "자기자본", "억원"),
    ("li_csm", "CSM", "억원"), ("ms_asset", "총자산 점유율", "%"), ("ms_month", "월납보험료 점유율", "%"),
]
CBAR_PERF = [
    ("is_ni", "당기순이익", "억원"), ("is_ins", "보험손익", "억원"), ("is_inv", "투자손익", "억원"), ("is_op", "영업이익", "억원"),
    ("is_pm_total", "수입보험료", "억원"), ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"),
]
CTABLE_COLS = [
    {"n": "보험손익", "k": "is_ins", "u": "eok"}, {"n": "투자손익", "k": "is_inv", "u": "eok"}, {"n": "영업이익", "k": "is_op", "u": "eok"},
    {"n": "당기순이익", "k": "is_ni", "u": "eok"}, {"n": "당기순이익 전년동기대비", "k": "is_ni", "u": "pct", "yoy": True},
    {"n": "ROA", "k": "pf_roa", "u": "pct"}, {"n": "지급여력비율", "k": "cp_solv", "u": "pct"}, {"n": "CSM", "k": "li_csm", "u": "eok"},
    {"n": "총자산", "k": "bs_asset", "u": "eok"},
]

# (한기평, 한신평, NICE) - 2026.2Q 각사 자료 표지 기준. NICE NDB에는 등급이 없어 비워둠.
RATINGS = {
    "삼성생명": ("AAA(S)", "AAA(S)", None), "한화생명": ("AAA(S)", "AAA(S)", None), "교보생명": ("AAA(S)", "AAA(S)", None),
    "신한라이프": ("AAA(S)", "AAA(S)", None), "농협생명": ("AA+(S)", "AA+(S)", None), "KB라이프": ("AA+(S)", "AA+(S)", None),
    "동양생명": (None, "AA+(S)", None), "미래에셋생명": ("AA-(S) 후순위", "AA(S)", None), "흥국생명": (None, "AA(S)", None),
    "DB생명": (None, "AA(S)", None), "ABL생명": ("A+(S) 후순위", "AA-(S)", None), "KDB생명": ("A(S) 후순위", "A+(S)", None),
    "iM라이프": ("A+(S)", None, None), "푸본현대생명": ("A-(S) 후순위", None, None),
}


# ---------------------------------------------------------------- HTML
def render_controls() -> str:
    btns = "".join(
        f'<button data-preset="{p}" onclick="{"kisCustomToggle" if p == "설정" else "kisPreset"}'
        f'({"this" if p == "설정" else f"\'{p}\',this"})">{p}</button>'
        for p in PERIOD_PRESETS
    )
    return (
        '<div class="kis-controls">'
        '<div class="control-row"><label>회사(검색 가능) '
        f'<input type="text" class="kis-company" value="{ALL_LABEL}" list="{LIST_ID}" autocomplete="off" '
        'onfocus="kisCompanyFocus(this)" onblur="kisCompanyBlur(this)" oninput="kisCompanyInput(this)"></label></div>'
        f'<div class="period-bar"><span class="period-label">기간</span>{btns}</div>'
        '<div class="custom-range kis-custom">'
        '<input type="text" class="kis-start" placeholder="2020.Q1" style="width:90px;"> ~ '
        '<input type="text" class="kis-end" placeholder="2026.Q2" style="width:90px;"> '
        '<button onclick="kisCustomApply(this)">적용</button></div>'
        '</div>'
    )


def _cell(prefix, key, name, unit, kind, extra):
    attrs = ""
    if kind in ("dual", "cmp3", "cmp3m", "stackj", "scatter", "allco"):
        attrs = f" data-{kind}='{json.dumps(extra, ensure_ascii=False)}'"
    elif kind in ("multi", "stack"):
        spec = [{"k": k, "n": n, "c": c} for k, n, c in extra]
        attrs = f" data-{kind}='{json.dumps(spec, ensure_ascii=False)}'"
    series_key = SERIES_KEY.get(key, key)
    note = CHART_NOTES.get(key) or ""
    note_html = f'<p class="caption kis-note">{note}</p>' if note else ""
    return (
        f'<div class="cell"><div class="kis-title">{name} <span>({unit})</span></div>'
        f'<div id="kis-{prefix}-{key}" class="plotly-chart kis-chart" data-key="{series_key}" data-type="{kind}" '
        f'data-name="{name}" data-unit="{unit}" data-share=""{attrs}></div>{note_html}</div>'
    )


def _grid(prefix, items, cols=COLUMNS):
    return f'<div class="grid" style="grid-template-columns:repeat({cols},1fr);">' + "".join(_cell(prefix, *it) for it in items) + "</div>"


def _cbar(prefix, key, title, metrics, quarters):
    opts_m = "".join(f'<option value="{k}">{n}</option>' for k, n, _ in metrics)
    opts_q = "".join(f'<option value="{q}"{" selected" if i == len(quarters) - 1 else ""}>{q}</option>' for i, q in enumerate(quarters))
    spec = [{"k": k, "n": n, "u": u} for k, n, u in metrics]
    return (
        f'<h4>{title}</h4><div class="kis-cbar-box">'
        '<div class="control-row"><label>지표 <select class="kis-cbar-metric" onchange="kisCbarChange(this)">' + opts_m + '</select></label>'
        '<label>기준 분기 <select class="kis-cbar-q" onchange="kisCbarChange(this)">' + opts_q + '</select></label></div>'
        '<div class="grid" style="grid-template-columns:1fr;"><div class="cell">'
        f'<div id="kis-{prefix}-{key}" class="plotly-chart kis-chart" data-key="{key}" data-type="cbar" data-name="{title}" data-unit="" '
        f"data-cbar='{json.dumps(spec, ensure_ascii=False)}'></div>"
        '<p class="caption">선택 기간과 관계없이 고른 기준 분기의 전 회사 값이에요. 빨간 막대는 위에서 고른 회사예요.</p></div></div></div>'
    )


def _ctable(title):
    cols = json.dumps(CTABLE_COLS, ensure_ascii=False)
    return (
        f'<h4>{title} <span class="caption" style="font-weight:normal;">(<span class="kis-ctable-q"></span> 기준 · 선택 기간의 마지막 분기, 열 제목 클릭 시 정렬)</span></h4>'
        f"<div style=\"overflow-x:auto;\"><div class=\"kis-ctable\" data-sort='{{\"c\":4,\"d\":-1}}' data-ctable='{cols}'>"
        '<table class="data-table"><thead></thead><tbody></tbody></table></div></div>'
        '<p class="caption">손익은 해당 분기(당분기) 금액, ROA는 누계 연환산, 지급여력비율은 규제 기준이에요.</p>'
    )


def _tables(tab):
    out = []
    if tab in TAB_TABLES:
        out.append(_table_html(TAB_TABLES[tab]))
    for et in EXTRA_TABLES.get(tab, []):
        out.append(_table_html(et))
    return "".join(out)


def render_list_tab(rows: list[dict], qlabel: str) -> str:
    """전체 리스트: FISIS 생보사별 주요 수치와 신평사 신용등급."""
    rows = sorted(rows, key=lambda r: -(r["bs_asset"] or 0))
    body = []
    cell = lambda v, d: f'<td data-v="{"" if v is None else v}">{d}</td>'
    amt = lambda v: cell(v, "" if v is None else f"{v:,.0f}")
    pct = lambda v, n=2: cell(v, "" if v is None else f"{v:,.{n}f}%")
    for i, r in enumerate(rows, 1):
        grades = RATINGS.get(r["name"], (None, None, None))
        body.append(
            "<tr>" + cell(i, i) + f'<td data-v="{r["name"]}">{r["name"]}</td>'
            + amt(r["bs_asset"]) + amt(r["bs_equity"]) + amt(r["li_csm"]) + pct(r["pf_roa"]) + pct(r["cp_solv"], 1) + pct(r["aq_subr"])
            + pct(r["ms_asset"])
            + "".join(f'<td data-v="{_grade_rank(x.split(" ")[0] if x else x)}" style="text-align:center;">{x or ""}</td>' for x in grades)
            + "</tr>"
        )
    heads = ["No", "금융회사명", "총자산(억원)", "자기자본(억원)", "CSM(억원)", "ROA", "지급여력비율", "고정이하자산비율", "총자산 점유율",
             "한기평(KR)", "한신평", "NICE"]
    th = "".join(
        f'<th class="sortable" data-text="{1 if i == 1 else 0}"{" data-dir=" + chr(34) + "-1" + chr(34) if i == 2 else ""} '
        f'onclick="tblSort(this)">{h}<span class="sort-arrow">{" ▼" if i == 2 else ""}</span></th>'
        for i, h in enumerate(heads))
    return (
        f'<h4>생명보험사 전체 리스트 <span class="caption" style="font-weight:normal;">(재무는 {qlabel} 기준, 열 제목을 누르면 정렬)</span></h4>'
        f'<div style="overflow-x:auto;"><table class="data-table kis-ltable" id="lifeListTable"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
        f'<p class="caption">FISIS 생명보험사 {len(rows)}곳이에요. 재무 수치는 FISIS 기준이고 ROA는 당기순이익(누계, 연환산) ÷ ((직전 결산말+해당 시점) 총자산 평균), 지급여력비율은 규제 기준이에요. '
        '신용등급은 한기평 Data Sheet와 한신평 Data package 2026.2Q 표지 기준(S=안정적)이에요. 한기평의 \'후순위\' 표기는 후순위사채 등급이고, NICE 자료(NDB)에는 신용등급이 없어서 비어 있어요.</p>'
    )


def render_bodies(prefix: str, quarters: list[str], list_html: str = "") -> list[str]:
    ctl = render_controls()

    def sec(name):
        if name in PAIRED:   # 3열: 위는 선택 회사 비교 차트, 아래는 같은 지표 순서의 회사별 비교 차트
            left = [(key, title, unit, kind, {**extra, "pair": 1}) for key, title, unit, kind, extra in SECTIONS[name]]
            right = [(key + "_all", title + " - 회사별", unit, "allco", {"k": extra["k"], "pair": 1, **ALLCO_YMAX.get(extra["k"], {})})
                     for key, title, unit, kind, extra in SECTIONS[name]]
            return (f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, left)
                    + '<h4>회사별 비교 (생명보험 전체 + 신평사 자료가 있는 14개사)</h4>' + _grid(prefix, right))
        return f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, SECTIONS[name])

    bodies = {
        "주요 지표": ctl + _tables("주요 지표") + _cbar(prefix, "cb_key", "회사별 지표 비교", CBAR_KEY, quarters) + sec("key"),
        "최근 실적": ctl + _cbar(prefix, "cb_perf", "회사별 실적 비교", CBAR_PERF, quarters) + sec("perf_trend") + _ctable("회사별 최신 실적"),
        "수익성": ctl + _tables("수익성") + sec("pf"),
        "보험영업": ctl + _tables("보험영업") + sec("biz"),
        "보험부채·CSM": ctl + _tables("보험부채·CSM") + sec("li"),
        "자산건전성": ctl + _tables("자산건전성") + sec("aq"),
        "자본적정성": ctl + _tables("자본적정성") + sec("cp"),
        "유동성": ctl + _tables("유동성") + sec("lq"),
        "운용자산": ctl + _tables("운용자산") + sec("inv"),
        "재무상태표": (ctl + '<h4>자산·부채 구성 추이 (막대 위 숫자는 연말·최신 분기 합계)</h4>' + _grid(prefix, SECTIONS["bs_top"])
                     + _tables("재무상태표") + sec("bs")),
        "손익계산서": ctl + _tables("손익계산서") + sec("is"),
        "전체 리스트": list_html,
    }
    return [bodies[t] for t in TAB_LABELS]


def render_data_script(payload: dict) -> str:
    return (f'<datalist class="kis-datalist" id="{LIST_ID}"></datalist>'
            f'<script type="application/json" class="kis-data" id="{DATA_ID}">'
            f'{json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}</script>')
