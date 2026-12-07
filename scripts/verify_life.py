"""생명보험 페이지 숫자를 신평사 2026.2Q 자료와 대조한다 (엑셀은 저장소에 두지 않고 경로를 인자로 받음).

사용: python scripts/verify_life.py "<NICE NDB.xlsx>" "<한기평 Data Sheet.xlsx>"
FISIS로 계산한 2026.06 값(life_data.py)과 엑셀 값이 허용 오차 안인지 항목·회사별로 출력한다.
"""
import sys
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
warnings.filterwarnings("ignore")

import openpyxl  # noqa: E402

from life_data import LifeData  # noqa: E402

NICE_SHEETS = {
    "삼성생명보험": "삼성생명", "한화생명보험": "한화생명", "교보생명보험": "교보생명", "신한라이프생명보험": "신한라이프", "농협생명보험": "농협생명",
    "미래에셋생명보험": "미래에셋생명", "동양생명보험": "동양생명", "흥국생명보험": "흥국생명", "케이디비생명보험": "KDB생명", "메트라이프생명보험": "메트라이프",
    "디비생명보험": "DB생명", "아이엠라이프생명보험": "iM라이프", "푸본현대생명보험": "푸본현대생명", "하나생명보험": "하나생명", "아이비케이연금보험": "IBK연금",
    "라이나생명보험": "라이나생명", "비엔피파리바카디프생명보험": "BNP파리바카디프", "에이비엘생명보험": "ABL생명", "에이아이에이생명보험": "AIA생명",
    "처브라이프생명보험": "처브라이프", "케이비라이프생명보험": "KB라이프",
}
# NICE 행 이름(처음 나오는 것) -> life_data 키
NICE_ROWS = {
    "자산총계": "bs_asset", "총부채": "bs_liab", "책임준비금": "bs_reserve", "자본총계": "bs_equity", "보험영업이익(보험손익)": "is_ins_ytd",
    "투자영업이익(투자손익)": "is_inv_ytd", "당기순이익": "is_ni_ytd", "보장성 보유계약 비중": "ct_protr", "신계약률": "ct_newr",
    "효력상실해약률": "ct_lapse", "가중부실자산비율": "aq_wnpl", "고정이하여신비율": "aq_loan_subr", "안전자산 비중": "aq_safer",
    "운용자산이익률": "pf_yield", "보험금 지급률": "pf_payout", "지급여력비율(K-ICS 경과조치 후)": "cp_solv", "자기자본비율": "cp_eqr",
    "ROA": "pf_roa", "ROE": "pf_roe", "유동성 비율": "lq_ratio", "유가증권": "bs_sec", "국공채 및 특수채": "iv_gov", "외화유가증권": "iv_fx",
    "대출채권": "bs_loan", "부동산": "bs_re", "운용자산 계": "bs_oper", "일반계정소계": "is_pm_gen_ytd", "(보장성)": "is_pm_prot_ytd",
    "(저축성)": "is_pm_sav_ytd", "특별계정소계": "is_pm_special_ytd", "수입보험료 계": "is_pm_total_ytd",
}
KR_NAMES = {"삼성생명": "삼성생명", "한화생명": "한화생명", "교보생명": "교보생명", "신한라이프생명": "신한라이프", "농협생명": "농협생명",
            "KB라이프생명": "KB라이프", "미래에셋생명": "미래에셋생명", "KDB생명": "KDB생명", "IM라이프생명": "iM라이프", "ABL생명": "ABL생명",
            "푸본현대생명": "푸본현대생명"}
KR_ROWS = {
    "보험계약마진(CSM)": "li_csm", "운용자산": "bs_oper", "현금예금 등": "bs_cash", "일반계정자산": "bs_gen", "총자산": "bs_asset", "책임준비금": "bs_reserve",
    "총부채": "bs_liab", "자본금": "bs_capital", "이익잉여금": "bs_earn", "해약환급금준비금": "bs_surr", "기타포괄손익누계액": "bs_oci",
    "자기자본": "bs_equity", "보험료수입": "is_pm_total_ytd", "보험손익": "is_ins_ytd", "보험‧재보험수익": "is_ins_rev_ytd",
    "보험‧재보험비용": "is_ins_cost_ytd", "투자손익": "is_inv_ytd", "영업이익": "is_op_ytd", "법인세비용차감전순이익": "is_pretax_ytd",
    "당기순이익": "is_ni_ytd", "총자산증가율(전년말 대비)": "gr_asset", "CSM증가율(전년말 대비)": "gr_csm", "보험료수입증가율(전년 동기 대비)": "gr_prem",
    "월납보험료 기준 시장점유율": "ms_month", "총자산 기준 시장점유율": "ms_asset", "CSM/보험부채": "li_csmr", "보장성": "mix_prot", "저축성": "mix_sav",
    "퇴직": "mix_ret", "변액": "mix_var", "단체 및 기타": "mix_other", "안전자산비중": "aq_safer", "위험자산비중": "aq_riskr",
    "총자산세전이익률": "pf_roa_pre", "총자산순이익률": "pf_roa", "보험이익/보험수익": "pf_insm", "운용자산이익률": "pf_yield",
    "가중부실자산비율": "aq_wnpl", "고정이하자산비율": "aq_subr", "대출채권 연체율(1M+)": "aq_delr", "대손충당금/고정이하대출채권": "aq_cov",
    "지급여력비율(규제비율)": "cp_solv", "지급여력비율(경과조치전)": "cp_solv_pre", "레버리지배율(배)": "cp_lev", "유동성비율": "lq_ratio",
    "주식/출자금": "iv_stock_r", "국공채/특수채": "iv_gov_r", "금융채": "iv_fin_r", "회사채": "iv_corp_r", "수익증권": "iv_fund_r",
    "외화유가증권": "iv_fx_r", "기타유가증권": "iv_etc_r",
}


def check(label, name, mine, ref, stats, source):
    if not isinstance(ref, (int, float)) or mine is None or not np.isfinite(mine):
        return
    amount = abs(ref) >= 1000
    tol = max(2.0, abs(ref) * 0.002) if amount else 0.15
    stats[source][0] += 1
    if abs(mine - ref) > tol:
        stats[source][1] += 1
        stats["detail"].append((source, label, name, mine, ref))


def main(nice_path, kr_path):
    ld = LifeData()
    last = ld.cal[-1]
    vals = {}

    def val(key, name):
        if key not in vals:
            vals[key] = ld.value(key)[last]
        return vals[key].get(name)

    stats = defaultdict(lambda: [0, 0])
    stats["detail"] = []

    wb = openpyxl.load_workbook(nice_path, data_only=True, read_only=True)
    for sheet, name in NICE_SHEETS.items():
        rows = list(wb[sheet].iter_rows(min_row=1, max_row=90, values_only=True))
        header = next(r for r in rows if len(r) > 3 and str(r[2]).replace(" ", "") == "구분")
        dates = [i for i, v in enumerate(header) if hasattr(v, "year") and (v.year, v.month) == (int(last[:4]), int(last[4:]))]
        seen = set()
        for r in rows:
            label = str(r[2]).strip() if len(r) > 2 and r[2] else ""
            if label in NICE_ROWS and label not in seen:
                seen.add(label)
                check(label, name, val(NICE_ROWS[label], name), r[dates[0]], stats, "NICE")

    wb = openpyxl.load_workbook(kr_path, data_only=True, read_only=True)
    rows = list(wb[f"{last[:4]}({last[4:]})"].iter_rows(min_row=1, max_row=90, values_only=True))
    cols = {KR_NAMES[v]: i for i, v in enumerate(rows[3]) if v in KR_NAMES}
    seen = set()
    for r in rows:
        label = str(r[4]).strip() if len(r) > 4 and r[4] else ""
        if label in KR_ROWS and label not in seen:
            seen.add(label)
            for name, i in cols.items():
                check(label, name, val(KR_ROWS[label], name), r[i], stats, "KR")

    by_label = defaultdict(list)
    for source, label, name, mine, ref in stats["detail"]:
        by_label[(source, label)].append(f"{name} {mine:,.2f}/{ref:,.2f}")
    for (source, label), items in sorted(by_label.items(), key=lambda kv: -len(kv[1])):
        print(f"[{source}] {label} ({len(items)}건) FISIS/엑셀: " + ", ".join(items[:5]))
    for source in ("NICE", "KR"):
        print(f"{source}: 비교 {stats[source][0]}건 중 허용 오차 초과 {stats[source][1]}건")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
