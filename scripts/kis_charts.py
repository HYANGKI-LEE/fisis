"""저축은행 Data Package(한국신용평가 양식) 항목 차트용 데이터/HTML 생성.

SBI 탭 기준으로 하늘색 구분자(재무상태표, 손익계산서, 차주별 원화대출금, 자산건전성, 수익성,
자본적정성, 유동성) 아래 항목들을 FISIS final_df에서 직접 계산해 "회사 x 항목 x 분기" JSON으로 내장하고,
브라우저(scripts/kis_charts.js)에서 회사/기간 선택에 맞춰 2열 차트로 그린다.

항목 정의는 Data Package 값과 SBI 2026.06 기준으로 맞춰봤고(이자이익, 수수료이익, 유가증권관련이익,
기타영업이익, 판관비, 대손상각비, 영업이익, 영업외이익, 당기순이익, 총여신, 고정이하여신, 연체액, BIS,
유동성비율 등 일치), 비율 항목은 주석(NIM/대손비용률/판관비율 정의)을 따랐다.
금액은 억원, 손익은 당분기, 비율은 분기 연율화(x4) 기준.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR))

from dashboard.format import format_ym  # noqa: E402
from dashboard.loader import latest_final_df_path  # noqa: E402
import kofia_fill  # noqa: E402

START_YM = 200706   # final_df에 있는 가장 이른 분기부터
# 2015년까지는 회계연도가 7월~6월이고 반기(6/12월)만 공시됐다. 이 기간 12월 '누계'는 7~12월 6개월, 6월 '누계'는
# 7~6월 12개월 값이라 '누계'를 같은 회계연도 안에서 차분해 반기 흐름을 만든다(금액 차트는 분기 평균으로 환산,
# 비율은 반기 x2 연율화). 분기 공시가 시작된 2016.Q1부터는 '당분기' 값을 그대로 쓴다.
FLOW_START_YM = 201603
ALL_LABEL = "저축은행 전체"

# 섹션 -> 서브탭 배치 (차주별 원화대출금은 자산건전성 탭 아래)
TAB_SECTIONS = {
    "재무상태표": ["bs"],
    "손익계산서": ["is"],
    "수익성": ["profit"],
    "자산건전성": ["asset", "borrower"],
    "자본적정성": ["capital"],
    "유동성": ["liquidity"],
}

# 모든 기간 선택 버튼 공통 (숫자+년 = 최근 N년)
PERIOD_PRESETS = ["1년", "2년", "3년", "4년", "5년", "7년", "10년", "전체", "설정"]

# 탭별 차트 열 수 (기본 2열)
TAB_COLUMNS = {}   # 기본 3열
DEFAULT_COLUMNS = 3

SECTION_TITLES = {
    "bs": "재무상태표 (단위: 억원)",
    "is": "손익계산서 (단위: 억원, 당분기)",
    "profit": "수익성 추이 (비율은 분기 연율화)",
    "asset": "자산건전성 (단위: %, 회색 선: 업권 전체·신평사 유효등급 보유사)",
    "borrower": "차주별 원화대출금 (잔액: 억원, 구성비: %)",
    "capital": "자본적정성 (회색 선: 업권 전체·신평사 유효등급 보유사)",
    "liquidity": "유동성 (단위: %, 회색 선: 업권 전체·신평사 유효등급 보유사)",
}


def _mat(df: pd.DataFrame, qcols: list[str], table: str, code: str, item: str | None = None) -> pd.DataFrame:
    """통계표/코드 한 줄을 회사 x 분기 행렬(원 단위)로. 같은 코드에 구분명이 바뀐 행이 둘 이상이면
    분기별로 값이 있는 쪽을 합친다(groupby first)."""
    t = df[(df["통계표코드"].astype(str) == table) & (df["코드"] == code)]
    if item is not None:
        t = t[t["항목"] == item]
    t = t.copy()
    t[qcols] = t[qcols].apply(pd.to_numeric, errors="coerce")
    return t.groupby("금융회사명")[qcols].first()


def _fiscal(yyyymm: int) -> tuple[int, int]:
    """저축은행 회계연도는 2015년까지 7월~다음해 6월이었다(2015.12까지 반기 공시). (회계연도, 회계연도 시작 후 경과 개월)
    예: 200812 -> (2009, 6) / 200906 -> (2009, 12). 이 기간 12월 '누계'는 7~12월(6개월), 6월 '누계'는 7~6월(12개월)이다."""
    y, m = divmod(yyyymm, 100)
    return (y if m <= 6 else y + 1), ((m - 6 - 1) % 12) + 1


def build_kis_payload(sector: str, rated: list[str]) -> dict | None:
    path = latest_final_df_path(sector)
    if path is None:
        return None
    df = pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)
    df = kofia_fill.fill_frame(df, sector)
    qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and int(c) >= START_YM]
    if not qcols:
        return None

    # 분기 달력(빈 분기는 NaN) - 반기 공시 시절에도 직전 분기 shift가 어긋나지 않게 함
    cal, y, m = [], int(qcols[0]) // 100, int(qcols[0]) % 100
    while y * 100 + m <= int(qcols[-1]):
        cal.append(f"{y * 100 + m:06d}")
        m += 3
        if m > 12:
            y, m = y + 1, m - 12

    base = _mat(df, qcols, "SE003", "A", "금액").reindex(columns=cal)
    companies = base.index.tolist()

    def g(table, code, item=None, scale=1e8):
        return _mat(df, qcols, table, code, item).reindex(index=companies, columns=cal) / scale

    n_co = len(companies)
    cal_i = np.array([int(c) for c in cal])

    # --- 손익 흐름: 분기 공시 시작(2016.Q1~)은 '당분기' 값, 그 이전(반기 공시)은 '누계'를 같은 해 직전 보고
    #     시점과 차분해서 반기 흐름을 만든다. months = 각 보고 기간의 길이(개월).
    rep_cum = g("SE006", "C", "누계", scale=1.0).notna().to_numpy()
    rep_q = g("SE006", "C", "당분기", scale=1.0).notna().to_numpy()
    months = np.full((n_co, len(cal)), np.nan)
    last_m, fy = np.zeros(n_co), None
    for j, t in enumerate(cal_i):
        if t >= FLOW_START_YM:
            months[:, j] = np.where(rep_q[:, j], 3.0, np.nan)
            continue
        fy_key, m_fy = _fiscal(int(t))
        if fy_key != fy:
            fy, last_m = fy_key, np.zeros(n_co)
        months[:, j] = np.where(rep_cum[:, j], m_fy - last_m, np.nan)
        last_m = np.where(rep_cum[:, j], m_fy, last_m)
    months_df = pd.DataFrame(months, index=companies, columns=cal)
    ann = 12.0 / months_df           # 연율화 배수 (분기 4, 반기 2)
    q_equiv = months_df / 3.0        # 한 분기 환산 나눗수 (반기 2)

    def P(code):
        """손익 항목의 기간별 흐름(분기 공시 이후는 당분기, 이전은 누계 차분)."""
        qv = g("SE006", code, "당분기").to_numpy()
        cv = g("SE006", code, "누계").to_numpy()
        res = np.full(qv.shape, np.nan)
        last_v, fy = np.zeros(n_co), None
        for j, t in enumerate(cal_i):
            if t >= FLOW_START_YM:
                res[:, j] = qv[:, j]
                continue
            fy_key, _ = _fiscal(int(t))
            if fy_key != fy:
                fy, last_v = fy_key, np.zeros(n_co)
            if True:
                res[:, j] = np.where(rep_cum[:, j], cv[:, j] - last_v, np.nan)
                last_v = np.where(rep_cum[:, j] & ~np.isnan(cv[:, j]), cv[:, j], last_v)
        return pd.DataFrame(res, index=companies, columns=cal)

    def lag(x):
        """보고 기간의 시작 시점(= 기간 길이만큼 이전 분기말) 값."""
        v, out = x.to_numpy(), np.full(x.shape, np.nan)
        for j in range(len(cal)):
            k = months[:, j] / 3.0
            ok = ~np.isnan(k)
            src = j - np.where(ok, k, 0).astype(int)
            valid = ok & (src >= 0)
            rows = np.where(valid)[0]
            out[rows, j] = v[rows, src[rows]]
        return pd.DataFrame(out, index=x.index, columns=x.columns)

    def ltm(flow):
        """최근 12개월(4개 분기 열) 안에서 보고된 기간들의 합 - 기간 합이 12개월일 때만."""
        f, mo, out = flow.fillna(0).to_numpy(), months_df.fillna(0).to_numpy(), np.full(flow.shape, np.nan)
        for j in range(3, f.shape[1]):
            tot, cov = f[:, j - 3:j + 1].sum(axis=1), mo[:, j - 3:j + 1].sum(axis=1)
            out[:, j] = np.where(cov == 12, tot, np.nan)
        return pd.DataFrame(out, index=flow.index, columns=flow.columns)

    A = lambda c: g("SE003", c, "금액")           # 자산
    L = lambda c: g("SE004", c, "금액")           # 부채 및 자본
    fill0 = lambda x: x.fillna(0)
    qe = lambda d: d / q_equiv                    # 금액 차트: 반기 값은 분기 평균으로 환산

    asset, cash, sec, loan = A("A"), A("A1"), A("A2"), A("A3")
    liab, dep, borrow, equity = L("A1"), L("A11"), L("A12"), L("A2")

    metrics: dict[str, dict] = {}

    def add_sum(key, d):
        metrics[key] = {"kind": "sum", "df": d}

    def add_ratio(key, num, den, mult=100.0):
        metrics[key] = {"kind": "ratio", "num": num, "den": den, "mult": mult}

    # ---------------- 재무상태표
    add_sum("bs_asset", asset)
    add_sum("bs_cash", cash)
    add_sum("bs_sec", sec)
    add_sum("bs_loan", loan)
    add_sum("bs_allow", -A("A31"))
    add_sum("bs_other", asset - fill0(cash) - fill0(sec) - fill0(loan))
    add_sum("bs_liab", liab)
    add_sum("bs_dep", dep)
    add_sum("bs_borrow", borrow)
    add_sum("bs_oliab", liab - fill0(dep) - fill0(borrow))
    add_sum("bs_equity", equity)
    add_sum("bs_cap", L("A21"))
    add_sum("bs_capsur", L("A22"))
    add_sum("bs_re", L("A23"))
    add_sum("bs_adj", L("A24"))
    add_sum("bs_oci", L("A25"))

    # ---------------- 손익계산서 (당분기)
    interest = P("A1") - P("B1")
    fee = P("A2") - P("B2")
    secg = P("A3") - P("B5")
    other = P("A24") - P("B3")
    op = P("C")
    prov_exp = P("B3G0")
    sga = P("B4")
    ni = P("K")
    add_sum("is_total", qe(op))       # Data Package 표에서 총영업이익 = 영업이익과 같은 값
    add_sum("is_int", qe(interest))
    add_sum("is_fee", qe(fee))
    add_sum("is_sec", qe(secg))
    add_sum("is_oth", qe(other))
    add_sum("is_sga", qe(sga))
    add_sum("is_ppop", qe(op + prov_exp))
    add_sum("is_prov", qe(prov_exp))
    add_sum("is_op", qe(op))
    add_sum("is_nonop", qe(P("L")))
    add_sum("is_ni", qe(ni))
    # 손익계산서 표의 연도(12월) 열용: 최근 4개 분기 합계(억원)
    for key, flow in (("is_total", op), ("is_int", interest), ("is_fee", fee), ("is_sec", secg), ("is_oth", other),
                      ("is_sga", sga), ("is_ppop", op + prov_exp), ("is_prov", prov_exp), ("is_op", op),
                      ("is_nonop", P("L")), ("is_ni", ni)):
        add_sum(key + "_ltm", ltm(flow))

    # ---------------- 수익성 (분기 연율화, 분모는 분기 평잔)
    avg_asset = (asset + lag(asset)) / 2
    earn_assets = cash + sec + loan + A("A51") + A("A52")
    avg_earn = (earn_assets + lag(earn_assets)) / 2
    add_sum("pf_avg", avg_asset)
    add_ratio("pf_roa", ni * ann, avg_asset)
    add_ratio("pf_ppop", (op + prov_exp) * ann, avg_asset)
    add_ratio("pf_nim", interest * ann, avg_earn)
    # 운용금리 = 이자수익 / 이자수익자산 평잔, 조달금리 = 이자비용 / 이자부담부채(예수부채+차입부채) 평잔 (모두 연율화)
    fund = fill0(dep) + fill0(borrow)
    avg_fund = (fund + lag(fund)) / 2
    add_ratio("pf_yield", P("A1") * ann, avg_earn)
    add_ratio("pf_cost", P("B1") * ann, avg_fund)
    prov_cost = prov_exp + fill0(P("B53")) - fill0(P("A24D0")) - fill0(P("A4"))
    add_ratio("pf_prov", prov_cost * ann, avg_asset)
    add_ratio("pf_sga", sga * ann, avg_asset)
    # 수익성 탭 ROA 차트용(4분기누적): 최근 12개월 당기순이익 / 기초~기말 분기말 총자산 평균
    avg5 = asset.T.rolling(5, min_periods=1).mean().T
    add_ratio("pf_roa4", ltm(ni), avg5)
    # 주요 손익 구성(총자산 대비): 이익은 +, 비용은 - 부호로 저장 (최근 실적 탭의 손익 분해 차트용)
    prov_img = fill0(P("B53")) - fill0(P("A4")) + P("B3G") - fill0(P("A24D"))   # 충당부채전입액이 없는 시기는 NaN
    add_ratio("dc_int", interest * ann, avg_asset)
    add_ratio("dc_sec", secg * ann, avg_asset)
    add_ratio("dc_fee", fee * ann, avg_asset)
    add_ratio("dc_sga", -sga * ann, avg_asset)
    add_ratio("dc_prov", -prov_img * ann, avg_asset)
    # 수익성 표의 연도 열용(최근 4개 분기 합계 / 기초~기말 5개 분기말 평균)
    earn_avg5 = earn_assets.T.rolling(5, min_periods=1).mean().T
    add_sum("pf_avg5", avg5)
    add_ratio("pf_ppop4", ltm(op + prov_exp), avg5)
    add_ratio("pf_nim4", ltm(interest), earn_avg5)
    add_ratio("pf_prov4", ltm(prov_cost), avg5)
    add_ratio("pf_sga4", ltm(sga), avg5)
    asset4 = asset.shift(4, axis=1)
    add_ratio("bs_asset_yoy", asset - asset4, asset4)      # 총자산 증감률(YoY)
    avg_equity = (equity + lag(equity)) / 2
    add_ratio("pf_roe", ni * ann, avg_equity)

    # ---------------- 자산건전성
    tot_loan = g("SE008", "A1")
    substd = g("SE008", "A3")
    allow = g("SE008", "A6")
    overdue = g("SE019", "C1")
    add_sum("aq_loan", tot_loan)
    add_sum("aq_sub", substd)
    add_sum("aq_allow", allow)
    add_sum("aq_over", overdue)
    add_ratio("aq_overr", overdue, g("SE019", "C2"))
    add_ratio("aq_subr", substd, tot_loan)
    add_ratio("aq_cov", allow, substd)
    loan4 = tot_loan.shift(4, axis=1)
    add_ratio("aq_loan_yoy", tot_loan - loan4, loan4)       # 총여신 증감률(YoY)

    # ---------------- 차주별 원화대출금 (+ 대출금 합계 대비 비중)
    loan_sum = g("SE020", "D")
    add_sum("bw_total", loan_sum)
    bw = {
        "bw_corp": g("SE020", "A"), "bw_sme": g("SE020", "A1"), "bw_indiv": g("SE020", "A11"),
        "bw_hh": g("SE020", "B"), "bw_pub": g("SE020", "C"),
        "bw_sec": g("SE021", "A"), "bw_re": g("SE021", "A2"), "bw_guar": g("SE021", "B"),
        "bw_cred": g("SE021", "C"), "bw_etc": g("SE021", "D"),
        "bw_cons": g("SE036", "A2"), "bw_realty": g("SE036", "A6"),
    }
    for k, d in bw.items():
        add_sum(k, d)
        add_ratio(k + "_sh", d, loan_sum)
    add_ratio("bw_secx_sh", g("SE021", "A") - fill0(g("SE021", "A2")), loan_sum)   # 담보 중 부동산 외(예적금 등)
    add_ratio("bw_smex_sh", g("SE020", "A1") - fill0(g("SE020", "A11")), loan_sum)  # 중소기업대출 중 개인사업자 제외
    add_ratio("bw_large_sh", g("SE020", "A2"), loan_sum)                            # 대기업대출
    add_sum("bw_dep", g("SE021", "A1"))                                             # 예적금담보대출
    add_sum("bw_othcol", g("SE021", "A3"))                                          # 기타담보대출
    add_sum("bw_etcloan", g("SE021", "C") + fill0(g("SE021", "D")))                 # 기타대출 = 신용 + 기타
    add_sum("bw_large", g("SE020", "A2"))                                           # 대기업대출
    cons, realty = g("SE036", "A2"), g("SE036", "A6")
    add_ratio("bw_conre_sh", cons + realty, loan_sum)                                # 건설업 + 부동산업 비중(대출금 합계 대비)
    ind_total = g("SE036", "A")
    for k, code in (("ind_mfg", "A1"), ("ind_cons", "A2"), ("ind_trade", "A3"), ("ind_trans", "A4"),
                    ("ind_food", "A5"), ("ind_re", "A6"), ("ind_etc", "A7")):
        add_ratio(k + "_sh", g("SE036", code), ind_total)                           # 기업대출금 내 업종 비중

    # ---------------- 자본적정성
    rwa = g("SE016", "F")
    bis_cap = g("SE016", "E")
    add_sum("cp_rwa", rwa)
    add_sum("cp_cap", bis_cap)
    add_ratio("cp_bis", bis_cap, rwa)
    add_ratio("cp_lev", asset, equity, mult=1.0)

    # ---------------- 유동성
    add_ratio("lq_ratio", g("SE011", "A1"), g("SE011", "A2"))
    add_sum("lq_assets", g("SE011", "A1"))     # 유동성자산(억원)
    add_sum("lq_liab", g("SE011", "A2"))       # 유동성부채(억원)

    # ---------------- 회사별 / 업권 전체 시계열
    rated_cos = [c for c in companies if c in set(rated)]
    rated_label = f"신평사 유효등급 {len(rated_cos)}개사"
    series: dict[str, dict] = {c: {} for c in companies + [ALL_LABEL, rated_label]}

    def to_list(row):
        return [None if (v is None or not np.isfinite(v)) else round(float(v), 3) for v in row]

    for key, m in metrics.items():
        if m["kind"] == "sum":
            per = m["df"].reindex(companies)
            agg = per.sum(min_count=1)
            agg_r = per.loc[rated_cos].sum(min_count=1)
        else:
            num, den = m["num"].reindex(companies), m["den"].reindex(companies)
            ok = num.notna() & den.notna() & (den != 0)
            per = (num / den.where(den != 0)) * m["mult"]
            agg = num.where(ok).sum(min_count=1) / den.where(ok).sum(min_count=1) * m["mult"]
            ok_r = ok.loc[rated_cos]
            agg_r = (num.loc[rated_cos].where(ok_r).sum(min_count=1)
                     / den.loc[rated_cos].where(ok_r).sum(min_count=1) * m["mult"])
        for c in companies:
            vals = to_list(per.loc[c].to_numpy())
            if any(v is not None for v in vals):
                series[c][key] = vals
        vals = to_list(agg.to_numpy())
        if any(v is not None for v in vals):
            series[ALL_LABEL][key] = vals
        vals = to_list(agg_r.to_numpy())
        if any(v is not None for v in vals):
            series[rated_label][key] = vals

    for label, ser_d in series.items():
        ya, yb = ser_d.get("pf_yield"), ser_d.get("pf_cost")
        if ya and yb:
            ser_d["pf_spread"] = [None if (a is None or b is None) else round(a - b, 3) for a, b in zip(ya, yb)]

    asset_latest = base[cal[-1]].fillna(0)
    companies_sorted = sorted(companies, key=lambda c: -asset_latest.get(c, 0))
    return {
        "quarters": [format_ym(int(q)) for q in cal],
        "allLabel": ALL_LABEL,
        "ratedLabel": rated_label,
        "companies": [ALL_LABEL] + companies_sorted,
        "rated": [ALL_LABEL] + [c for c in companies_sorted if c in rated],
        "series": {k: v for k, v in series.items() if v},
    }


# 섹션 정의: (키, 표시명, 단위, 차트종류, 비중키 또는 None)
SECTIONS = {
    "bs": [(None, [
        ("bs_asset", "자산총계", "억원", "bar", None),
        ("bs_cash", "현금및예치금", "억원", "bar", None),
        ("bs_sec", "유가증권", "억원", "bar", None),
        ("bs_loan", "대출채권", "억원", "bar", None),
        ("bs_allow", "(대손충당금)", "억원", "bar", None),
        ("bs_other", "기타자산", "억원", "bar", None),
        ("bs_liab", "부채총계", "억원", "bar", None),
        ("bs_dep", "예수부채", "억원", "bar", None),
        ("bs_borrow", "차입부채", "억원", "bar", None),
        ("bs_oliab", "기타부채", "억원", "bar", None),
        ("bs_equity", "자본총계", "억원", "bar", None),
        ("bs_cap", "자본금", "억원", "bar", None),
        ("bs_capsur", "자본잉여금", "억원", "bar", None),
        ("bs_re", "이익잉여금(결손금)", "억원", "bar", None),
        ("bs_adj", "자본조정", "억원", "bar", None),
        ("bs_oci", "기타포괄손익누계액", "억원", "bar", None),
    ])],
    "is": [(None, [
        ("is_total", "총영업이익", "억원", "bar", None),
        ("is_int", "이자이익", "억원", "bar", None),
        ("is_fee", "수수료이익", "억원", "bar", None),
        ("is_sec", "유가증권관련이익", "억원", "bar", None),
        ("is_oth", "기타영업이익", "억원", "bar", None),
        ("is_sga", "판매비와관리비", "억원", "bar", None),
        ("is_ppop", "충당금적립전영업이익(PPOP)", "억원", "bar", None),
        ("is_prov", "대손상각비", "억원", "bar", None),
        ("is_op", "영업이익", "억원", "bar", None),
        ("is_nonop", "영업외이익", "억원", "bar", None),
        ("is_ni", "당기순이익", "억원", "bar", None),
    ])],
    # 수익성: 1열 총자산/총여신(막대+YoY), 2열 ROA/PPOP, 3열 NIM/대손비용률/판관비율 (선택 회사 vs 업권 전체 vs 유효등급 보유사)
    # 수익성: 1행 총자산/ROA/NIM, 2행 PPOP(분기·4분기 누적), 3행 대손비용률(분기·4분기 누적)+판관비율, 4행 NIM·대손비용률(4분기 누적)
    # 모든 비율 차트는 선택 회사 vs 업권 전체 vs 신평사 유효등급 26개사 비교
    "profit": [(None, [
        ("pf_c_asset", "총자산 추이 및 증감률(YoY)", "억원 / %", "dual",
         {"bar": "bs_asset", "line": "bs_asset_yoy", "bn": "총자산", "ln": "증감률(YoY)"}),
        ("pf_c_roa", "총자산이익률(ROA)", "%", "cmp3", {"k": "pf_roa"}),
        ("pf_c_nim", "순이자마진(NIM)", "%", "cmp3", {"k": "pf_nim"}),
        ("pf_c_ppop", "PPOP/총자산평잔", "%", "cmp3", {"k": "pf_ppop"}),
        ("pf_c_ppop4", "PPOP/총자산평잔 (4분기 누적)", "%", "cmp3", {"k": "pf_ppop4"}),
        ("e_pf1", "", "", "empty", None),
        ("pf_c_prov", "대손비용률", "%", "cmp3", {"k": "pf_prov"}),
        ("pf_c_prov4", "대손비용률 (4분기 누적)", "%", "cmp3", {"k": "pf_prov4"}),
        ("pf_c_sga", "판관비율", "%", "cmp3", {"k": "pf_sga"}),
        ("pf_c_yc", "운용금리·조달금리 추이", "%", "cmp3m",
         {"ks": [{"k": "pf_yield", "n": "운용금리", "c": "#2980B9"}, {"k": "pf_cost", "n": "조달금리", "c": "#E8312F"}]}),
        ("pf_c_spread", "스프레드 (운용금리 - 조달금리)", "%", "cmp3", {"k": "pf_spread"}),
        ("e_pf2", "", "", "empty", None),
        ("pf_c_nimprov4", "순이자마진(NIM)·대손비용률 (4분기 누적)", "%", "cmp3m",
         {"ks": [{"k": "pf_nim4", "n": "NIM", "c": "#2980B9"}, {"k": "pf_prov4", "n": "대손비용률", "c": "#E8312F"}]}),
    ])],
    # 자산건전성: 선택 회사(색) + 업권 전체·신평사 유효등급 26개사(회색 선) 비교
    "asset": [(None, [
        ("aq_overr", "연체율", "%", "cmp3", {"k": "aq_overr", "gray": True}),
        ("aq_subr", "고정이하여신비율", "%", "cmp3", {"k": "aq_subr", "gray": True}),
        ("aq_cov", "대손충당금/고정이하여신", "%", "cmp3", {"k": "aq_cov", "gray": True}),
    ])],
    # 특수 차트: "multi"=여러 선, "cmp"=선택 회사(실선) vs 업권 전체(점선) 추이, "dist"=기준 분기 구성 분포 비교(100% 누적 막대),
    # "empty"=빈 칸. extra에 [(시리즈키, 이름, 색), ...]
    "borrower": [(None, [
        ("mc_b_amt", "차주별 대출채권 추이", "억원", "multi",
         [("bw_corp", "기업자금대출", "#F5B301"), ("bw_hh", "가계자금대출", "#E8312F"), ("bw_pub", "공공 및 기타", "#A6A6A6")]),
        ("mc_c_amt", "담보별 대출채권 추이", "억원", "multi",
         [("bw_sec", "담보", "#2E75B6"), ("bw_re", "부동산 담보", "#E8312F"), ("bw_guar", "보증", "#A6A6A6"), ("bw_cred", "신용", "#F5B301")]),
        ("empty1", "", "", "empty", None),
        ("mc_b_sh1", "차주별 대출채권 구성비중 추이", "%", "multi",
         [("bw_corp_sh", "기업자금대출", "#111111"), ("bw_sme_sh", "중소기업대출", "#E8312F"), ("bw_indiv_sh", "개인사업자", "#F5B301"),
          ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("dist_b1", "차주별 구성 분포(상세): 선택 회사 vs 업권 전체", "%", "dist",
         [("bw_indiv_sh", "개인사업자", "#F5B301"), ("bw_smex_sh", "중소기업(개인사업자 제외)", "#E8312F"), ("bw_large_sh", "대기업", "#111111"),
          ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("cmp_b1", "차주별 구성비중(상세): 선택 회사 vs 업권 전체", "%", "cmp",
         [("bw_corp_sh", "기업자금대출", "#111111"), ("bw_sme_sh", "중소기업대출", "#E8312F"), ("bw_indiv_sh", "개인사업자", "#F5B301"),
          ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("mc_b_sh2", "차주별 대출채권 구성비중 추이(요약)", "%", "multi",
         [("bw_corp_sh", "기업자금대출", "#111111"), ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("dist_b2", "차주별 구성 분포(요약): 선택 회사 vs 업권 전체", "%", "dist",
         [("bw_corp_sh", "기업자금대출", "#111111"), ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("cmp_b", "차주별 구성비중(요약): 선택 회사 vs 업권 전체", "%", "cmp",
         [("bw_corp_sh", "기업자금대출", "#111111"), ("bw_hh_sh", "가계자금대출", "#2E75B6"), ("bw_pub_sh", "공공 및 기타", "#A6A6A6")]),
        ("mc_c_sh", "담보별 구성비 추이", "%", "multi",
         [("bw_sec_sh", "담보", "#2E75B6"), ("bw_re_sh", "부동산 담보", "#E8312F"), ("bw_guar_sh", "보증", "#A6A6A6"), ("bw_cred_sh", "신용", "#F5B301")]),
        ("dist_c", "담보별 구성 분포: 선택 회사 vs 업권 전체", "%", "dist",
         [("bw_re_sh", "부동산 담보", "#E8312F"), ("bw_secx_sh", "기타 담보", "#2E75B6"), ("bw_guar_sh", "보증", "#A6A6A6"),
          ("bw_cred_sh", "신용", "#F5B301"), ("bw_etc_sh", "기타", "#D9D9D9")]),
        ("cmp_c", "담보별 구성비: 선택 회사 vs 업권 전체", "%", "cmp",
         [("bw_sec_sh", "담보", "#2E75B6"), ("bw_re_sh", "부동산 담보", "#E8312F"), ("bw_guar_sh", "보증", "#A6A6A6"), ("bw_cred_sh", "신용", "#F5B301")]),
        ("mc_i_sh", "업종별 구성비 추이(대출금 합계 대비)", "%", "multi",
         [("bw_cons_sh", "건설업", "#2E75B6"), ("bw_realty_sh", "부동산업", "#ED7D31")]),
        ("dist_i", "업종 분포(기업대출금 대비): 선택 회사 vs 업권 전체", "%", "dist",
         [("ind_mfg_sh", "제조업", "#2E75B6"), ("ind_cons_sh", "건설업", "#9DC3E6"), ("ind_trade_sh", "도매 및 소매업", "#F5B301"),
          ("ind_trans_sh", "운수 및 창고업", "#70AD47"), ("ind_food_sh", "숙박 및 음식점업", "#ED7D31"),
          ("ind_re_sh", "부동산업", "#E8312F"), ("ind_etc_sh", "기타", "#D9D9D9")]),
        ("cmp_i", "업종별 구성비(대출금 합계 대비): 선택 회사 vs 업권 전체", "%", "cmp",
         [("bw_cons_sh", "건설업", "#2E75B6"), ("bw_realty_sh", "부동산업", "#ED7D31")]),
        ("sc_hh_cred", "가계자금대출 비중 vs 신용대출 비중", "%", "scatter",
         {"x": "bw_hh_sh", "y": "bw_cred_sh", "xl": "가계자금대출 비중 (%)", "yl": "신용대출 비중 (%)"}),
        ("sc_cred_cr", "신용대출 비중 vs 건설업+부동산업 비중", "%", "scatter",
         {"x": "bw_cred_sh", "y": "bw_conre_sh", "xl": "신용대출 비중 (%)", "yl": "건설업+부동산업 비중 (대출금 합계 대비, %)"}),
    ])],
    # 자본적정성: 선택 회사(색) + 업권 전체·신평사 유효등급 보유사(회색 선) 비교 (위험가중자산·BIS 자기자본 금액 차트는 삭제)
    # 자본적정성: BIS비율/레버리지(비교선) + 목표 BIS비율 도달 시 자본 감소 여력(금액, 총여신 대비, 고정이하여신 대비)
    # 자본적정성: 1행 BIS비율 + 자본 감소 여력(총여신 대비 / 고정이하여신 대비), 2행 레버리지배율 (모두 비교선 포함)
    "capital": [(None, [
        ("cp_bis", "BIS기준 자기자본비율", "%", "cmp3", {"k": "cp_bis", "gray": True}),
        ("cp_c_bufloan", "자본 감소 여력 / 총여신", "%", "buf", {"mode": "loan"}),
        ("cp_c_bufsub", "자본 감소 여력 / 고정이하여신", "%", "buf", {"mode": "sub"}),
        ("cp_lev", "레버리지배율", "배", "cmp3", {"k": "cp_lev", "gray": True}),
    ])],
    # 유동성: 유동성비율(비교선) + 유동자산/유동부채 추이
    "liquidity": [(None, [
        ("lq_ratio", "유동성비율", "%", "cmp3", {"k": "lq_ratio", "gray": True}),
        ("mc_lq_amt", "유동자산·유동부채 추이", "억원", "multi",
         [("lq_assets", "유동자산", "#2980B9"), ("lq_liab", "유동부채", "#E8312F")]),
    ])],
}

# 차트 바로 아래에 붙는 설명 (시리즈 키 -> 문구)
CHART_NOTES = {
    "pf_c_asset": "총자산 = 분기말 자산총계, 증감률은 4분기 전(전년 동기) 대비예요.",
    "pf_c_roa": "ROA = 당기순이익(당분기) ×4 ÷ 총자산 분기 평잔((당분기말+직전 분기말)/2). 회사를 고르면 업권 전체·신평사 유효등급 보유사 합산과 비교해요.",
    "pf_c_ppop": "PPOP/총자산평잔 = (영업이익+대손상각비)(당분기) ×4 ÷ 총자산 분기 평잔. 2016.Q1부터 가능해요.",
    "pf_c_nim": "순이자마진(NIM) = (이자수익-이자비용) ×4 ÷ 이자수익자산(현금및예치금+유가증권+대출채권+미수금+미수수익) 분기 평잔.",
    "pf_c_prov": "대손비용률 = 대손비용(대손상각비+대출채권관련손실-대손충당금환입-대출채권관련수익) ×4 ÷ 총자산 분기 평잔. 2016.Q1부터 가능해요.",
    "pf_c_sga": "판관비율 = 판매비와관리비 ×4 ÷ 총자산 분기 평잔.",
    "pf_c_ppop4": "(4분기 누적) = 최근 4개 분기 (영업이익+대손상각비) 합계 ÷ 기초~기말 5개 분기말 평균 평잔. 2016.Q4부터 가능해요.",
    "pf_c_prov4": "(4분기 누적) = 최근 4개 분기 대손비용 합계 ÷ 기초~기말 5개 분기말 평균 평잔. 2016.Q4부터 가능해요.",
    "cp_c_bufloan": "자본 감소 여력 = BIS기준 자기자본 - (목표 BIS비율 × 위험가중자산): 위험가중자산이 변하지 않고 세금 효과가 없다는 가정에서 목표 BIS비율에 도달하기까지 추가로 줄어들 수 있는 자기자본(= 필요한 추가 손실)이고, 음수면 이미 목표 미만이에요. 이 차트는 그 금액을 총여신(FISIS 여신건전성 통계)으로 나눈 값이에요. 총여신의 몇 %가 추가로 손실이 나면 목표 BIS비율에 도달하는지 보여줘요. 회사를 고르면 업권 전체·신평사 유효등급 보유사와 비교해요.",
    "cp_c_bufsub": "자본 감소 여력을 고정이하여신으로 나눈 값이에요. 고정이하여신 대비 몇 %의 손실을 흡수할 수 있는지 보여줘요(100%면 고정이하여신 전액 손실에 해당).",
    "pf_c_yc": "운용금리 = 이자수익 ×4 ÷ 이자수익자산(현금및예치금+유가증권+대출채권+미수금+미수수익) 분기 평잔, 조달금리 = 이자비용 ×4 ÷ 이자부담부채(예수부채+차입부채) 분기 평잔. 파랑: 운용금리, 빨강: 조달금리 / 실선: 선택 회사, 점선: 업권 전체, 파선: 신평사 유효등급 보유사.",
    "pf_c_spread": "스프레드 = 운용금리 - 조달금리 (순이자마진과 비슷하지만 분모가 달라요).",
    "pf_c_nimprov4": "NIM과 대손비용률을 4분기 누적 기준으로 한 차트에 그렸어요. 파랑: NIM, 빨강: 대손비용률 / 실선: 선택 회사, 점선: 업권 전체, 파선: 신평사 유효등급 보유사.",
    "is_total": "Data Package 표에서 총영업이익은 영업이익과 같은 값이라 같은 값으로 그렸어요.",
    "is_sec": "유가증권관련이익 = 유가증권관련수익 - 유가증권관련비용.",
    "is_oth": "기타영업이익 = 기타수익 - 기타비용(대손상각비 포함).",
    "aq_overr": "연체율 = 연체액 ÷ 총여신.",
    "aq_subr": "고정이하여신비율 = 고정이하여신 ÷ 총여신.",
    "aq_cov": "대손충당금/고정이하여신 = 대손충당금적립잔액 ÷ 고정이하분류여신.",
    "lq_ratio": "유동성비율 = 유동성자산 ÷ 유동성부채 (FISIS 유동성 통계). 회사를 고르면 업권 전체·신평사 유효등급 보유사와 비교해요.",
    "cp_bis": "BIS기준 자기자본비율 = BIS기준 자기자본 ÷ 위험가중자산. BIS기준 자기자본 = 기본자본(자본금+자본잉여금+이익잉여금+외부주주지분-공제항목) + 보완자본(후순위채무+재평가적립금+매도가능증권 평가이익 등+대손충당금+기타) + 경영정상화 장기차입금 - 공제항목.",
    "cp_lev": "레버리지배율 = 자산총계 ÷ 자본총계.",
}

# 섹션 전체에 해당하는 설명은 섹션 맨 아래에 붙는다
SECTION_NOTES = {
    "borrower": "구성비 = 각 항목 ÷ 대출금 합계(용도별 대출). 부동산 담보는 담보의 일부예요. 업종별 구성은 2018.Q4부터 공시돼요. "
                "맨 아래 산점도의 신용대출은 담보별 대출의 '신용'(기업·가계 신용대출 합계) 비중이에요. 업종 관련 차트는 분모가 달라요: 구성비 추이·산점도는 대출금 합계 대비, "
                "업종 분포 차트는 기업대출금 대비예요(2018.Q4부터 공시, 기업대출금 비중 × 업종 비중 = 대출금 합계 대비 비중).",
}

PROFIT_TABLE_NOTE = (
    "주1) 순이자마진(NIM) = (이자수익-이자비용)/이자수익자산(현금및예치금+유가증권+대출채권+미수금+미수수익)평잔 "
    "&nbsp; 2) 대손비용률 = 대손비용(대손상각비+대출채권관련손실-대손충당금환입-대출채권관련수익)/총자산평잔 "
    "&nbsp; 3) 판관비율 = 판매비와관리비/총자산평잔. "
    "연도(12월) 열은 최근 4개 분기 합계 ÷ 기초~기말 분기말 평균 평잔, 4분기 전·당분기 열은 해당 분기 값을 연율화(×4)한 값이에요. "
    "대손비용률·PPOP는 2016.Q1부터 가능해서 그 이전 연도는 비어 있어요.")


# 탭별 상단 표: (이름, 단위, 연도(12월) 열 키, 분기 열 키). 잔액형 항목은 두 키가 같다.
TAB_TABLES = {
    "재무상태표": {
        "title": "재무상태표 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. "
                "기타자산 = 자산총계 - 현금및예치금 - 유가증권 - 대출채권, 기타부채 = 부채총계 - 예수부채 - 차입부채예요.",
        "rows": [
            ("자산총계", "eok", "bs_asset", "bs_asset", 0, True),
            ("현금및예치금", "eok", "bs_cash", "bs_cash", 1),
            ("유가증권", "eok", "bs_sec", "bs_sec", 1),
            ("대출채권", "eok", "bs_loan", "bs_loan", 1),
            ("(대손충당금)", "eok", "bs_allow", "bs_allow", 2),
            ("기타자산", "eok", "bs_other", "bs_other", 1),
            ("부채총계", "eok", "bs_liab", "bs_liab", 0, True),
            ("예수부채", "eok", "bs_dep", "bs_dep", 1),
            ("차입부채", "eok", "bs_borrow", "bs_borrow", 1),
            ("기타부채", "eok", "bs_oliab", "bs_oliab", 1),
            ("자본총계", "eok", "bs_equity", "bs_equity", 0, True),
            ("자본금", "eok", "bs_cap", "bs_cap", 1),
            ("자본잉여금", "eok", "bs_capsur", "bs_capsur", 1),
            ("이익잉여금(결손금)", "eok", "bs_re", "bs_re", 1),
            ("자본조정", "eok", "bs_adj", "bs_adj", 1),
            ("기타포괄손익누계액", "eok", "bs_oci", "bs_oci", 1),
        ],
    },
    "손익계산서": {
        "title": "손익계산서 (단위: 억원)",
        "note": "연도(12월) 열은 해당 연도 4개 분기 합계, 4분기 전·당분기 열은 해당 분기 금액이에요. "
                "총영업이익은 Data Package 표에서 영업이익과 같은 값이에요. 유가증권관련이익 = 유가증권관련수익 - 유가증권관련비용, "
                "기타영업이익 = 기타수익 - 기타비용(대손상각비 포함), 충당금적립전영업이익(PPOP) = 영업이익 + 대손상각비예요.",
        "rows": [
            ("총영업이익", "eok", "is_total_ltm", "is_total", 0, True),
            ("이자이익", "eok", "is_int_ltm", "is_int", 1),
            ("수수료이익", "eok", "is_fee_ltm", "is_fee", 1),
            ("유가증권관련이익", "eok", "is_sec_ltm", "is_sec", 1),
            ("기타영업이익", "eok", "is_oth_ltm", "is_oth", 1),
            ("판매비와관리비", "eok", "is_sga_ltm", "is_sga", 0),
            ("충당금적립전영업이익(PPOP)", "eok", "is_ppop_ltm", "is_ppop", 0),
            ("대손상각비", "eok", "is_prov_ltm", "is_prov", 0),
            ("영업이익", "eok", "is_op_ltm", "is_op", 0, True),
            ("영업외이익", "eok", "is_nonop_ltm", "is_nonop", 0),
            ("당기순이익", "eok", "is_ni_ltm", "is_ni", 0, True),
        ],
    },
    "수익성": {
        "title": "수익성 (단위: %, 총자산 평잔: 억원)",
        "note": PROFIT_TABLE_NOTE,
        "rows": [
            ("총자산 평잔", "eok", "pf_avg5", "pf_avg"),
            ("총자산이익률(ROA)", "pct", "pf_roa4", "pf_roa"),
            ("PPOP/총자산평잔", "pct", "pf_ppop4", "pf_ppop"),
            ("순이자마진(NIM)", "pct", "pf_nim4", "pf_nim"),
            ("대손비용률", "pct", "pf_prov4", "pf_prov"),
            ("판관비율", "pct", "pf_sga4", "pf_sga"),
        ],
    },
    "자산건전성": {
        "title": "자산건전성 (단위: 억원, %)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. "
                "연체율 = 연체액 ÷ 총여신, 고정이하여신비율 = 고정이하여신 ÷ 총여신, 대손충당금/고정이하여신 = 대손충당금적립잔액 ÷ 고정이하분류여신.",
        "rows": [
            ("총여신", "eok", "aq_loan", "aq_loan"),
            ("고정이하여신", "eok", "aq_sub", "aq_sub"),
            ("대손충당금", "eok", "aq_allow", "aq_allow"),
            ("연체액", "eok", "aq_over", "aq_over"),
            ("연체율", "pct", "aq_overr", "aq_overr"),
            ("고정이하여신비율", "pct", "aq_subr", "aq_subr"),
            ("대손충당금/고정이하여신", "pct", "aq_cov", "aq_cov"),
        ],
    },
    "유동성": {
        "title": "유동성 (단위: 억원, %)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. 유동성비율 = 유동성자산 ÷ 유동성부채 (FISIS 유동성 통계).",
        "rows": [
            ("유동자산", "eok", "lq_assets", "lq_assets"),
            ("유동부채", "eok", "lq_liab", "lq_liab"),
            ("유동성비율", "pct", "lq_ratio", "lq_ratio"),
        ],
    },
    "자본적정성": {
        "title": "자본적정성 (단위: 억원, %, 배)",
        "note": "연도(12월) 열은 해당 연도 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. "
                "BIS기준 자기자본비율 = BIS기준 자기자본 ÷ 위험가중자산, 레버리지배율 = 자산총계 ÷ 자본총계.",
        "rows": [
            ("위험가중자산", "eok", "cp_rwa", "cp_rwa"),
            ("BIS기준 자기자본", "eok", "cp_cap", "cp_cap"),
            ("BIS기준 자기자본비율", "pct", "cp_bis", "cp_bis"),
            ("레버리지배율", "x", "cp_lev", "cp_lev"),
            ("목표 BIS비율 필요 자기자본", "eok", "calc:need", "calc:need"),
            ("자본 감소 여력", "eok", "calc:buf", "calc:buf"),
            ("감소 여력 / 총여신", "pct", "calc:loan", "calc:loan"),
            ("감소 여력 / 고정이하여신", "pct", "calc:sub", "calc:sub"),
        ],
    },
}


def _table_html(t: dict) -> str:
    rows = []
    for r in t["rows"]:
        n, u, fy, q = r[:4]
        rows.append({"n": n, "u": u, "fy": fy, "q": q, "i": r[4] if len(r) > 4 else 0, "b": bool(r[5]) if len(r) > 5 else False})
    return (f'<h4>{t["title"]}</h4>'
            f"<div class=\"kis-table-wrap\"><table class=\"kis-table\" data-rows='{json.dumps(rows, ensure_ascii=False)}'>"
            '<thead></thead><tbody></tbody></table></div>'
            f'<p class="caption">{t["note"]}</p>')


def render_kis_table(tab_label: str) -> str:
    """탭 맨 위 표 (내용은 JS가 선택 회사에 맞춰 채움)."""
    t = TAB_TABLES.get(tab_label)
    return _table_html(t) if t else ""


# 섹션 제목 바로 아래에 붙는 표 (차주별 원화대출금)
SECTION_TABLES = {
    "borrower": [
        {
            "title": "사업포트폴리오 구성 (단위: 억원, %)",
            "note": "신용대출은 FISIS 담보별 대출의 '신용'(기업·가계 신용대출 합계)이고, 기타대출 = 신용대출 + 기타예요. "
                    "연도(12월) 열은 12월 말, 4분기 전·당분기 열은 해당 분기 말 값이에요. 개인신용대출 비중은 FISIS에 없어서 제외했어요.",
            "rows": [
                ("담보대출", "eok", "bw_sec", "bw_sec"),
                ("예적금담보대출", "eok", "bw_dep", "bw_dep", 1),
                ("부동산담보대출", "eok", "bw_re", "bw_re", 1),
                ("기타담보대출", "eok", "bw_othcol", "bw_othcol", 1),
                ("보증부대출", "eok", "bw_guar", "bw_guar"),
                ("기타대출", "eok", "bw_etcloan", "bw_etcloan"),
                ("신용대출", "eok", "bw_cred", "bw_cred", 1),
                ("총대출금", "eok", "bw_total", "bw_total", 0, True),
                ("신용대출비중 (%)", "pct", "bw_cred_sh", "bw_cred_sh"),
            ],
        },
        {
            "title": "대출 운용처별 대출금 현황 (단위: 억원)",
            "note": "FISIS 용도별 대출 기준이에요. 개인 = 가계자금대출, 기타 = 공공 및 기타자금대출이고, 개인사업자는 중소기업의 일부예요.",
            "rows": [
                ("개인", "eok", "bw_hh", "bw_hh"),
                ("중소기업", "eok", "bw_sme", "bw_sme"),
                ("개인사업자", "eok", "bw_indiv", "bw_indiv", 1),
                ("대기업", "eok", "bw_large", "bw_large"),
                ("기타", "eok", "bw_pub", "bw_pub"),
                ("합계", "eok", "bw_total", "bw_total", 0, True),
            ],
        },
    ],
}


def render_kis_controls(show_period: bool = True) -> str:
    presets = PERIOD_PRESETS
    btns = "".join(
        f'<button data-preset="{p}" onclick="{"kisCustomToggle" if p == "설정" else "kisPreset"}'
        f'({"this" if p == "설정" else f"\'{p}\',this"})">{p}</button>'
        for p in presets
    )
    return (
        '<div class="kis-controls">'
        '<div class="control-row"><label>회사(검색 가능) '
        f'<input type="text" class="kis-company" value="{ALL_LABEL}" list="kisCompanyList" autocomplete="off" '
        'onfocus="kisCompanyFocus(this)" onblur="kisCompanyBlur(this)" oninput="kisCompanyInput(this)"></label></div>'
        + (f'<div class="period-bar"><span class="period-label">기간</span>{btns}</div>' if show_period else '') +
        '<div class="custom-range kis-custom">'
        '<input type="text" class="kis-start" placeholder="2020.Q1" style="width:90px;"> ~ '
        '<input type="text" class="kis-end" placeholder="2026.Q2" style="width:90px;"> '
        '<button onclick="kisCustomApply(this)">적용</button></div>'
        '</div>'
    )


def render_kis_parts(tab_label: str) -> tuple[str, str]:
    """(상단: 회사/기간 선택줄 + 표, 하단: 차트 영역). 기존 탭 내용 위에 표를 두고 싶을 때 둘을 나눠서 쓴다."""
    sections = TAB_SECTIONS.get(tab_label)
    if not sections:
        return "", ""
    parts = [render_kis_controls()]
    if tab_label == "자본적정성":
        parts.append(
            '<div class="control-row" style="margin-top:8px;"><label>목표 BIS비율(%) '
            '<input type="number" class="kis-target" value="8" step="0.5" min="0" max="30" '
            'oninput="kisSetTarget(this)" style="width:90px;min-width:90px;"></label>'
            '<span class="caption" style="align-self:center;">표와 아래 "자본 감소 여력" 차트가 이 비율을 기준으로 계산돼요(기본 8%).</span></div>')
    parts.append(render_kis_table(tab_label))
    head_parts = parts   # 선택줄 + (목표 입력) + 표
    parts = []

    def cell(key, name, unit, kind, extra):
        if kind == "empty":
            return '<div class="cell"></div>'
        attrs = ""
        if kind in ("scatter", "dual", "cmp3", "cmp3m", "buf"):
            attrs = f" data-{kind}='{json.dumps(extra, ensure_ascii=False)}'"
            extra = ""
        elif kind in ("multi", "cmp", "dist"):
            spec = [{"k": k, "n": n, "c": c} for k, n, c in extra]
            attrs = f" data-{kind}='{json.dumps(spec, ensure_ascii=False)}'"
            extra = ""
        note = CHART_NOTES.get(key) or ""
        note_html = f'<p class="caption kis-note">{note}</p>' if note else ""
        return (
            f'<div class="cell"><div class="kis-title">{name} <span>({unit})</span></div>'
            f'<div id="kis-{key}" class="plotly-chart kis-chart" data-key="{key}" data-type="{kind}" '
            f'data-name="{name}" data-unit="{unit}" data-share="{extra or ""}"{attrs}></div>{note_html}</div>'
        )

    for sec in sections:
        parts.append(f'<h4>{SECTION_TITLES[sec]}</h4>')
        for tbl in SECTION_TABLES.get(sec, []):
            parts.append(_table_html(tbl))
        for group_title, items in SECTIONS[sec]:
            if group_title:
                parts.append(f'<h5 style="margin:18px 0 4px;color:var(--muted);">{group_title}</h5>')
            cells = "".join(cell(*it) for it in items)
            cols = TAB_COLUMNS.get(tab_label, DEFAULT_COLUMNS)
            parts.append(f'<div class="grid" style="grid-template-columns:repeat({cols},1fr);">{cells}</div>')
        if sec in SECTION_NOTES:
            parts.append(f'<p class="caption">{SECTION_NOTES[sec]}</p>')
    return "".join(head_parts), "".join(parts)


def render_kis_block(tab_label: str) -> str:
    head, body = render_kis_parts(tab_label)
    return head + body


def render_kis_data_script(payload: dict) -> str:
    return ('<datalist class="kis-datalist" id="kisCompanyList"></datalist>'
            '<script type="application/json" class="kis-data" id="kis-data">'
            f'{json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}</script>')
