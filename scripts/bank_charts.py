"""국내은행 페이지 HTML(탭별 표/차트 자리) 생성. 데이터는 bank_data.py, 그리는 건 kis_charts.js(다른 업권 전용 페이지와 공용).

항목은 신평사(한기평/한신평/NICE) 은행 자료의 합집합을 따르되 숫자는 전부 FISIS. 비교선: 국내은행 전체(점선)와 시중·지방·특수·인터넷전문은행 4개 그룹.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bank_data import ALL_LABEL, GROUPS  # noqa: E402
from kis_charts import PERIOD_PRESETS, _table_html  # noqa: E402
from sec_charts import _grade_rank  # noqa: E402

TAB_LABELS = ["주요 지표", "최근 실적", "수익성", "여신·규모", "자산건전성", "자본적정성", "조달·유동성", "재무상태표", "손익계산서", "전체 리스트"]
COLUMNS = 3
DATA_ID = "kis-data-bank"
LIST_ID = "kisCompanyList-bank"

BASE_NOTE = ("국내은행 전체는 FISIS에 보고하는 20개 은행(4대 시중 4·기타 시중 3·지방 5·특수 5·인터넷전문 3) 합산이고, 색 선은 은행 유형별(4대 시중·기타 시중·지방·특수·인터넷전문) 합산이에요. "
             "위에서 은행 대신 유형을 고르면 그 유형을 실선으로 보여줘요. ")


def _r(name, unit, key, indent=0, bold=False, fy=None):
    return (name, unit, fy or key, key, indent, bold)


def _flow_row(name, key, indent=0, bold=False):
    return (name, "eok", f"is_{key}_ltm", f"is_{key}", indent, bold)


BS_ROWS = [
    _r("현금 및 예치금", "eok", "bs_cash"), _r("유가증권", "eok", "bs_sec"), _r("대출채권", "eok", "bs_loan"), _r("고정자산", "eok", "bs_fixed"),
    _r("기타자산", "eok", "bs_other"), _r("총자산", "eok", "bs_asset", 0, True),
    _r("예수부채", "eok", "bs_dep"), _r("차입부채", "eok", "bs_borrow"), _r("차입금", "eok", "bo_loan", 1), _r("사채", "eok", "bo_bond", 1),
    _r("기타부채", "eok", "bs_oth_l"), _r("총부채", "eok", "bs_liab", 0, True),
    _r("자본금", "eok", "bs_capital"), _r("자본잉여금", "eok", "bs_capsur"), _r("이익잉여금", "eok", "bs_earn"), _r("자본조정", "eok", "bs_capadj"),
    _r("신종자본증권", "eok", "bs_hybrid"), _r("기타포괄손익누계액", "eok", "bs_oci"), _r("자기자본", "eok", "bs_equity", 0, True),
]

IS_ROWS = [
    ("영업수익", "rev", 0, True), ("이자수익", "i_rev", 1, False), ("수수료수익", "f_rev", 1, False), ("기타영업수익", "o_rev", 1, False),
    ("영업비용", "cost", 0, True), ("이자비용", "i_cost", 1, False), ("수수료비용", "f_cost", 1, False), ("기타영업비용", "o_cost", 1, False),
    ("판매비와 관리비", "sga", 1, False),
    ("(참고) 이자이익", "nii", 0, False), ("(참고) 수수료이익", "fee", 0, False), ("(참고) 기타 비이자이익(대손비용 제외)", "oth", 0, False),
    ("(참고) 영업순수익", "core", 0, True), ("(참고) 대손비용", "credit", 0, False), ("충당금적립전영업이익", "ppop", 0, True),
    ("영업이익", "opinc", 0, True), ("영업외손익", "nonop", 0, False), ("법인세차감전순이익", "pretax", 0, False), ("법인세비용", "tax", 0, False),
    ("당기순이익", "ni", 0, True), ("대손준비금 전입(환입)액", "bdres", 0, False),
]

NOTE_IS = ("이자이익 = 이자수익-이자비용, 수수료이익 = 수수료수익-수수료비용, 기타 비이자이익 = (기타영업수익-충당금환입)-(기타영업비용-대손비용 요소)로 유가증권·외환·파생 손익 등이 들어가요. "
           "대손비용 = 대손상각비+미사용약정충당금전입액+지급보증충당금전입액-충당금환입액, 영업순수익 = 이자이익+수수료이익+기타 비이자이익, 충당금적립전영업이익 = 영업이익+대손비용이에요. "
           "신평사 자료는 은행별로 항목을 재분류해서(퇴직급여 제외 등) 같은 이름이라도 FISIS 기준과 조금 다를 수 있어요.")

TAB_TABLES = {
    "주요 지표": {
        "title": "주요 지표 (단위: 억원, %, 배)",
        "note": BASE_NOTE + "연도(12월) 열은 해당 연도 값(손익은 4개 분기 합계), 4분기 전·당분기 열은 해당 분기 값이에요. 비율 정의는 각 하위탭 표 아래 설명을 참고하세요. "
                "한기평 일반은행 자료(2026.06)와 대조하면 대부분 일치하지만, 신평사는 재무제표 기준이라 신한은행·하나은행의 총자산·예수부채·예대율은 FISIS 은행계정 값과 달라요(총자산 각 약 2.5%·0.7% 차이). "
                "ROE는 신평사와 평균 자본 산식이 달라 0.1~0.3%p 차이가 날 수 있어요.",
        "rows": [
            _r("총자산", "eok", "bs_asset", 0, True), _r("원화대출금", "eok", "ln_total"), _r("원화예수금", "eok", "dp_won"), _r("자기자본", "eok", "bs_equity"),
            _flow_row("영업순수익", "core"), _flow_row("충당금적립전영업이익", "ppop"), _flow_row("당기순이익", "ni", 0, True),
            _r("ROA", "pct", "pf_roa"), _r("ROE", "pct", "pf_roe"), _r("순이자마진(NIM)", "pct", "pf_nim"), _r("판관비/영업순수익", "pct", "pf_cir"),
            _r("대손비용률", "pct", "pf_credit"), _r("고정이하여신비율", "pct", "aq_subr"), _r("연체율", "pct", "del_total"),
            _r("BIS 총자본비율", "pct", "cp_bis", 0, True), _r("보통주자본비율", "pct", "cp_cet1"), _r("예대율", "pct", "ldr"), _r("LCR", "pct", "lq_lcr"),
            _r("총자산 점유율", "pct", "ms_asset"),
        ],
    },
    "수익성": {
        "title": "수익성 (단위: 억원, %)",
        "note": "금액은 연초부터 해당 분기까지의 누계예요(연도 12월 열은 연간). ROA·ROE는 누계 순이익을 연환산하고 분모는 (직전 결산말+해당 시점) 평균 자산·자기자본이에요. "
                "이자이익률 = 이자이익 ÷ 총자산, 충당금적립전영업이익률 = 충전영업이익 ÷ 총자산, 대손비용률 = 대손비용 ÷ 원화대출금 평균, 판관비/영업순수익은 누계 기준이에요. "
                "NIM·예대금리차·대출/예수금 평균이자율은 FISIS 수익성 표 값(평잔 가중평균 합산)이고 연도 열은 해당 연도 12월 값이에요. " + BASE_NOTE + NOTE_IS,
        "rows": [
            _r("영업순수익", "eok", "is_core_ytd", 0, True), _r("이자이익", "eok", "is_nii_ytd", 1), _r("수수료이익", "eok", "is_fee_ytd", 1),
            _r("기타 비이자이익", "eok", "is_oth_ytd", 1), _r("판매비와 관리비", "eok", "is_sga_ytd"), _r("대손비용", "eok", "is_credit_ytd"),
            _r("충당금적립전영업이익", "eok", "is_ppop_ytd", 0, True), _r("영업이익", "eok", "is_opinc_ytd"), _r("법인세차감전순이익", "eok", "is_pretax_ytd"),
            _r("당기순이익", "eok", "is_ni_ytd", 0, True),
            _r("총자산순이익률(ROA)", "pct", "pf_roa", 0, True), _r("자기자본순이익률(ROE)", "pct", "pf_roe", 0, True), _r("총자산세전이익률", "pct", "pf_roa_pre"),
            _r("이자이익률(총자산 대비)", "pct", "pf_nii_r"), _r("충당금적립전영업이익률", "pct", "pf_ppop"),
            _r("명목순이자마진(NIM)", "pct", "pf_nim", 0, True), _r("원화순이자마진", "pct", "pf_nim_w"), _r("원화예대금리차", "pct", "pf_spread"),
            _r("원화대출채권 평균이자율", "pct", "pf_lend"), _r("원화예수금 평균이자율", "pct", "pf_depr"),
            _r("이자이익 비중(영업순수익 대비)", "pct", "pf_niishare"), _r("비이자이익 비중", "pct", "pf_nonint"),
            _r("판관비/영업순수익", "pct", "pf_cir", 0, True), _r("판관비/총자산", "pct", "pf_sga_a"), _r("대손비용률", "pct", "pf_credit"),
            _r("영업비용/영업수익", "pct", "pf_cost_rev"),
        ],
    },
    "여신·규모": {
        "title": "여신·예수금·규모 (단위: 억원, %)",
        "note": "원화대출금은 FISIS '여신종별 원화대출금'(은행간 대여금 제외) 기준이고 기업자금(대기업+중소기업)+가계자금(주택담보+신용대출 등)+공공 및 기타자금 대출의 합이에요. 개인사업자 대출은 중소기업 대출에 포함돼 있어요. "
                "구성비는 원화대출금 대비, 성장률은 전년말·전년 동기 대비예요. 예대율 = 원화대출금(은행계정) ÷ 원화예수금(FISIS 형태별 예수금, 2011.Q1부터)이고 규제비율(예대율 100%)과는 산정 방식이 달라요. "
                "점유율은 20개 은행 합계 대비 비중이에요. 핵심예금비율은 FISIS에 항목이 없어 요구불예금·저축성예금 비중으로 대신했어요. " + BASE_NOTE,
        "rows": [
            _r("원화대출금", "eok", "ln_total", 0, True), _r("기업자금", "eok", "ln_corp", 1), _r("대기업", "eok", "ln_large", 2), _r("중소기업", "eok", "ln_sme", 2),
            _r("(개인사업자, 중소기업에 포함)", "eok", "ln_sole", 3), _r("가계자금", "eok", "ln_hh", 1), _r("주택담보대출", "eok", "ln_mort", 2),
            _r("신용대출 등", "eok", "ln_cred", 2), _r("공공 및 기타자금", "eok", "ln_pub", 1), _r("외화대출금(은행계정)", "eok", "ln_fx"),
            _r("원화예수금", "eok", "dp_won", 0, True), _r("요구불예금", "eok", "dp_dem", 1), _r("저축성예금", "eok", "dp_sav", 1),
            _r("양도성예금증서(CD)", "eok", "dp_cd"), _r("외화예수금", "eok", "dp_fx"),
            _r("기업자금 비중", "pct", "lm_corp"), _r("가계자금 비중", "pct", "lm_hh"), _r("주택담보 비중", "pct", "lm_mort"), _r("중소기업 비중", "pct", "lm_sme"),
            _r("대기업 비중", "pct", "lm_large"), _r("개인사업자 비중", "pct", "lm_sole"),
            _r("예대율", "pct", "ldr", 0, True), _r("요구불예금 비중(원화예수금)", "pct", "dp_demr"), _r("저축성예금 비중", "pct", "dp_savr"),
            _r("CD 비중(예수금+CD+외화)", "pct", "dp_cdr"),
            _r("총자산 증가율(전년말 대비)", "pct", "gr_asset"), _r("원화대출금 증가율(전년말 대비)", "pct", "gr_loan"),
            _r("총자산 증가율(전년 동기 대비)", "pct", "gry_asset"), _r("원화대출금 증가율(전년 동기)", "pct", "gry_loan"),
            _r("가계대출 증가율(전년 동기)", "pct", "gry_hh"), _r("기업대출 증가율(전년 동기)", "pct", "gry_corp"), _r("원화예수금 증가율(전년 동기)", "pct", "gry_dep"),
            _r("총자산 점유율", "pct", "ms_asset"), _r("원화대출금 점유율", "pct", "ms_loan"), _r("원화예수금 점유율", "pct", "ms_dep"),
            _r("가계대출 점유율", "pct", "ms_hh"), _r("기업대출 점유율", "pct", "ms_corp"),
        ],
    },
    "자산건전성": {
        "title": "자산건전성 (단위: 억원, %)",
        "note": "여신 = FISIS 여신건전성 표의 총여신(은행계정+신탁계정+종금계정)이고 고정이하여신 = 고정+회수의문+추정손실이에요. 요주의이하 = 고정이하+요주의예요. "
                "연체율은 FISIS 연체율 표의 연체대출잔액 ÷ 대출잔액(원화대출금 및 신탁대출금 합계 기준)이고 대기업·중소기업·개인사업자·가계 구분이에요. "
                "충당금 = FISIS 대손충당금 적립잔액, 순고정이하여신/자기자본 = (고정이하여신-충당금) ÷ 자기자본(음수는 충당금이 더 큰 상태)이에요. "
                "대손비용률 = 대손비용(연환산) ÷ 원화대출금 평균이에요. 신평사 자료의 '핵심예금비율'·'대손준비금 가산 커버리지'는 FISIS에 항목이 없어 넣지 못했어요. " + BASE_NOTE,
        "rows": [
            _r("총여신", "eok", "aq_total"), _r("정상", "eok", "aq_normal", 1), _r("요주의", "eok", "aq_watch", 1),
            _r("고정이하여신", "eok", "aq_sub", 0, True), _r("고정", "eok", "aq_fix", 1), _r("회수의문", "eok", "aq_dbt", 1), _r("추정손실", "eok", "aq_loss", 1),
            _r("요주의이하여신", "eok", "aq_subwatch"), _r("대손충당금 적립잔액", "eok", "aq_allow"),
            _r("고정이하여신비율", "pct", "aq_subr", 0, True), _r("요주의이하여신비율", "pct", "aq_subwatchr"), _r("요주의여신비율", "pct", "aq_watchr"),
            _r("충당금/고정이하여신", "pct", "aq_cov", 0, True), _r("충당금/총여신", "pct", "aq_cov_tot"),
            _r("순고정이하여신비율", "pct", "aq_netsubr"), _r("순고정이하여신/자기자본", "pct", "aq_netsub_eq"),
            _r("연체율(전체)", "pct", "del_total", 0, True), _r("기업", "pct", "del_corp", 1), _r("대기업", "pct", "del_large", 2), _r("중소기업", "pct", "del_sme", 2),
            _r("개인사업자", "pct", "del_sole", 3), _r("가계", "pct", "del_hh", 1),
            _r("고정이하비율 - 기업여신", "pct", "sb_corp"), _r("대기업", "pct", "sb_large", 1), _r("중소기업", "pct", "sb_sme", 1), _r("개인사업자", "pct", "sb_sole", 2),
            _r("고정이하비율 - 가계여신", "pct", "sb_hh"), _r("대손비용률", "pct", "pf_credit"),
        ],
    },
    "자본적정성": {
        "title": "자본적정성 (단위: 억원, %, 배)",
        "note": "BIS 총자본비율 = 자기자본합계 ÷ 위험가중자산(FISIS 값과 같고 합산은 자본합 ÷ 위험가중자산합)이에요. 기본자본·보통주자본 금액은 FISIS 비율 × 위험가중자산으로 환산했어요. "
                "레버리지 = 총자산 ÷ 자기자본, 위험가중자산/총자산은 자산의 위험 정도를 보는 지표예요. 신종자본증권을 자본에서 빼는 신평사 '조정 레버리지'와 바젤III 레버리지비율은 FISIS에 항목이 없어 넣지 못했어요. " + BASE_NOTE,
        "rows": [
            _r("자기자본합계(BIS)", "eok", "cp_cap"), _r("위험가중자산", "eok", "cp_rwa"),
            _r("BIS 총자본비율", "pct", "cp_bis", 0, True), _r("기본자본비율", "pct", "cp_t1"), _r("보통주자본비율", "pct", "cp_cet1", 0, True),
            _r("자기자본(재무상태표)", "eok", "bs_equity", 0, True), _r("자본금", "eok", "bs_capital", 1), _r("자본잉여금", "eok", "bs_capsur", 1),
            _r("이익잉여금", "eok", "bs_earn", 1), _r("신종자본증권", "eok", "bs_hybrid", 1), _r("기타포괄손익누계액", "eok", "bs_oci", 1),
            _r("레버리지(총자산/자기자본, 배)", "x", "cp_lev"), _r("자기자본비율(자기자본/총자산)", "pct", "cp_eqr"), _r("위험가중자산/총자산", "pct", "cp_rwad"),
        ],
    },
    "조달·유동성": {
        "title": "조달·유동성 (단위: 억원, %)",
        "note": "예수부채 = 부채총계-차입부채-기타부채, 차입부채는 차입금+사채예요. LCR = 고유동성자산 ÷ 순현금유출액(2015.Q1부터), NSFR = 안정자금가용금액 ÷ 안정자금필요금액(2018.Q1부터, 은행 합산은 분자·분모 합), "
                "외화 LCR은 외화 기준, 업무용고정자산비율 = 업무용고정자산 ÷ 자기자본이에요. 예금 구성은 FISIS 형태별 예수금(2011.Q1부터)이고 CD는 양도성예금증서예요. " + BASE_NOTE,
        "rows": [
            _r("예수부채", "eok", "bs_dep", 0, True), _r("차입부채", "eok", "bs_borrow", 0, True), _r("차입금", "eok", "bo_loan", 1), _r("사채", "eok", "bo_bond", 1),
            _r("예수부채/총자산", "pct", "mix_dep"), _r("차입부채/총자산", "pct", "mix_borrow"), _r("차입부채/예수부채", "pct", "lq_borrow_dep"),
            _r("원화예수금", "eok", "dp_won"), _r("요구불예금 비중", "pct", "dp_demr"), _r("저축성예금 비중", "pct", "dp_savr"), _r("예대율", "pct", "ldr", 0, True),
            _r("고유동성자산(LCR)", "eok", "lq_lcr_a"), _r("순현금유출액(LCR)", "eok", "lq_lcr_l"), _r("유동성커버리지비율(LCR)", "pct", "lq_lcr", 0, True),
            _r("외화 LCR", "pct", "lq_fxlcr"), _r("순안정자금조달비율(NSFR)", "pct", "lq_nsfr", 0, True), _r("업무용고정자산비율", "pct", "lq_fixed"),
        ],
    },
    "재무상태표": {
        "title": "재무상태표 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. FISIS 요약재무상태표(은행계정) 기준이에요. 예수부채는 부채총계에서 차입부채·기타부채를 뺀 값이에요. 자료: FISIS(업무보고서). " + BASE_NOTE,
        "rows": BS_ROWS,
    },
    "손익계산서": {
        "title": "손익계산서 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 4개 분기 합계, 4분기 전·당분기 열은 해당 분기 금액(당분기)이에요. " + NOTE_IS + " " + BASE_NOTE,
        "rows": [(n, "eok", f"is_{k}_ltm", f"is_{k}", i, b) for n, k, i, b in IS_ROWS],
    },
}

SECTION_TITLES = {
    "key": "주요 지표 추이 (비교선: 국내은행 전체·은행 유형별)",
    "rates": "시장금리와 은행 NIM",
    "spread": "대출·예수금 이자율과 예대금리차",
    "pf3": "수익성 지표 추이 (비교선: 국내은행 전체·은행 유형별)",
    "sa047_share": "여신종별 원화대출금 - 비중 추이 (원화대출금 대비, 비교선: 국내은행 전체·은행 유형별)",
    "sa047_growth": "여신종별 원화대출금 - 증가율(YoY) 추이 (전년 동기 대비, 비교선: 국내은행 전체·은행 유형별)", "perf_trend": "은행별 추이", "pf": "당기순이익 분해", "pf_trend": "수익성 추이 (비교선: 국내은행 전체·은행 유형별)",
    "ln": "여신·예수금·규모 (비교선: 국내은행 전체·은행 유형별)", "aq": "자산건전성 (회색 선: 국내은행 전체·은행 유형별)", "cp": "자본적정성 (회색 선: 국내은행 전체·은행 유형별)",
    "fd": "조달·유동성 (회색 선: 국내은행 전체·은행 유형별)", "bs": "재무상태표 (단위: 억원)", "is": "손익계산서 (단위: 억원, 당분기)",
}


def _row_charts(rows):
    out, parent = [], ""
    for name, unit, fy, key, indent, bold in rows:
        if indent == 0:
            parent = name
        title = name if indent == 0 else f"{parent} - {name}"
        out.append((key, title, "억원", "bar", None))
    return out


def _c(key, title, metric, unit="%", gray=True, skip=None):
    extra = {"k": metric}
    if skip:
        extra["skip"] = skip
    if gray:
        extra["gray"] = True
    return (key, title, unit, "cmp3", extra)


def _a(key, title, metric, unit="%"):
    return (key, title, unit, "allco", {"k": metric, "pair": 1})


SA047_ITEMS = [   # (이름, 비중 지표, 증가율 지표)
    ("기업자금", "lm_corp", "gry_corp"), ("대기업", "lm_large", "gry_large"), ("중소기업", "lm_sme", "gry_sme"),
    ("개인사업자(중소기업에 포함)", "lm_sole", "gry_sole"), ("가계자금", "lm_hh", "gry_hh"), ("주택담보대출", "lm_mort", "gry_mort"),
    ("신용대출 등", "lm_cred", "gry_cred"), ("공공 및 기타자금", "lm_pub", "gry_pub"),
]

RATES_NOTE = ("금리는 한국은행 ECOS의 일별 자료(기준금리, 시장금리 국고채 3년)이고, NIM은 FISIS 분기 값(평잔 가중평균 합산)이라 분기말 날짜에 점으로 찍었어요. "
              "FISIS의 NIM은 2019년까지는 연 1회(12월 결산)만 있고 2020년부터 분기별로 나오며, 2024년 1~3분기와 2025년 1분기는 비어 있어서 그 구간은 점 사이를 이어 그렸어요. 기간 버튼을 바꾸면 금리도 같은 기간으로 잘려요. NIM은 변동이 작아서 오른쪽 축(파란 눈금)으로 그렸어요. 위에서 은행을 고르면 그 은행 NIM이 파란 선, 국내은행 전체가 회색 선이에요.")

SECTIONS = {
    "pf_trend": [
        ("pf_c_core", "영업순수익", "억원", "bar", None), ("pf_c_nii", "이자이익", "억원", "bar", None), ("pf_c_fee", "수수료이익", "억원", "bar", None),
        ("pf_c_oth", "기타 비이자이익", "억원", "bar", None), ("pf_c_sga", "판매비와 관리비", "억원", "bar", None), ("pf_c_credit", "대손비용", "억원", "bar", None),
        ("pf_c_ppop", "충당금적립전영업이익", "억원", "bar", None), ("pf_c_ni", "당기순이익", "억원", "bar", None),
        _c("pf_c_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False), _c("pf_c_roa4", "ROA (4분기 누적)", "pf_roa_4", gray=False),
        _c("pf_c_roe", "ROE (분기 연율화)", "pf_roe_q", gray=False), _c("pf_c_roe4", "ROE (4분기 누적)", "pf_roe_4", gray=False),
        _c("pf_c_nim", "순이자마진(NIM)", "pf_nim", gray=False), _c("pf_c_nimw", "원화순이자마진", "pf_nim_w", gray=False),
        _c("pf_c_spread", "원화예대금리차", "pf_spread", gray=False), _c("pf_c_lend", "원화대출채권 평균이자율", "pf_lend", gray=False),
        _c("pf_c_depr", "원화예수금 평균이자율", "pf_depr", gray=False), _c("pf_c_niir", "이자이익률 (총자산 대비)", "pf_nii_r", gray=False),
        _c("pf_c_nii_s", "이자이익 비중", "pf_niishare", gray=False), _c("pf_c_nonint", "비이자이익 비중", "pf_nonint", gray=False),
        _c("pf_c_cir", "판관비/영업순수익", "pf_cir", gray=False), _c("pf_c_sgaa", "판관비/총자산", "pf_sga_a", gray=False),
        _c("pf_c_credit_r", "대손비용률", "pf_credit", gray=False), _c("pf_c_ppopr", "충당금적립전영업이익률", "pf_ppop", gray=False),
        _c("pf_c_costrev", "영업비용/영업수익", "pf_cost_rev", gray=False),
    ],
    "pf3": [_c("pf3_nim", "순이자마진(NIM)", "pf_nim", gray=False),
            _c("pf3_cir", "영업경비/영업순수익", "pf_cir", gray=False, skip=["인터넷전문은행"]),
            _c("pf3_roa", "ROA (최근 4분기 누적)", "pf_roa_4", gray=False, skip=["인터넷전문은행"]),
            _c("pf3_ldiff", "예대금리차 (대출이자율-예수금이자율)", "pf_ldiff", gray=False, skip=["인터넷전문은행"])],
    "spread": [("rt_spread", "원화대출·예수금 평균이자율과 예대금리차(분기)", "%", "rspread", {
        "a": {"k": "pf_lend", "n": "원화대출채권 평균이자율", "c": "#E8312F"}, "b": {"k": "pf_depr", "n": "원화예수금 평균이자율", "c": "#2B2D6E"},
        "bar": {"n": "예대금리차(대출-예수금)", "c": "#BFD7EA"}})],
    "rates": [("rt_nim", "기준금리·국고채 3년(일별)과 은행 NIM(분기)", "%", "rates", {"k": "pf_nim", "n": "NIM"})],
    "sa047_share": [_c(f"s47s_{i}", f"{n} 비중", ks, gray=False) for i, (n, ks, kg) in enumerate(SA047_ITEMS)],
    "sa047_growth": [_c("s47g_tot", "원화대출금 전체 증가율", "gry_loan", gray=False, skip=["인터넷전문은행"])]
                    + [_c(f"s47g_{i}", f"{n} 증가율", kg, gray=False, skip=["인터넷전문은행"]) for i, (n, ks, kg) in enumerate(SA047_ITEMS)],
    "key": [
        _c("key_roa", "ROA", "pf_roa", gray=False), _c("key_roe", "ROE", "pf_roe", gray=False), _c("key_nim", "순이자마진(NIM)", "pf_nim", gray=False),
        _c("key_cir", "판관비/영업순수익", "pf_cir", gray=False), _c("key_credit", "대손비용률", "pf_credit", gray=False), _c("key_sub", "고정이하여신비율", "aq_subr", gray=False),
        _c("key_del", "연체율", "del_total", gray=False), _c("key_bis", "BIS 총자본비율", "cp_bis", gray=False), _c("key_cet1", "보통주자본비율", "cp_cet1", gray=False),
        _c("key_ldr", "예대율", "ldr", gray=False), _c("key_lcr", "유동성커버리지비율(LCR)", "lq_lcr", gray=False), _c("key_nonint", "비이자이익 비중", "pf_nonint", gray=False),
    ],
    "perf_trend": [
        ("pr_ni", "당기순이익", "억원", "bar", None), ("pr_core", "영업순수익", "억원", "bar", None), ("pr_nii", "이자이익", "억원", "bar", None),
        ("pr_fee", "수수료이익", "억원", "bar", None), ("pr_ppop", "충당금적립전영업이익", "억원", "bar", None), ("pr_credit", "대손비용", "억원", "bar", None),
        ("pr_dual", "당기순이익 / ROA", "억원 / %", "dual", {"bar": "is_ni", "line": "pf_roa_q", "bn": "당기순이익", "ln": "ROA(우, 분기 연율화)"}),
        _c("pr_roa", "ROA (분기 연율화)", "pf_roa_q", gray=False), _c("pr_roe", "ROE (분기 연율화)", "pf_roe_q", gray=False),
    ],
    "pf": [("pf_decomp", "당기순이익 분해 (분기)", "조원", "stackj", {"top": 1, "net": {"k": "is_ni", "n": "당기순이익", "c": "#111111"}, "bars": [
        {"k": "is_nii", "n": "이자이익", "c": "#2B2D6E"}, {"k": "is_fee", "n": "수수료이익", "c": "#4472C4"},
        {"k": "is_oth", "n": "기타 영업이익(비이자)", "c": "#F5B301"}, {"k": "is_nonop", "n": "영업외손익", "c": "#70AD47"},
        {"k": "is_sga", "n": "판관비(-)", "c": "#A5A5A5", "neg": 1}, {"k": "is_credit", "n": "대손비용(-)", "c": "#E8312F", "neg": 1},
        {"k": "is_tax", "n": "법인세(-)", "c": "#8C6D1F", "neg": 1}]})],
    "ln": [
        ("ln_stack", "원화대출금 구성", "조원", "stackj", {"top": 1, "bars": [
            {"k": "ln_large", "n": "대기업", "c": "#2B2D6E"}, {"k": "ln_smecorp", "n": "중소기업(개인사업자 제외)", "c": "#4472C4"},
            {"k": "ln_sole", "n": "개인사업자", "c": "#92C1D6"}, {"k": "ln_mort", "n": "주택담보", "c": "#ED7D31"},
            {"k": "ln_cred", "n": "신용대출 등", "c": "#F5B301"}, {"k": "ln_pub", "n": "공공·기타", "c": "#BFBFBF"}]}),
        ("ln_total", "원화대출금", "억원", "bar", None),
        ("ln_dep_stack", "원화예수금 구성", "조원", "stackj", {"top": 1, "bars": [
            {"k": "dp_dem", "n": "요구불예금", "c": "#2B2D6E"}, {"k": "dp_sav", "n": "저축성예금", "c": "#4472C4"}]}),
        _c("ln_hh", "가계자금 비중", "lm_hh"), _c("ln_corp", "기업자금 비중", "lm_corp"), _c("ln_mort", "주택담보 비중", "lm_mort"),
        _c("ln_sme", "중소기업 비중", "lm_sme"), _c("ln_large", "대기업 비중", "lm_large"), _c("ln_sole", "개인사업자 비중", "lm_sole"),
        _c("ln_ldr", "예대율", "ldr"), _c("ln_dem", "요구불예금 비중 (원화예수금)", "dp_demr"), _c("ln_cd", "CD 비중", "dp_cdr"),
        _c("ln_gr", "원화대출금 증가율 (전년 동기)", "gry_loan", gray=False), _c("ln_grhh", "가계대출 증가율 (전년 동기)", "gry_hh", gray=False),
        _c("ln_grco", "기업대출 증가율 (전년 동기)", "gry_corp", gray=False), _c("ln_grd", "원화예수금 증가율 (전년 동기)", "gry_dep", gray=False),
        _c("ln_gra", "총자산 증가율 (전년 동기)", "gry_asset", gray=False),
        _a("ln_ms", "총자산 점유율 - 은행별", "ms_asset"), _a("ln_msl", "원화대출금 점유율 - 은행별", "ms_loan"), _a("ln_msd", "원화예수금 점유율 - 은행별", "ms_dep"),
        ("ln_sc", "유가증권 구성 (은행계정)", "조원", "stackj", {"top": 1, "bars": [
            {"k": "sc_mbond", "n": "통안증권", "c": "#2B2D6E"}, {"k": "sc_gov", "n": "국채", "c": "#4472C4"}, {"k": "sc_local", "n": "지방채", "c": "#8FAADC"},
            {"k": "sc_corp", "n": "사채", "c": "#ED7D31"}, {"k": "sc_stock", "n": "주식", "c": "#F5B301"}, {"k": "sc_fx", "n": "외화증권", "c": "#70AD47"},
            {"k": "sc_fund", "n": "수익증권", "c": "#92C1D6"}, {"k": "sc_etc", "n": "기타", "c": "#BFBFBF"}]}),
        _c("ln_scgov", "국채 비중 (유가증권)", "scr_gov"), _c("ln_scsec", "유가증권/총자산", "mix_sec"),
    ],
    "aq": [
        _c("aq_c_sub", "고정이하여신비율", "aq_subr"), _c("aq_c_sw", "요주의이하여신비율", "aq_subwatchr"), _c("aq_c_cov", "충당금/고정이하여신", "aq_cov"),
        _c("aq_c_del", "연체율 (전체)", "del_total"), _c("aq_c_delc", "연체율 - 기업", "del_corp"), _c("aq_c_delh", "연체율 - 가계", "del_hh"),
        _c("aq_c_dells", "연체율 - 대기업", "del_large"), _c("aq_c_delsme", "연체율 - 중소기업", "del_sme"), _c("aq_c_delsole", "연체율 - 개인사업자", "del_sole"),
        _c("aq_c_sbc", "고정이하비율 - 기업여신", "sb_corp"), _c("aq_c_sbh", "고정이하비율 - 가계여신", "sb_hh"), _c("aq_c_net", "순고정이하여신/자기자본", "aq_netsub_eq"),
        _c("aq_c_cost", "대손비용률", "pf_credit"),
    ],
    "cp": [
        _c("cp_c_bis", "BIS 총자본비율", "cp_bis"), _c("cp_c_t1", "기본자본비율", "cp_t1"), _c("cp_c_cet1", "보통주자본비율", "cp_cet1"),
        _c("cp_c_rwad", "위험가중자산/총자산", "cp_rwad"), _c("cp_c_lev", "레버리지 (총자산/자기자본)", "cp_lev", "배"), _c("cp_c_eqr", "자기자본비율", "cp_eqr"),
    ],
    "fd": [
        ("fd_stack", "부채·자본 구성", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_dep", "n": "예수부채", "c": "#2B2D6E"}, {"k": "bs_borrow", "n": "차입부채", "c": "#E8312F"},
            {"k": "bs_oth_l", "n": "기타부채", "c": "#FFE699"}, {"k": "bs_equity", "n": "자기자본", "c": "#70AD47"}]}),
        ("fd_borrow", "차입부채", "억원", "bar", None),
        _c("fd_bor", "차입부채/총자산", "mix_borrow"), _c("fd_bordep", "차입부채/예수부채", "lq_borrow_dep"), _c("fd_ldr", "예대율", "ldr"),
        _c("fd_lcr", "유동성커버리지비율(LCR)", "lq_lcr"), _c("fd_nsfr", "순안정자금조달비율(NSFR)", "lq_nsfr"), _c("fd_fxlcr", "외화 LCR", "lq_fxlcr"),
        _c("fd_fixed", "업무용고정자산비율", "lq_fixed"), _c("fd_dem", "요구불예금 비중", "dp_demr"),
        _a("fd_lcr_all", "LCR - 은행별", "lq_lcr"), _a("fd_nsfr_all", "NSFR - 은행별", "lq_nsfr"), _a("fd_ldr_all", "예대율 - 은행별", "ldr"),
    ],
    "bs_top": [
        ("bt_asset", "총자산 구성 추이", "조원", "stackj", {"top": 1, "bars": [
            {"k": "bs_cash", "n": "현금·예치금", "c": "#2B2D6E"}, {"k": "bs_sec", "n": "유가증권", "c": "#8FAADC"},
            {"k": "bs_loan", "n": "대출채권", "c": "#4472C4"}, {"k": "bs_fixed", "n": "고정자산", "c": "#F5B301"}, {"k": "bs_other", "n": "기타", "c": "#BFBFBF"}]}),
        ("bt_liab", "부채·자본 구성 추이", "조원", "stackj", {"bars": [
            {"k": "bs_dep", "n": "예수부채", "c": "#2B2D6E"}, {"k": "bs_borrow", "n": "차입부채", "c": "#E8312F"},
            {"k": "bs_oth_l", "n": "기타부채", "c": "#FFE699"}, {"k": "bs_equity", "n": "자기자본", "c": "#70AD47"}]}),
        ("bt_equity", "자기자본 추이", "억원", "bar", None),
    ],
    "bs": _row_charts(BS_ROWS),
    "is": _row_charts([(n, "eok", k, "is_" + k, i, b) for n, k, i, b in IS_ROWS]),
}
SERIES_KEY = {"pr_ni": "is_ni", "pr_core": "is_core", "pr_nii": "is_nii", "pr_fee": "is_fee", "pr_ppop": "is_ppop", "pr_credit": "is_credit",
              "pf_c_core": "is_core", "pf_c_nii": "is_nii", "pf_c_fee": "is_fee", "pf_c_oth": "is_oth", "pf_c_sga": "is_sga", "pf_c_credit": "is_credit",
              "pf_c_ppop": "is_ppop", "pf_c_ni": "is_ni", "ln_total": "ln_total", "fd_borrow": "bs_borrow", "bt_equity": "bs_equity"}
PAIRED = {"aq", "cp"}   # 차트마다 은행별 비교 차트를 같은 순서로 아래에 붙이는 탭
ALLCO_YMAX = {"aq_subr": {"ymax": 3}, "aq_subwatchr": {"ymax": 5}, "aq_cov": {"ymax": 500}, "pf_credit": {"ymax": 3},
              "del_total": {"ymax": 3}, "del_corp": {"ymax": 4}, "del_hh": {"ymax": 3}, "del_large": {"ymax": 5}, "del_sme": {"ymax": 4},
              "del_sole": {"ymax": 4}, "sb_corp": {"ymax": 4}, "sb_hh": {"ymax": 3}, "aq_netsub_eq": {"ymin": -30, "ymax": 10}}

CHART_NOTES = {
    "rt_nim": RATES_NOTE,
    "pf3_ldiff": "위의 '대출·예수금 이자율과 예대금리차' 차트의 막대(원화대출채권 평균이자율 - 원화예수금 평균이자율)를 국내은행 전체·은행 유형별로 비교한 거예요. 유형 값은 평잔 가중평균이고, FISIS가 따로 공시하는 원화예대금리차와는 0.1%p 안팎 차이가 날 수 있어요. 인터넷전문은행 유형은 출범 초기 값이 -5%까지 내려가 다른 선이 눌려서 비교선에서 뺐어요.",
    "pf3_nim": "FISIS 수익성 표의 명목순이자마진(이자순이익/이자수익자산, 평잔 가중평균 합산)이에요. 2019년까지는 연 1회(12월)만 있어서 그 구간은 점 사이를 이어 그렸고, 2024년 1~3분기와 2025년 1분기는 FISIS 값이 비어 있어요.",
    "pf3_cir": "판관비 ÷ 영업순수익이고 연초부터 해당 분기까지의 누계 기준이에요(영업순수익 = 이자이익+수수료이익+기타 비이자이익). 낮을수록 효율적이에요. 인터넷전문은행 유형은 출범 초기 적자로 값이 200%까지 나와 다른 선이 눌려서 비교선에서 뺐어요(위에서 카카오뱅크 등을 직접 고르면 볼 수 있어요).",
    "pf3_roa": "최근 4분기 당기순이익 ÷ 총자산(5개 분기말 평균)이에요. 분기마다 연초 누계로 다시 시작하는 값보다 계절성이 없어서 추이를 보기 좋아요. 인터넷전문은행 유형은 출범 초기 적자(-6%)로 다른 선이 눌려서 비교선에서 뺐어요.",
    "rt_spread": "FISIS 수익성 표의 원화대출채권 평균이자율·원화예수금 평균이자율(분기 값, 평잔 기준)이에요. 막대는 두 값의 차이(대출-예수금)라서, FISIS가 따로 공시하는 원화예대금리차와는 "
                 "합산 가중치 차이로 0.1%p 안팎 다를 수 있어요. 위에서 은행을 고르면 그 은행 값이 나와요.",
    "s47s_0": "FISIS 유형별 대출채권(여신종별 원화대출금, 통계표 SA047) 기준이에요. 비중의 분모는 원화대출금(은행간 대여금 제외)이고 기업자금+가계자금+공공 및 기타자금 = 100%예요.",
    "s47s_3": "개인사업자 대출은 FISIS에서 중소기업 대출에 포함돼 있어서, 개인사업자 비중은 중소기업 비중의 일부예요.",
    "s47g_tot": "전년 동기 대비 증가율이에요. 은행 유형·전체의 증가율은 합산 잔액으로 계산해서 은행 간 합병·신설의 영향이 들어가요. 인터넷전문은행 유형은 잔액이 작아 증가율이 수백 %까지 나와서 이 구간 차트에서는 비교선에서 뺐어요(위에서 카카오뱅크 등을 직접 고르면 볼 수 있어요).",
    "pr_dual": "막대: 당기순이익(당분기, 좌축), 선: ROA(우축, 당분기 순이익 ×4 ÷ 총자산 분기 평잔).",
    "pf_decomp": "분기(당분기) 금액이에요. 당기순이익 = 이자이익 + 수수료이익 + 기타 영업이익(비이자: 유가증권·외환·파생 손익 등, 대손비용 제외) + 영업외손익 - 판관비 - 대손비용 - 법인세이고, "
                 "비용 항목(판관비·대손비용·법인세)은 0 아래로 쌓았어요. 검은 마름모가 이 합계인 당기순이익이에요. 위에서 은행을 고르면 그 은행의 분해가 나와요.",
    "ln_stack": "개인사업자 대출은 FISIS에서 중소기업 대출에 포함돼서, 중소기업은 개인사업자를 뺀 값으로 쌓았어요.",
    "ln_ldr": "원화대출금(은행계정) ÷ 원화예수금. 특수은행(KDB·수출입 등)은 예수금이 적어 전체 예대율이 높게 나와요.",
    "ln_ms": "점유율 분모는 20개 은행 합계예요. 은행별 차트는 총자산 상위 15개 은행을 그려요(위에서 다른 은행을 고르면 함께 표시).",
    "ln_sc": "은행계정 유가증권 구성(FISIS 유가증권 보유현황, 2008.Q1부터).",
    "aq_c_sub": "인터넷전문은행·특수은행 값이 커서 아래 은행별 차트의 세로축은 잘라서 보여줘요(은행을 고르면 값을 볼 수 있어요).",
    "aq_c_net": "음수는 충당금이 고정이하여신보다 많다는 뜻이에요. 아래 은행별 차트는 세로축을 -30%~10%로 제한했어요.",
    "cp_c_bis": "규제 최소 비율은 총자본 10.5%·기본자본 8.5%·보통주자본 7%(바젤III 시행 이후, 완충자본 포함)이에요.",
    "fd_lcr": "LCR은 2015.Q1부터 제공돼요(규제 최소 100%).",
    "fd_nsfr": "NSFR은 2018.Q1부터 제공돼요(규제 최소 100%).",
    "bt_asset": "선택 대상의 총자산 구성이에요.",
}

# 은행별 비교 막대에서 고를 수 있는 지표
CBAR_KEY = [
    ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"), ("pf_nim", "순이자마진(NIM)", "%"), ("pf_spread", "원화예대금리차", "%"), ("pf_cir", "판관비/영업순수익", "%"),
    ("pf_nonint", "비이자이익 비중", "%"), ("pf_credit", "대손비용률", "%"), ("aq_subr", "고정이하여신비율", "%"), ("aq_subwatchr", "요주의이하여신비율", "%"),
    ("aq_cov", "충당금/고정이하여신", "%"), ("del_total", "연체율", "%"), ("del_hh", "연체율 - 가계", "%"), ("del_corp", "연체율 - 기업", "%"),
    ("cp_bis", "BIS 총자본비율", "%"), ("cp_cet1", "보통주자본비율", "%"), ("cp_lev", "레버리지", "배"), ("ldr", "예대율", "%"), ("lq_lcr", "LCR", "%"),
    ("lq_nsfr", "NSFR", "%"), ("lm_hh", "가계자금 비중", "%"), ("lm_mort", "주택담보 비중", "%"), ("lm_large", "대기업 대출 비중", "%"), ("lm_sme", "중소기업 대출 비중", "%"), ("lm_corp", "기업자금 비중", "%"), ("lm_sole", "개인사업자 비중", "%"),
    ("bs_asset", "총자산", "억원"), ("bs_equity", "자기자본", "억원"), ("ln_total", "원화대출금", "억원"), ("dp_won", "원화예수금", "억원"),
    ("ms_asset", "총자산 점유율", "%"), ("gry_loan", "원화대출금 증가율(전년 동기)", "%"), ("gry_large", "대기업 대출 증가율(전년 동기)", "%"),
    ("gry_sme", "중소기업 대출 증가율(전년 동기)", "%"), ("gry_hh", "가계대출 증가율(전년 동기)", "%"), ("gry_mort", "주택담보 증가율(전년 동기)", "%"),
]
CBAR_PERF = [
    ("is_ni", "당기순이익", "억원"), ("is_core", "영업순수익", "억원"), ("is_nii", "이자이익", "억원"), ("is_fee", "수수료이익", "억원"),
    ("is_ppop", "충당금적립전영업이익", "억원"), ("is_credit", "대손비용", "억원"), ("pf_roa", "ROA", "%"), ("pf_roe", "ROE", "%"),
]
CTABLE_COLS = [
    {"n": "영업순수익", "k": "is_core", "u": "eok"}, {"n": "이자이익", "k": "is_nii", "u": "eok"}, {"n": "대손비용", "k": "is_credit", "u": "eok"},
    {"n": "충전영업이익", "k": "is_ppop", "u": "eok"}, {"n": "당기순이익", "k": "is_ni", "u": "eok"},
    {"n": "당기순이익 전년동기대비", "k": "is_ni", "u": "pct", "yoy": True}, {"n": "ROA", "k": "pf_roa", "u": "pct"},
    {"n": "BIS 총자본비율", "k": "cp_bis", "u": "pct"}, {"n": "총자산", "k": "bs_asset", "u": "eok"},
]

# (한기평, 한신평, NICE) - 한기평 Data Sheet 일반은행 2026.3Q·한신평 Data Package 은행 2026.2Q 신용등급 현황(장기, S=안정적). NICE NDB에는 등급이 없어 비워둠.
# 특수은행·인터넷전문은행(농협·수협·IBK·KDB·수출입·케이·토스)은 두 신평사 은행 자료의 등급 현황에 없다.
RATINGS = {
    "국민은행": ("AAA(S)", "AAA(S)", None), "신한은행": ("AAA(S)", "AAA(S)", None), "우리은행": ("AAA(S)", "AAA(S)", None), "하나은행": ("AAA(S)", "AAA(S)", None),
    "SC제일은행": ("AAA(S)", "AAA(S)", None), "한국씨티은행": ("AA+(S)", "AA+(S)", None), "iM뱅크": ("AAA(S)", "AAA(S)", None),
    "부산은행": ("AAA(S)", "AAA(S)", None), "경남은행": ("AA+(S)", "AA+(S)", None), "광주은행": ("AA+(S)", "AA+(S)", None),
    "전북은행": ("AA+(S)", "AA+(S)", None), "제주은행": ("AA+(S)", "AA+(S)", None), "카카오뱅크": (None, "AA+(S)", None),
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
        '<div class="control-row"><label>은행(검색 가능) '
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
    if kind in ("dual", "cmp3", "cmp3m", "stackj", "scatter", "allco", "rates", "rspread"):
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
        '<p class="caption">선택 기간과 관계없이 고른 기준 분기의 전 은행 값이에요. 빨간 막대는 위에서 고른 은행이에요.</p></div></div></div>'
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
    return _table_html(TAB_TABLES[tab]) if tab in TAB_TABLES else ""


def render_list_tab(rows: list[dict], qlabel: str) -> str:
    """전체 리스트: FISIS 은행별 주요 수치와 신평사 신용등급."""
    rows = sorted(rows, key=lambda r: -(r["bs_asset"] or 0))
    body = []
    cell = lambda v, d: f'<td data-v="{"" if v is None else v}">{d}</td>'
    amt = lambda v: cell(v, "" if v is None else f"{v:,.0f}")
    pct = lambda v, n=2: cell(v, "" if v is None else f"{v:,.{n}f}%")
    for i, r in enumerate(rows, 1):
        grades = RATINGS.get(r["name"], (None, None, None))[:2]
        body.append(
            "<tr>" + cell(i, i) + f'<td data-v="{r["name"]}">{r["name"]}</td><td data-v="{r["group"]}">{r["group"]}</td>'
            + amt(r["bs_asset"]) + amt(r["bs_equity"]) + pct(r["pf_roa"]) + pct(r["pf_roe"], 1) + pct(r["cp_bis"], 2) + pct(r["aq_subr"]) + pct(r["del_total"])
            + pct(r["ms_asset"], 1)
            + "".join(f'<td data-v="{_grade_rank(x)}" style="text-align:center;">{x or ""}</td>' for x in grades)
            + "</tr>"
        )
    heads = ["No", "은행", "유형", "총자산(억원)", "자기자본(억원)", "ROA", "ROE", "BIS 총자본비율", "고정이하여신비율", "연체율", "총자산 점유율", "한기평(KR)", "한신평"]
    th = "".join(
        f'<th class="sortable" data-text="{1 if i in (1, 2) else 0}"{" data-dir=" + chr(34) + "-1" + chr(34) if i == 3 else ""} '
        f'onclick="tblSort(this)">{h}<span class="sort-arrow">{" ▼" if i == 3 else ""}</span></th>'
        for i, h in enumerate(heads))
    return (
        f'<h4>국내은행 전체 리스트 <span class="caption" style="font-weight:normal;">(재무는 {qlabel} 기준, 열 제목을 누르면 정렬)</span></h4>'
        f'<div style="overflow-x:auto;"><table class="data-table kis-ltable" id="bankListTable"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
        f'<p class="caption">FISIS에 보고하는 {len(rows)}개 은행이에요(신평사 3사 자료의 은행을 모두 포함). 재무 수치는 FISIS 기준이고 ROA·ROE는 당기순이익(누계, 연환산) ÷ ((직전 결산말+해당 시점) 평균)이에요. '
        '신용등급은 한기평 Data Sheet 2026.3Q·한신평 Data Package 2026.2Q의 신용등급 현황(장기, S=안정적)이고, 비어 있는 칸은 해당 신평사 자료에 없는 은행이에요'
        '(특수은행·인터넷전문은행 대부분이 해당). NICE 자료(NDB)에는 신용등급이 없어서 열을 두지 않았어요.</p>'
    )


def render_bodies(prefix: str, quarters: list[str], list_html: str = "") -> list[str]:
    ctl = render_controls()

    def sec(name):
        if name in PAIRED:   # 3열: 위는 선택 은행 비교 차트, 아래는 같은 지표 순서의 은행별 비교 차트
            left = [(key, title, unit, kind, {**extra, "pair": 1}) for key, title, unit, kind, extra in SECTIONS[name]]
            right = [(key + "_all", title + " - 은행별", unit, "allco", {"k": extra["k"], "pair": 1, **ALLCO_YMAX.get(extra["k"], {})})
                     for key, title, unit, kind, extra in SECTIONS[name]]
            return (f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, left)
                    + '<h4>은행별 비교 (국내은행 전체 + 총자산 상위 15개 은행)</h4>' + _grid(prefix, right))
        return f'<h4>{SECTION_TITLES[name]}</h4>' + _grid(prefix, SECTIONS[name])

    bodies = {
        "주요 지표": (ctl + _cbar(prefix, "cb_key", "은행별 지표 비교", CBAR_KEY, quarters)
                  + f'<h4>{SECTION_TITLES["sa047_share"]}</h4>' + _grid(prefix, SECTIONS["sa047_share"])
                  + f'<h4>{SECTION_TITLES["sa047_growth"]}</h4>' + _grid(prefix, SECTIONS["sa047_growth"])
                  + sec("key")),
        "최근 실적": ctl + _cbar(prefix, "cb_perf", "은행별 실적 비교", CBAR_PERF, quarters) + sec("perf_trend") + _ctable("은행별 최신 실적"),
        "수익성": (ctl + f'<h4>{SECTION_TITLES["rates"]}</h4>' + _grid(prefix, SECTIONS["rates"], cols=1)
                 + f'<h4>{SECTION_TITLES["spread"]}</h4>' + _grid(prefix, SECTIONS["spread"], cols=1)
                 + f'<h4>{SECTION_TITLES["pf"]}</h4>' + _grid(prefix, SECTIONS["pf"], cols=1)
                 + f'<h4>{SECTION_TITLES["pf_trend"]}</h4>' + _grid(prefix, SECTIONS["pf_trend"])
                 + f'<h4>{SECTION_TITLES["pf3"]}</h4>' + _grid(prefix, SECTIONS["pf3"])),
        "여신·규모": ctl + _tables("여신·규모") + sec("ln"),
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
