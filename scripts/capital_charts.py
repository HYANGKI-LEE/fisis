"""캐피탈사 페이지 HTML(탭별 표/차트 자리) 생성. 데이터는 capital_data.py, 그리는 건 kis_charts.js(저축은행·증권사·카드사·부동산신탁·생명보험과 공용).

항목은 신평사(한신평/한기평/NICE) 할부리스 자료의 합집합을 따르되 숫자는 전부 FISIS. 비교선: 캐피탈사 전체(점선, FISIS 신평사 자료 대상 34개사 합산).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from capital_data import ALL_LABEL  # noqa: E402
from kis_charts import PERIOD_PRESETS, _table_html  # noqa: E402
from sec_charts import _grade_rank  # noqa: E402

TAB_LABELS = ["주요 지표", "최근 실적", "수익성", "자산구성", "자산건전성", "자본적정성", "조달·유동성", "재무상태표", "손익계산서", "전체 리스트"]
COLUMNS = 3
DATA_ID = "kis-data-capital"
LIST_ID = "kisCompanyList-capital"

BASE_NOTE = "캐피탈사 전체는 신평사 자료가 있는 34개사 합산이에요(FISIS 캐피탈 통계에는 신기술금융사 등 다른 회사도 있지만 제외). "


def _r(name, unit, key, indent=0, bold=False, fy=None):
    return (name, unit, fy or key, key, indent, bold)


def _flow_row(name, key, indent=0, bold=False):
    return (name, "eok", f"is_{key}_ltm", f"is_{key}", indent, bold)


BS_ROWS = [
    _r("현금및예치금", "eok", "bs_cash"), _r("유가증권", "eok", "bs_sec"), _r("대출채권", "eok", "bs_loan"), _r("카드자산", "eok", "bs_card"),
    _r("할부금융자산", "eok", "bs_inst"), _r("리스자산", "eok", "bs_lease"), _r("신기술금융자산", "eok", "bs_newt"), _r("유형자산", "eok", "bs_fixed"),
    _r("기타자산", "eok", "bs_other"), _r("총자산", "eok", "bs_asset", 0, True), _r("(영업자산)", "eok", "bs_oper", 1),
    _r("차입부채", "eok", "bs_borrow"), _r("기타부채", "eok", "bs_oth_l"), _r("총부채", "eok", "bs_liab", 0, True),
    _r("자본금", "eok", "bs_capital"), _r("자본잉여금", "eok", "bs_capsur"), _r("이익잉여금", "eok", "bs_earn"), _r("자본조정", "eok", "bs_capadj"),
    _r("기타포괄손익누계액", "eok", "bs_oci"), _r("자기자본", "eok", "bs_equity", 0, True),
]

IS_ROWS = [
    ("영업수익(수익합계)", "rev", 0, True), ("이자수익", "i_rev", 1, False), ("카드수익", "c_rev", 1, False), ("할부금융수익", "h_rev", 1, False),
    ("리스수익", "l_rev", 1, False), ("신기술금융수익", "n_rev", 1, False), ("기타수익", "o_rev", 1, False),
    ("영업비용(비용합계)", "cost", 0, True), ("이자비용", "i_cost", 1, False), ("리스비용", "l_cost", 1, False), ("신기술금융비용", "n_cost", 1, False),
    ("판매비와관리비", "sga", 1, False), ("대손비용", "credit", 1, False), ("기타비용", "o_cost", 1, False),
    ("(참고) 운용수익", "opinc", 0, False), ("(참고) 이자마진", "margin", 0, False), ("충전영업이익", "preop", 0, True), ("영업이익", "op", 0, True),
    ("법인세차감전순이익", "pretax", 0, False), ("법인세비용", "tax", 0, False), ("당기순이익", "ni", 0, True), ("대손준비금 전입(환입)액", "bdres", 0, False),
]

NOTE_IS = ("운용수익 = (이자+카드+할부금융+리스+신기술금융 수익) - (카드+리스+신기술금융 비용), 이자마진 = 운용수익 - 이자비용(한신평 산식)이에요. "
           "충전영업이익 = 수익합계 - 비용합계 + 대손비용, 영업이익 = 수익합계 - 비용합계이고 대손비용 = 대손상각비 - 대손충당금환입이에요. "
           "신평사 자료는 외환·파생 손익을 분석 목적으로 재분류해서 영업이익·충전영업이익이 FISIS 기준과 다를 수 있어요.")

TAB_TABLES = {
    "주요 지표": {
        "title": "주요 지표 (단위: 억원, %, 배)",
        "note": BASE_NOTE + "연도(12월) 열은 해당 연도 값(손익은 4개 분기 합계), 4분기 전·당분기 열은 해당 분기 값이에요. 비율 정의는 각 하위탭 표 아래 설명을 참고하세요.",
        "rows": [
            _r("총자산", "eok", "bs_asset", 0, True), _r("영업자산", "eok", "bs_oper"), _r("자기자본", "eok", "bs_equity"),
            _flow_row("영업수익", "rev"), _flow_row("충전영업이익", "preop"), _flow_row("당기순이익", "ni", 0, True),
            _r("ROA", "pct", "pf_roa"), _r("ROE", "pct", "pf_roe"), _r("이자마진율", "pct", "pf_margin"), _r("대손부담률", "pct", "pf_credit"),
            _r("고정이하여신비율", "pct", "aq_subr"), _r("연체율(1개월 이상)", "pct", "aq_delr"), _r("조정자기자본비율", "pct", "cp_adjr", 0, True),
            _r("레버리지(총자산/자기자본, 배)", "x", "cp_lev"), _r("원화 유동성비율", "pct", "lq_ratio"), _r("총자산 점유율", "pct", "ms_asset"),
        ],
    },
    "수익성": {
        "title": "수익성 (단위: 억원, %)",
        "note": "금액은 연초부터 해당 분기까지의 누계예요(연도 12월 열은 연간). 비율은 누계를 연환산하고 분모(총자산·자기자본·차입부채)는 (직전 결산말+해당 시점) 평균으로 계산했어요. "
                "이자마진율 = 이자마진 ÷ 총자산, 운용수익률 = 운용수익 ÷ 총자산, 조달비용률 = 이자비용 ÷ 차입부채, 대손부담률 = 대손비용 ÷ 총자산, "
                "판관비부담률 = 판매비와관리비 ÷ 총자산, 수지비율 = 비용합계 ÷ 수익합계(누계, 연환산 없음)예요. " + BASE_NOTE + NOTE_IS,
        "rows": [
            _r("영업수익", "eok", "is_rev_ytd", 0, True), _r("운용수익", "eok", "is_opinc_ytd"), _r("이자비용", "eok", "is_i_cost_ytd"),
            _r("이자마진", "eok", "is_margin_ytd", 0, True), _r("판매비와관리비", "eok", "is_sga_ytd"), _r("대손비용", "eok", "is_credit_ytd"),
            _r("충전영업이익", "eok", "is_preop_ytd", 0, True), _r("영업이익", "eok", "is_op_ytd"), _r("법인세차감전순이익", "eok", "is_pretax_ytd"),
            _r("당기순이익", "eok", "is_ni_ytd", 0, True),
            _r("총자산순이익률(ROA)", "pct", "pf_roa", 0, True), _r("자기자본순이익률(ROE)", "pct", "pf_roe"), _r("총자산세전이익률", "pct", "pf_roa_pre"),
            _r("운용수익률", "pct", "pf_yield"), _r("조달비용률(차입부채 대비)", "pct", "pf_fund"), _r("이자마진율", "pct", "pf_margin", 0, True),
            _r("판관비부담률", "pct", "pf_sga"), _r("대손부담률", "pct", "pf_credit"), _r("충전영업이익률", "pct", "pf_preop"), _r("영업이익률", "pct", "pf_opr"),
            _r("수지비율(비용/수익)", "pct", "pf_cir"),
        ],
    },
    "자산구성": {
        "title": "자산구성·시장지위 (단위: 억원, %)",
        "note": "영업자산 = 대출채권+카드자산+할부금융자산+리스자산+신기술금융자산(각 대손충당금 차감 후)이에요. 구성비는 총자산 대비, 점유율은 신평사 자료 대상 34개사 합계 대비 비중이에요. "
                "리스자산 세부(운용리스·금융리스·렌탈자산)와 가계대출금·할부금융 중 자동차할부는 FISIS 부문별 자산현황의 대손충당금 차감 전 금액이라 합이 리스자산·대출채권과 다를 수 있어요. "
                "리스 중 운용·렌탈 비중 = (운용리스자산+렌탈자산) ÷ 리스자산 합계(차감 전)이에요. 성장률은 전년말·전년 동기 대비예요. 개인신용대출·부동산PF 대출은 FISIS에 항목이 없어 제외했어요. " + BASE_NOTE,
        "rows": [
            _r("영업자산", "eok", "bs_oper", 0, True), _r("대출채권", "eok", "bs_loan", 1), _r("가계대출금", "eok", "loan_house", 2),
            _r("할부금융자산", "eok", "bs_inst", 1), _r("자동차할부금융", "eok", "inst_auto", 2),
            _r("리스자산", "eok", "bs_lease", 1), _r("운용리스자산", "eok", "lease_op", 2), _r("금융리스자산", "eok", "lease_fin", 2), _r("렌탈자산", "eok", "lease_rent", 2),
            _r("신기술금융자산", "eok", "bs_newt", 1), _r("카드자산", "eok", "bs_card", 1),
            _r("대출채권 비중(총자산 대비)", "pct", "mix_loan"), _r("할부금융자산 비중", "pct", "mix_inst"), _r("리스자산 비중", "pct", "mix_lease"),
            _r("유가증권 비중", "pct", "mix_sec"), _r("영업자산 비중", "pct", "mix_oper"), _r("가계대출금/대출채권", "pct", "loan_houser"),
            _r("리스 중 운용·렌탈 비중", "pct", "lease_oprate"),
            _r("총자산 증가율(전년말 대비)", "pct", "gr_asset"), _r("총자산 증가율(전년 동기 대비)", "pct", "gr_asset_y"), _r("영업자산 증가율(전년말 대비)", "pct", "gr_oper"),
            _r("영업자산 증가율(전년 동기 대비)", "pct", "gry_oper"), _r("대출채권 증가율(전년 동기 대비)", "pct", "gry_loan"),
            _r("할부금융자산 증가율(전년 동기 대비)", "pct", "gry_inst"), _r("리스자산 증가율(전년 동기 대비)", "pct", "gry_lease"),
            _r("신기술금융자산 증가율(전년 동기 대비)", "pct", "gry_newt"),
            _r("총자산 점유율", "pct", "ms_asset"), _r("영업자산 점유율", "pct", "ms_oper"), _r("할부금융자산 점유율", "pct", "ms_inst"),
            _r("리스자산 점유율", "pct", "ms_lease"), _r("대출채권 점유율", "pct", "ms_loan"),
        ],
    },
    "자산건전성": {
        "title": "자산건전성 (단위: 억원, %)",
        "note": "건전성분류 총채권 대비 고정이하여신(고정+회수의문+추정손실) 비율이에요. 연체율 = 1개월 이상 연체액 ÷ 연체율 산정 총채권, 3개월 이상 연체율은 3개월 이상 연체액(3~6개월+6개월 이상) 기준이에요. "
                "충당금/고정이하여신 = 대손충당금 실적립액 ÷ 고정이하여신이고, 요적립액 대비는 FISIS 여신건전성 표 값이에요. 대손비용/채권 = 대손비용(연환산) ÷ 건전성분류 총채권이에요. "
                "FISIS에는 요주의이하여신과 대손준비금 적립액이 없어서 신평사 자료의 '요주의이하여신비율'과 '(충당금+준비금)/고정이하' 지표는 넣지 못했어요. " + BASE_NOTE,
        "rows": [
            _r("건전성분류 총채권", "eok", "aq_total"), _r("고정이하여신", "eok", "aq_sub", 0, True), _r("고정", "eok", "aq_fix", 1),
            _r("회수의문", "eok", "aq_dbt", 1), _r("추정손실", "eok", "aq_loss", 1),
            _r("대손충당금 요적립액", "eok", "aq_req"), _r("대손충당금 실적립액", "eok", "aq_allow"),
            _r("연체율 산정 총채권", "eok", "aq_del_base"), _r("1개월 이상 연체액", "eok", "aq_del", 0, True), _r("3개월 이상 연체액", "eok", "aq_del3"),
            _r("고정이하여신비율", "pct", "aq_subr", 0, True), _r("연체율(1개월 이상)", "pct", "aq_delr", 0, True), _r("연체율(3개월 이상)", "pct", "aq_del3r"),
            _r("충당금/고정이하여신", "pct", "aq_cov"), _r("충당금/요적립액", "pct", "aq_cov_req"), _r("충당금/총채권", "pct", "aq_cov_tot"),
            _r("충당금/연체액(1개월 이상)", "pct", "aq_delcov"), _r("대손비용/채권(연환산)", "pct", "aq_credit_cost"),
        ],
    },
    "자본적정성": {
        "title": "자본적정성 (단위: 억원, %, 배)",
        "note": "조정자기자본비율 = 조정자기자본 ÷ 조정총자산(여신전문금융업법 감독규정, 규제 최소 7%)이에요. 단순자기자본비율 = 자기자본 ÷ 총자산, 레버리지 = 총자산 ÷ 자기자본이에요. "
                "자기자본이 0 이하인 회사·시점의 레버리지는 비워 둬요. 신종자본증권을 자본에서 빼는 한신평 '조정레버리지'는 FISIS에 항목이 없어 넣지 못했어요. " + BASE_NOTE,
        "rows": [
            _r("조정자기자본", "eok", "cp_adjcap"), _r("조정총자산", "eok", "cp_adjasset"), _r("조정자기자본비율", "pct", "cp_adjr", 0, True),
            _r("단순자기자본비율", "pct", "cp_simple"),
            _r("자기자본", "eok", "bs_equity", 0, True), _r("자본금", "eok", "bs_capital", 1), _r("자본잉여금", "eok", "bs_capsur", 1),
            _r("이익잉여금", "eok", "bs_earn", 1), _r("기타포괄손익누계액", "eok", "bs_oci", 1),
            _r("레버리지(총자산/자기자본, 배)", "x", "cp_lev"), _r("차입부채/자기자본 (배)", "x", "cp_borrow_eq"), _r("자기자본비율(자기자본/총자산)", "pct", "cp_eqr"),
        ],
    },
    "조달·유동성": {
        "title": "자금조달·유동성 (단위: 억원, %)",
        "note": "차입부채 = 차입금(콜머니·단기·유동성장기·장기)+사채(단기·유동성·장기·전환)예요. 단기차입의존도 = (콜머니+단기차입금+단기사채) ÷ 차입부채, 단기성차입부채비율 = (단기차입부채+유동성장기차입금+유동성사채) ÷ 차입부채예요(한기평 산식). "
                "유동성장기차입금·유동성사채를 따로 보고하지 않는 회사는 단기성차입부채가 작게 나와요(예: 하나캐피탈). 원화 유동성비율 = 유동성자산 ÷ 유동성부채, 즉시가용유동성비율 = 즉시가용유동성자산 ÷ 1개월 이내 만기도래 부채(FISIS 유동성 표)예요. "
                "신평사 자료의 '1년·90일 이내 만기도래 자산/부채'는 FISIS에 없어서 값이 달라요. " + BASE_NOTE,
        "rows": [
            _r("차입부채", "eok", "bo_total", 0, True), _r("차입금", "eok", "bo_loan", 1), _r("사채", "eok", "bo_bond", 1),
            _r("단기차입부채", "eok", "bo_short"), _r("유동성 장기차입부채", "eok", "bo_cur"), _r("장기차입부채", "eok", "bo_long"), _r("단기성차입부채", "eok", "bo_shortterm"),
            _r("사채 비중(차입부채 대비)", "pct", "bo_bondr"), _r("단기차입의존도", "pct", "bo_shortr", 0, True), _r("단기성차입부채비율", "pct", "bo_shorttr"),
            _r("유동성자산", "eok", "lq_assets"), _r("유동성부채", "eok", "lq_liab"), _r("원화 유동성비율", "pct", "lq_ratio", 0, True),
            _r("즉시가용유동성자산", "eok", "lq_instant_a"), _r("즉시가용유동성비율", "pct", "lq_instant"),
            _r("단기조달잔액", "eok", "lq_short_bal"), _r("총조달잔액", "eok", "lq_fund_bal"), _r("단기조달비중", "pct", "lq_shortr"),
        ],
    },
    "재무상태표": {
        "title": "재무상태표 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. 자산 항목은 대손충당금 차감 후 순액이에요. 자료: FISIS(업무보고서). " + BASE_NOTE,
        "rows": BS_ROWS,
    },
    "손익계산서": {
        "title": "손익계산서 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 4개 분기 합계, 4분기 전·당분기 열은 해당 분기 금액(당분기)이에요. " + NOTE_IS + " " + BASE_NOTE,
        "rows": [(n, "eok", f"is_{k}_ltm", f"is_{k}", i, b) for n, k, i, b in IS_ROWS],
    },
}

SECTION_TITLES = {
    "key": "주요 지표 추이 (비교선: 캐피탈사 전체)", "perf_trend": "회사별 추이", "pf": "수익성 추이 (비교선: 캐피탈사 전체)",
    "am": "자산구성·시장지위 (회색 선: 캐피탈사 전체)", "aq": "자산건전성 (회색 선: 캐피탈사 전체)", "cp": "자본적정성 (회색 선: 캐피탈사 전체)",
    "fd": "자금조달·유동성 (회색 선: 캐피탈사 전체)", "bs": "재무상태표 (단위: 억원)", "is": "손익계산서 (단위: 억원, 당분기)",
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


def _c(key, title, metric, unit="%", gray=True, solid=False):
    extra = {"k": metric}
    if gray:
        extra["gray"] = True
    if solid:
        extra["solid"] = True      # 비교선도 색은 그대로 두고 실선
    return (key, title, unit, "cmp3", extra)


def _a(key, title, metric, unit="%"):
    return (key, title, unit, "allco", {"k": metric, "pair": 1})


SECTIONS = {
    "key": [
        _c("key_roa", "ROA", "pf_roa", gray=False), _c("key_roe", "ROE", "pf_roe", gray=False), _c("key_margin", "이자마진율", "pf_margin", gray=False),
        _c("key_credit", "대손부담률", "pf_credit", gray=False), _c("key_sub", "고정이하여신비율", "aq_subr"), _c("key_del", "연체율(1개월 이상)", "aq_delr"),
        _c("key_adj", "조정자기자본비율", "cp_adjr"), _c("key_lev", "레버리지 (총자산/자기자본)", "cp_lev", "배"), _c("key_lq", "원화 유동성비율", "lq_ratio"),
    ],
    "perf_trend": [
        ("pr_ni", "당기순이익", "억원", "bar", None), ("pr_rev", "영업수익", "억원", "bar", None), ("pr_preop", "충전영업이익", "억원", "bar", None),
        ("pr_dual", "당기순이익 / ROA", "억원 / %", "dual", {"bar": "is_ni", "line": "pf_roa_q", "bn": "당기순이익", "ln": "ROA(우, 분기 연율화)"}),
        ("pr_credit", "대손비용", "억원", "bar", None),
        _c("pr_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False),
    ],
    "pf": [
        ("pf_c_rev", "영업수익", "억원", "bar", None), ("pf_c_margin", "이자마진", "억원", "bar", None), ("pf_c_sga", "판매비와관리비", "억원", "bar", None),
        ("pf_c_credit", "대손비용", "억원", "bar", None), ("pf_c_preop", "충전영업이익", "억원", "bar", None), ("pf_c_ni", "당기순이익", "억원", "bar", None),
        _c("pf_c_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False, solid=True), _c("pf_c_roa4", "ROA (4분기 누적)", "pf_roa_4", gray=False, solid=True),
        _c("pf_c_roe", "ROE (분기 연율화)", "pf_roe_q", gray=False, solid=True), _c("pf_c_roe4", "ROE (4분기 누적)", "pf_roe_4", gray=False, solid=True),
        _c("pf_c_margin_r", "이자마진율", "pf_margin", gray=False, solid=True), _c("pf_c_yield", "운용수익률", "pf_yield", gray=False, solid=True),
        _c("pf_c_fund", "조달비용률", "pf_fund", gray=False, solid=True), _c("pf_c_credit_r", "대손부담률", "pf_credit", gray=False, solid=True),
        _c("pf_c_sga_r", "판관비부담률", "pf_sga", gray=False, solid=True), _c("pf_c_preop_r", "충전영업이익률", "pf_preop", gray=False, solid=True),
        _c("pf_c_cir", "수지비율 (비용/수익)", "pf_cir", gray=False, solid=True),
    ],
    "am": [
        ("am_stack", "영업자산 구성", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_loan", "n": "대출채권", "c": "#2B2D6E"}, {"k": "bs_inst", "n": "할부금융자산", "c": "#4472C4"},
            {"k": "bs_lease", "n": "리스자산", "c": "#ED7D31"}, {"k": "bs_newt", "n": "신기술금융자산", "c": "#70AD47"}, {"k": "bs_card", "n": "카드자산", "c": "#BFBFBF"}]}),
        ("am_grow", "영업자산별 증가율 (YoY)", "%", "multi", [
            ("gry_oper", "영업자산 합계", "#333333"), ("gry_loan", "대출채권", "#2B2D6E"), ("gry_inst", "할부금융자산", "#4472C4"),
            ("gry_lease", "리스자산", "#ED7D31"), ("gry_newt", "신기술금융자산", "#70AD47")]),
        ("am_oper", "영업자산", "억원", "bar", None),
        _c("am_gr", "총자산 증가율 (전년 동기)", "gr_asset_y", gray=False),
        _c("am_loan", "대출채권 비중 (총자산 대비)", "mix_loan"), _c("am_inst", "할부금융자산 비중", "mix_inst"), _c("am_lease", "리스자산 비중", "mix_lease"),
        _c("am_sec", "유가증권 비중", "mix_sec"), _c("am_house", "가계대출금/대출채권", "loan_houser"), _c("am_rent", "리스 중 운용·렌탈 비중", "lease_oprate"),
        _a("am_ms", "총자산 점유율 - 회사별", "ms_asset"), _a("am_msi", "할부금융자산 점유율 - 회사별", "ms_inst"), _a("am_msl", "리스자산 점유율 - 회사별", "ms_lease"),
    ],
    "aq": [
        _c("aq_c_sub", "고정이하여신비율", "aq_subr"), _c("aq_c_del", "연체율 (1개월 이상)", "aq_delr"), _c("aq_c_del3", "연체율 (3개월 이상)", "aq_del3r"),
        _c("aq_c_cov", "충당금/고정이하여신", "aq_cov"), _c("aq_c_covreq", "충당금/요적립액", "aq_cov_req"), _c("aq_c_cost", "대손비용/채권 (연환산)", "aq_credit_cost"),
    ],
    "cp": [
        _c("cp_c_adj", "조정자기자본비율", "cp_adjr"), _c("cp_c_simple", "단순자기자본비율", "cp_simple"), _c("cp_c_lev", "레버리지 (총자산/자기자본)", "cp_lev", "배"),
        _c("cp_c_bor", "차입부채/자기자본", "cp_borrow_eq", "배"),
    ],
    "fd": [
        ("fd_stack", "차입부채 구성 (단기·유동성·장기)", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bo_short", "n": "단기", "c": "#E8312F"}, {"k": "bo_cur", "n": "유동성 장기", "c": "#F5B301"}, {"k": "bo_long", "n": "장기", "c": "#2B2D6E"}]}),
        ("fd_borrow", "차입부채", "억원", "bar", None),
        _c("fd_bond", "사채 비중 (차입부채 대비)", "bo_bondr"), _c("fd_short", "단기차입의존도", "bo_shortr"), _c("fd_shortt", "단기성차입부채비율", "bo_shorttr"),
        _c("fd_lq", "원화 유동성비율", "lq_ratio"), _c("fd_inst", "즉시가용유동성비율", "lq_instant"), _c("fd_shortbal", "단기조달비중", "lq_shortr"),
        _a("fd_lq_all", "원화 유동성비율 - 회사별", "lq_ratio"),
    ],
    "bs_top": [
        ("bt_asset", "총자산 구성 추이", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_cash", "n": "현금·예치금", "c": "#2B2D6E"}, {"k": "bs_sec", "n": "유가증권", "c": "#8FAADC"},
            {"k": "bs_loan", "n": "대출채권", "c": "#4472C4"}, {"k": "bs_inst", "n": "할부금융자산", "c": "#92C1D6"},
            {"k": "bs_lease", "n": "리스자산", "c": "#ED7D31"}, {"k": "bs_newt", "n": "신기술금융자산", "c": "#70AD47"},
            {"k": "bs_fixed", "n": "유형자산", "c": "#F5B301"}, {"k": "bs_other", "n": "기타", "c": "#BFBFBF"}]}),
        ("bt_liab", "부채·자본 구성 추이", "조원", "stackj", {"bars": [
            {"k": "bs_borrow", "n": "차입부채", "c": "#2B2D6E"}, {"k": "bs_oth_l", "n": "기타부채", "c": "#FFE699"}, {"k": "bs_equity", "n": "자기자본", "c": "#E8312F"}]}),
        ("bt_equity", "자기자본 추이", "억원", "bar", None),
    ],
    "bs": _row_charts(BS_ROWS),
    "is": _row_charts([(n, "eok", k, "is_" + k, i, b) for n, k, i, b in IS_ROWS]),
}
SERIES_KEY = {"pr_ni": "is_ni", "pr_rev": "is_rev", "pr_preop": "is_preop", "pr_credit": "is_credit",
              "pf_c_rev": "is_rev", "pf_c_margin": "is_margin", "pf_c_sga": "is_sga", "pf_c_credit": "is_credit", "pf_c_preop": "is_preop",
              "pf_c_ni": "is_ni", "am_oper": "bs_oper", "fd_borrow": "bs_borrow", "bt_equity": "bs_equity"}
PAIRED = {"aq", "cp"}   # 차트마다 회사별 비교 차트를 같은 순서로 아래에 붙이는 탭
ALLCO_YMAX = {"aq_subr": {"ymax": 8}, "aq_cov": {"ymax": 300}, "aq_cov_req": {"ymax": 300}, "aq_credit_cost": {"ymax": 5}}

CHART_NOTES = {
    "pf_top_asset": "위에서 고른 회사(기본은 캐피탈사 전체)의 분기말 총자산과 전년 같은 분기 대비 증가율이에요. 합산은 1년 전에도 공시한 회사만으로 증가율을 계산해요.",
    "pf_top_spread": "운용수익률 = 운용수익 ÷ 총자산 평잔, 조달비용률 = 이자비용 ÷ 차입부채 평잔(누계 연환산)이에요. 막대는 운용수익률 - 조달비용률이라서, 표의 이자마진율(이자마진 ÷ 총자산)과는 값이 달라요.",
    "pr_dual": "막대: 당기순이익(당분기, 좌축), 선: ROA(우축, 당분기 순이익 ×4 ÷ 총자산 분기 평잔).",
    "pf_c_rev": "차트의 손익은 모두 분기 개별 금액이에요(표는 연초부터의 누계).",
    "pf_c_roa": "ROA = 당분기 당기순이익 ×4 ÷ 총자산 분기 평잔. 표의 ROA(누계 연환산)와 값이 달라요.",
    "pf_c_cir": "비용합계 ÷ 수익합계(해당 분기). 대손비용을 포함한 값이에요.",
    "am_stack": "각 자산은 대손충당금 차감 후 순액이에요.",
    "am_ms": "점유율 분모는 신평사 자료 대상 34개사 합계예요. 회사별 차트는 총자산 상위 15개사를 그려요(위에서 다른 회사를 고르면 함께 표시).",
    "am_rent": "(운용리스자산+렌탈자산) ÷ 리스자산 합계(대손충당금 차감 전). 렌탈 비중이 큰 회사일수록 높아요.",
    "aq_c_covreq": "FISIS 여신건전성 표의 대손충당금 실적립액 ÷ 요적립액.",
    "aq_c_sub_all": "초기(2011~2013년)에 일부 회사 비율이 크게 튀어서 세로축을 8%에서 잘랐어요(값은 위에서 회사를 고르면 볼 수 있어요).",
    "aq_c_cov_all": "고정이하여신이 아주 적은 회사는 비율이 수만 %까지 올라가서 세로축을 300%에서 잘랐어요.",
    "aq_c_covreq_all": "세로축을 300%에서 잘랐어요.",
    "aq_c_cost": "대손비용(대손상각비-환입) 연환산 ÷ 건전성분류 총채권.",
    "cp_c_adj": "여신전문금융업법 감독규정상 최소 7% 이상을 유지해야 해요.",
    "fd_shortt": "유동성장기차입금·유동성사채를 따로 보고하지 않는 회사는 작게 나와요.",
    "fd_lq": "FISIS 유동성 표의 원화 유동성비율(유동성자산 ÷ 유동성부채). 신평사의 1년·90일 이내 만기도래 자산/부채 비율과는 정의가 달라요.",
    "fd_shortbal": "단기조달잔액 ÷ 총조달잔액(FISIS 유동성 표).",
    "bt_asset": "선택 대상의 총자산 구성이에요.",
}

# 회사별 비교 막대에서 고를 수 있는 지표
CBAR_KEY = [
    ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"), ("pf_margin", "이자마진율", "%"), ("pf_fund", "조달비용률", "%"), ("pf_credit", "대손부담률", "%"),
    ("pf_sga", "판관비부담률", "%"), ("aq_subr", "고정이하여신비율", "%"), ("aq_delr", "연체율(1개월 이상)", "%"), ("aq_cov", "충당금/고정이하여신", "%"),
    ("cp_adjr", "조정자기자본비율", "%"), ("cp_lev", "레버리지", "배"), ("bo_shortr", "단기차입의존도", "%"), ("lq_ratio", "원화 유동성비율", "%"),
    ("mix_lease", "리스자산 비중", "%"), ("mix_inst", "할부금융자산 비중", "%"), ("mix_loan", "대출채권 비중", "%"), ("bs_asset", "총자산", "억원"),
    ("bs_equity", "자기자본", "억원"), ("bs_oper", "영업자산", "억원"), ("ms_asset", "총자산 점유율", "%"),
]
CBAR_PERF = [
    ("is_ni", "당기순이익", "억원"), ("is_rev", "영업수익", "억원"), ("is_margin", "이자마진", "억원"), ("is_preop", "충전영업이익", "억원"),
    ("is_credit", "대손비용", "억원"), ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"),
]
CTABLE_COLS = [
    {"n": "영업수익", "k": "is_rev", "u": "eok"}, {"n": "이자마진", "k": "is_margin", "u": "eok"}, {"n": "대손비용", "k": "is_credit", "u": "eok"},
    {"n": "충전영업이익", "k": "is_preop", "u": "eok"}, {"n": "당기순이익", "k": "is_ni", "u": "eok"},
    {"n": "당기순이익 전년동기대비", "k": "is_ni", "u": "pct", "yoy": True}, {"n": "ROA", "k": "pf_roa", "u": "pct"},
    {"n": "조정자기자본비율", "k": "cp_adjr", "u": "pct"}, {"n": "총자산", "k": "bs_asset", "u": "eok"},
]

# (한기평, 한신평, NICE) - 한기평 Data Sheet 2026.3Q·한신평 Data package 2026.2Q 신용등급 현황(2026.10 기준, 장기, S=안정적). NICE NDB에는 등급이 없어 비워둠.
RATINGS = {
    "현대캐피탈": ("AA+(S)", "AA+(S)", None), "KB캐피탈": ("AA-(S)", "AA-(S)", None), "하나캐피탈": ("AA-(S)", "AA-(S)", None),
    "현대커머셜": ("AA-(S)", "AA-(S)", None), "산은캐피탈": ("AA-(S)", "AA-(S)", None), "우리금융캐피탈": ("AA-(S)", "AA-(S)", None),
    "신한캐피탈": ("AA-(S)", "AA-(S)", None), "JB우리캐피탈": ("AA-(S)", "AA-(S)", None), "메리츠캐피탈": (None, "A+(S)", None),
    "NH농협캐피탈": ("AA-(S)", "AA-(S)", None), "BNK캐피탈": ("AA-(S)", "AA-(S)", None), "BMW파이낸셜": ("AA-(S)", None, None),
    "롯데캐피탈": ("A+(S)", "A+(S)", None), "한국투자캐피탈": ("A(S)", "A(S)", None), "아이엠캐피탈": ("AA-(S)", "AA-(S)", None),
    "한국캐피탈": ("A(S)", "A(S)", None), "애큐온캐피탈": ("A(상향검토)", "A(상향검토)", None), "MG캐피탈": ("A(S)", "A(S)", None),
    "벤츠파이낸셜": ("A+(S)", "A+(S)", None), "폭스바겐파이낸셜": ("A+(S)", "A+(S)", None), "RCI파이낸셜": ("A+(S)", "A+(S)", None),
    "DB캐피탈": ("BBB+(S)", None, None), "도이치파이낸셜": ("BBB(S)", None, None), "KG캐피탈": ("BBB+(S)", None, None),
    "키움캐피탈": ("A(S)", "A(S)", None), "에이캐피탈": (None, None, None), "롯데오토리스": (None, "A2", None), "케이카캐피탈": (None, "BBB+(S)", None),
    "한국자산캐피탈": (None, "BBB+(S)", None), "무림캐피탈": (None, "A3", None), "IBK캐피탈": ("AA-(S)", "AA-(S)", None), "미래에셋캐피탈": ("AA-(S)", "AA-(S)", None),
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
    if kind == "empty":
        return '<div class="cell"></div>'
    attrs = ""
    if kind in ("dual", "cmp3", "cmp3m", "stackj", "scatter", "allco", "rspread"):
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
        '<p class="caption">손익은 해당 분기(당분기) 금액, ROA는 누계 연환산이에요.</p>'
    )


def _tables(tab):
    out = []
    if tab in TAB_TABLES:
        out.append(_table_html(TAB_TABLES[tab]))
    return "".join(out)


def render_list_tab(rows: list[dict], qlabel: str) -> str:
    """전체 리스트: FISIS 캐피탈사별 주요 수치와 신평사 신용등급."""
    rows = sorted(rows, key=lambda r: -(r["bs_asset"] or 0))
    body = []
    cell = lambda v, d: f'<td data-v="{"" if v is None else v}">{d}</td>'
    amt = lambda v: cell(v, "" if v is None else f"{v:,.0f}")
    pct = lambda v, n=2: cell(v, "" if v is None else f"{v:,.{n}f}%")
    for i, r in enumerate(rows, 1):
        grades = RATINGS.get(r["name"], (None, None, None))[:2]
        body.append(
            "<tr>" + cell(i, i) + f'<td data-v="{r["name"]}" style="white-space:nowrap;">{r["name"]}</td>'
            + f'<td data-v="{r.get("type", "")}" style="text-align:center;white-space:nowrap;">{r.get("type", "")}</td>'
            + amt(r["bs_asset"]) + amt(r["bs_equity"]) + pct(r["pf_roa"]) + pct(r["cp_adjr"], 1) + pct(r["aq_subr"]) + pct(r["aq_delr"])
            + pct(r["ms_asset"])
            + "".join(f'<td data-v="{_grade_rank(x)}" style="text-align:center;">{x or ""}</td>' for x in grades)
            + "</tr>"
        )
    heads = ["No", "금융회사명", "유형", "총자산(억원)", "자기자본(억원)", "ROA", "조정자기자본비율", "고정이하여신비율", "연체율", "총자산 점유율", "한기평(KR)", "한신평"]
    th = "".join(
        f'<th class="sortable" data-text="{1 if i in (1, 2) else 0}"{" data-dir=" + chr(34) + "-1" + chr(34) if i == 3 else ""} '
        f'onclick="tblSort(this)">{h}<span class="sort-arrow">{" ▼" if i == 3 else ""}</span></th>'
        for i, h in enumerate(heads))
    return (
        f'<h4>캐피탈사 전체 리스트 <span class="caption" style="font-weight:normal;">(재무는 {qlabel} 기준, 열 제목을 누르면 정렬)</span></h4>'
        f'<div style="overflow-x:auto;"><table class="data-table kis-ltable" id="capitalListTable"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
        f'<p class="caption">신평사(한기평 Data Sheet·한신평 Data package·NICE NDB) 할부리스 자료에 개별 시트가 있는 {len(rows)}곳이에요(농심캐피탈은 FISIS 통계가 없어 제외). '
        '재무 수치는 FISIS 기준이고 ROA는 당기순이익(누계, 연환산) ÷ ((직전 결산말+해당 시점) 총자산 평균)이에요. '
        '신용등급은 한기평 Data Sheet 2026.3Q·한신평 Data package 2026.2Q의 신용등급 현황(장기, S=안정적)이고 비어 있는 칸은 해당 신평사 자료에 없는 회사예요. '
        'NICE 자료(NDB)에는 신용등급이 없어서 열을 두지 않았어요. 유형은 FISIS 금융구분(리스사·할부금융사·신기술금융사)이에요.</p>'
    )


# 수익성 추이 위의 3열 차트(셋째 칸은 비움): 총자산·증가율 / 운용수익률·조달비용률과 그 차이
PF_TOP = [
    ("pf_top_asset", "총자산과 증가율(YoY)", "억원 / %", "dual",
     {"bar": "bs_asset", "line": "gr_asset_y", "bn": "총자산", "ln": "총자산 증가율(YoY, 우)", "h": 360}),
    ("pf_top_spread", "운용수익률·조달비용률·이자마진율", "%", "rspread",
     {"a": {"k": "pf_yield", "n": "운용수익률", "c": BLUE}, "b": {"k": "pf_fund", "n": "조달비용률", "c": RED},
      "bar": {"n": "이자마진율(차이)", "c": "#BFD3E6"}, "h": 360}),
]


def render_bodies(prefix: str, quarters: list[str], list_html: str = "") -> list[str]:
    ctl = render_controls()

    def sec(name):
        if name in PAIRED:   # 3열: 위는 선택 회사 비교 차트, 아래는 같은 지표 순서의 회사별 비교 차트
            left = [(key, title, unit, kind, {**extra, "pair": 1}) for key, title, unit, kind, extra in SECTIONS[name]]
            right = [(key + "_all", title + " - 회사별", unit, "allco", {"k": extra["k"], "pair": 1, **ALLCO_YMAX.get(extra["k"], {})})
                     for key, title, unit, kind, extra in SECTIONS[name]]
            return (f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, left)
                    + '<h4>회사별 비교 (캐피탈사 전체 + 총자산 상위 15개사)</h4>' + _grid(prefix, right))
        return f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, SECTIONS[name])

    bodies = {
        "주요 지표": ctl + _tables("주요 지표") + _cbar(prefix, "cb_key", "회사별 지표 비교", CBAR_KEY, quarters) + sec("key"),
        "최근 실적": ctl + _cbar(prefix, "cb_perf", "회사별 실적 비교", CBAR_PERF, quarters) + sec("perf_trend") + _ctable("회사별 최신 실적"),
        "수익성": (ctl + _tables("수익성") + '<h4>총자산 성장과 운용·조달 금리</h4>' + _grid(prefix, PF_TOP + [("pf_top_empty", "", "", "empty", None)], cols=3) + sec("pf")),
        "자산구성": ctl + _tables("자산구성") + sec("am"),
        "자산건전성": ctl + _tables("자산건전성") + sec("aq"),
        "자본적정성": ctl + _tables("자본적정성") + sec("cp"),
        "조달·유동성": ctl + _tables("조달·유동성") + sec("fd"),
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
