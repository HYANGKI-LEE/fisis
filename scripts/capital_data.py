"""캐피탈사 페이지용 데이터: FISIS final_df(리스사+할부금융사+신기술금융사 합산본)에서 회사 x 항목 x 분기 시계열을 만든다.

항목 구성은 신평사(한신평 Data package / 한기평 Data Sheet / NICE NDB) 할부리스 자료의 합집합을 따르되, 숫자는 전부 FISIS(업무보고서)에서 계산한다.
금액은 억원. 손익은 FISIS가 주는 당분기 값(요약손익계산서 08.03월 이후 통계표의 첫 행)을 그대로 쓰고, 누계·4분기 합계는 여기서 만든다.
  * 2011.Q1부터 시작: FISIS 요약손익계산서는 2008.03~2010.12가 구 K-GAAP 항목(영업수익/영업비용)이라 대손비용·세부 수익이 비어 이어 붙이지 않았다.
  * 신평사 자료 대상 34개사만 쓴다(FISIS 합산본에는 신기술금융사 등 200개 가까운 회사가 섞여 있다). '캐피탈사 전체'는 이 34개사 합산.
정의 메모(2026.06 3사 자료와 대조):
  * 영업자산 = 대출채권 + 카드자산 + 할부금융자산 + 리스자산 + 신기술금융자산 (한기평/한신평 동일)
  * 운용수익 = (이자+카드+할부금융+리스+신기술금융 수익) - (카드+리스+신기술금융 비용) (한신평), 이자마진 = 운용수익 - 이자비용
  * 충전영업이익 = 수익합계 - 비용합계 + 대손비용, 영업이익 = 수익합계 - 비용합계
  * 대손비용 = 대손상각비(대출채권관련비용+기타비용) - 대손충당금환입
  * 단기차입부채 = 콜머니+단기차입금+단기사채, 단기성차입부채 = 단기차입부채 + 유동성장기차입금 + 유동성사채 (한기평)
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR))

from dashboard.format import format_ym  # noqa: E402
from dashboard.loader import latest_final_df_path  # noqa: E402

SECTOR = "캐피탈사"
START_YM = 201103
ALL_LABEL = "캐피탈사 전체"
# (표시명, FISIS 금융회사코드) - 3사 자료에 개별 시트가 있는 회사 합집합 (농심캐피탈은 FISIS 통계가 없어 제외)
CO_LIST = [
    ("현대캐피탈", 10271), ("KB캐피탈", 10250), ("하나캐피탈", 10268), ("현대커머셜", 11766), ("산은캐피탈", 10235),
    ("우리금융캐피탈", 10255), ("신한캐피탈", 10238), ("JB우리캐피탈", 10267), ("메리츠캐피탈", 13202), ("NH농협캐피탈", 11797),
    ("BNK캐피탈", 12452), ("BMW파이낸셜", 10928), ("롯데캐피탈", 10259), ("한국투자캐피탈", 13706), ("아이엠캐피탈", 12303),
    ("한국캐피탈", 10245), ("애큐온캐피탈", 11735), ("MG캐피탈", 11375), ("벤츠파이낸셜", 11231), ("오케이캐피탈", 10240),
    ("폭스바겐파이낸셜", 12621), ("RCI파이낸셜", 11575), ("DB캐피탈", 10257), ("한국자산캐피탈", 13223), ("케이카캐피탈", 16695),
    ("롯데오토리스", 13220), ("무림캐피탈", 12250), ("도이치파이낸셜", 13411), ("웰컴캐피탈", 14043), ("에이캐피탈", 11923),
    ("KG캐피탈", 13982), ("IBK캐피탈", 10741), ("미래에셋캐피탈", 10275), ("키움캐피탈", 16436),
]
# 회사별 비교선 차트에 그리는 회사 = 총자산 상위 15개사
RATED = ["현대캐피탈", "KB캐피탈", "하나캐피탈", "현대커머셜", "산은캐피탈", "우리금융캐피탈", "신한캐피탈", "JB우리캐피탈", "메리츠캐피탈",
         "NH농협캐피탈", "BNK캐피탈", "BMW파이낸셜", "롯데캐피탈", "한국투자캐피탈", "아이엠캐피탈"]


def _calendar(first: str, last: str) -> list[str]:
    cal, y, m = [], int(first) // 100, int(first) % 100
    while y * 100 + m <= int(last):
        cal.append(f"{y * 100 + m:06d}")
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return cal


class CapitalData:
    def __init__(self):
        path = latest_final_df_path(SECTOR)
        if path is None:
            raise RuntimeError("캐피탈사 final_df가 없어요")
        df = pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)
        self.qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and int(c) >= START_YM]
        df["금융회사코드"] = pd.to_numeric(df["금융회사코드"], errors="coerce")
        df = df[df["금융회사코드"].isin({c for _, c in CO_LIST})].copy()
        # 회사별 유형(FISIS 금융구분: 리스사/할부금융사/신기술금융사) - 34개사 모두 한 유형에만 속함
        code_name = {c: n for n, c in CO_LIST}
        self.type_of = {code_name[c]: str(t) for c, t in df.groupby("금융회사코드")["금융구분"].first().items()}
        df[self.qcols] = df[self.qcols].apply(pd.to_numeric, errors="coerce")
        df["코드"] = df["코드"].astype(str)
        # 통계표코드 앞 2글자(SK/ST/SN)는 업종 구분이라 떼고 뒤 3글자로 묶는다 (예: SK118/ST118/SN118 -> 118)
        self.tables = {t: d for t, d in df.groupby(df["통계표코드"].astype(str).str[2:])}
        self.cal = _calendar(self.qcols[0], self.qcols[-1])
        self.cal_i = np.array([int(c) for c in self.cal])
        self.names = [n for n, _ in CO_LIST]
        self.code_of = {c: n for n, c in CO_LIST}
        self._cache: dict = {}
        self.metrics: dict[str, dict] = {}
        self._build()

    # ---- FISIS 행렬
    def g(self, table, code, scale=1e8):
        key = (table, code)
        if key not in self._cache:
            t = self.tables.get(table)
            if t is not None:
                t = t[t["코드"] == code]
            if t is None or t.empty:
                m = pd.DataFrame(np.nan, index=self.names, columns=self.cal)
            else:
                m = t.groupby("금융회사코드")[self.qcols].first().rename(index=self.code_of).reindex(index=self.names, columns=self.cal)
            self._cache[key] = m.astype(float)
        return self._cache[key] / scale

    def _sum(self, table, codes):
        """여러 코드 합 (전부 비어 있으면 NaN)."""
        parts = [self.g(table, c) for c in codes]
        out = parts[0].fillna(0)
        has = parts[0].notna()
        for p in parts[1:]:
            out = out + p.fillna(0)
            has = has | p.notna()
        return out.where(has)

    def _ytd(self, flow):
        v = flow.to_numpy()
        out = np.full(v.shape, np.nan)
        for j, t in enumerate(self.cal_i):
            if t % 100 == 3:
                out[:, j] = v[:, j]
            elif j > 0:
                out[:, j] = out[:, j - 1] + v[:, j]
        return pd.DataFrame(out, index=flow.index, columns=flow.columns)

    def _ltm(self, flow):
        f = flow.to_numpy()
        out = np.full(f.shape, np.nan)
        for j in range(3, f.shape[1]):
            w = f[:, j - 3:j + 1]
            ok = ~np.isnan(w).any(axis=1)
            out[ok, j] = w[ok].sum(axis=1)
        return pd.DataFrame(out, index=flow.index, columns=flow.columns)

    def _months(self):
        mo = np.array([(t % 100) for t in self.cal_i], dtype=float)
        return pd.DataFrame(np.tile(mo, (len(self.names), 1)), index=self.names, columns=self.cal)

    def _prev_fye(self, x):
        v = x.to_numpy()
        out = np.full(v.shape, np.nan)
        for j, t in enumerate(self.cal_i):
            src = j - (t % 100) // 3
            if src >= 0:
                out[:, j] = v[:, src]
        return pd.DataFrame(out, index=x.index, columns=x.columns)

    def _build(self):
        g, M, S = self.g, self.metrics, self._sum
        f0 = lambda x: x.fillna(0)

        def add_sum(key, d):
            M[key] = {"kind": "sum", "df": d}

        def add_ratio(key, num, den, mult=100.0):
            M[key] = {"kind": "ratio", "num": num, "den": den, "mult": mult}

        def add_share(key, d):
            M[key] = {"kind": "share", "df": d.div(d.sum(axis=0, min_count=1), axis=1) * 100}

        # ================= 재무상태표 (SK103/104)
        a = lambda c: g("103", c)
        asset = a("A"); cash = a("A1"); sec = a("A2"); loan = a("A3"); card = a("A4"); inst = a("A5"); lease = a("A6")
        newt = a("A7"); fixed = a("A8"); other = a("A9")
        oper = f0(loan) + f0(card) + f0(inst) + f0(lease) + f0(newt)
        oper = oper.where(asset.notna())
        liab = g("104", "A1"); borrow = g("104", "A11"); oth_l = g("104", "A12"); equity = g("104", "A2")
        capital = g("104", "A21"); capsur = g("104", "A22"); earn = g("104", "A23"); capadj = g("104", "A24"); oci = g("104", "A25")
        for k, v in (("bs_asset", asset), ("bs_cash", cash), ("bs_sec", sec), ("bs_loan", loan), ("bs_card", card), ("bs_inst", inst),
                     ("bs_lease", lease), ("bs_newt", newt), ("bs_fixed", fixed), ("bs_other", other), ("bs_oper", oper),
                     ("bs_liab", liab), ("bs_borrow", borrow), ("bs_oth_l", oth_l), ("bs_equity", equity), ("bs_capital", capital),
                     ("bs_capsur", capsur), ("bs_earn", earn), ("bs_capadj", capadj), ("bs_oci", oci)):
            add_sum(k, v)
        for k, v in (("loan", loan), ("inst", inst), ("lease", lease), ("sec", sec), ("cash", cash), ("card", card), ("newt", newt)):
            add_ratio(f"mix_{k}", v, asset)
        add_ratio("mix_oper", oper, asset)

        # 자산 세부 (SK021/108/109)
        lease_op, lease_fin, lease_rent = g("109", "A2"), g("109", "A3"), g("109", "A6")
        for k, v in (("lease_op", lease_op), ("lease_fin", lease_fin), ("lease_rent", lease_rent), ("lease_cancel", g("109", "A4")),
                     ("inst_auto", g("108", "A21")), ("inst_other", f0(g("108", "A2")) - f0(g("108", "A21"))),
                     ("loan_house", g("021", "H3")), ("loan_short", g("021", "H1")), ("loan_long", g("021", "H2")),
                     ("loan_gross", g("021", "H")), ("loan_fact", f0(g("021", "F")) + f0(g("021", "G")))):
            add_sum(k, v)
        lease_gross = f0(lease_op) + f0(lease_fin) + f0(lease_rent) + f0(g("109", "A4")) + f0(g("109", "A5"))
        add_ratio("lease_oprate", lease_op + f0(lease_rent), lease_gross.where(lease_gross > 0))
        add_ratio("loan_houser", g("021", "H3"), g("021", "H"))

        # 차입부채 구성 (SK023)
        b_call, b_short, b_cur, b_long = g("023", "B1"), g("023", "B2"), g("023", "B3"), g("023", "B4")
        s_short, s_cur, s_long, s_conv = g("023", "C1"), g("023", "C2"), g("023", "C3"), g("023", "C4")
        short_b = f0(b_call) + f0(b_short) + f0(s_short)
        curr_b = f0(b_cur) + f0(s_cur)
        short_term = (short_b + curr_b)
        total_b = g("023", "A")
        has23 = total_b.notna()
        for k, v in (("bo_total", total_b), ("bo_loan", g("023", "B")), ("bo_bond", g("023", "C")), ("bo_short", short_b.where(has23)),
                     ("bo_cur", curr_b.where(has23)), ("bo_long", (f0(b_long) + f0(s_long) + f0(s_conv)).where(has23)),
                     ("bo_shortterm", short_term.where(has23))):
            add_sum(k, v)
        add_ratio("bo_bondr", g("023", "C"), total_b)
        add_ratio("bo_shortr", short_b.where(has23), total_b)           # 단기차입의존도
        add_ratio("bo_shorttr", short_term.where(has23), total_b)       # 단기성차입부채비율

        # ================= 손익 (SK118, 당분기 값)
        q = lambda c: g("118", c)
        rev = S("118", ["A", "B"])
        cost = S("118", ["C", "D"])
        i_rev, c_rev, h_rev, l_rev, n_rev = q("B1"), q("B2"), q("B3"), q("B4"), q("B5")
        i_cost, c_cost, l_cost, n_cost, sga, h_cost = q("D1"), q("D2"), q("D3"), q("D4"), q("D5"), q("D7")
        credit = (S("118", ["D91", "D67"]) - S("118", ["B67", "B6B", "B81"]).fillna(0))
        oper_inc = f0(i_rev) + f0(c_rev) + f0(h_rev) + f0(l_rev) + f0(n_rev) - f0(c_cost) - f0(l_cost) - f0(n_cost)
        oper_inc = oper_inc.where(rev.notna())
        margin = oper_inc - f0(i_cost)
        pre_op = rev - cost + f0(credit)          # 충전영업이익
        op = rev - cost                           # 영업이익 (대손비용 차감 후)
        IS_q = {
            "rev": rev, "i_rev": i_rev, "h_rev": h_rev, "l_rev": l_rev, "n_rev": n_rev, "c_rev": c_rev,
            "o_rev": rev - f0(i_rev) - f0(c_rev) - f0(h_rev) - f0(l_rev) - f0(n_rev),
            "cost": cost, "i_cost": i_cost, "l_cost": l_cost, "n_cost": n_cost, "sga": sga, "credit": credit,
            "o_cost": cost - f0(i_cost) - f0(c_cost) - f0(l_cost) - f0(n_cost) - f0(sga) - f0(credit) - f0(h_cost),
            "opinc": oper_inc, "margin": margin, "preop": pre_op, "op": op,
            "pretax": q("H"), "tax": q("I"), "ni": q("J"), "bdres": q("K"),
        }
        IS_y = {k: self._ytd(v) for k, v in IS_q.items()}
        self.IS_y, self.IS_q = IS_y, IS_q
        for k in IS_q:
            add_sum(f"is_{k}", IS_q[k])
            add_sum(f"is_{k}_ltm", self._ltm(IS_q[k]))
            add_sum(f"is_{k}_ytd", IS_y[k])

        # ================= 성장성·시장지위
        pf_a = self._prev_fye(asset)
        add_ratio("gr_asset", asset - pf_a, pf_a)
        a_ly = asset.shift(4, axis=1)
        add_ratio("gr_asset_y", asset - a_ly, a_ly)
        pf_o = self._prev_fye(oper)
        add_ratio("gr_oper", oper - pf_o, pf_o)
        for k, v in (("oper", oper), ("loan", loan), ("inst", inst), ("lease", lease), ("newt", newt)):   # 영업자산별 전년 동기 대비
            v_ly = v.shift(4, axis=1)
            add_ratio(f"gry_{k}", v - v_ly, v_ly.where(v_ly > 0))
        add_share("ms_asset", asset)
        add_share("ms_oper", oper)
        add_share("ms_inst", inst)
        add_share("ms_lease", lease)
        add_share("ms_loan", loan)

        # ================= 수익성
        months = self._months()
        ann = 12.0 / months
        avg_a = (asset + pf_a) / 2
        avg_e = (equity + self._prev_fye(equity)) / 2
        avg_b = (borrow + self._prev_fye(borrow)) / 2
        add_ratio("pf_roa", IS_y["ni"] * ann, avg_a)
        add_ratio("pf_roe", IS_y["ni"] * ann, avg_e)
        add_ratio("pf_roa_pre", IS_y["pretax"] * ann, avg_a)
        add_ratio("pf_margin", IS_y["margin"] * ann, avg_a)         # 이자마진율
        add_ratio("pf_yield", IS_y["opinc"] * ann, avg_a)           # 운용수익률
        add_ratio("pf_fund", IS_y["i_cost"] * ann, avg_b)           # 조달비용률 (차입부채 평잔 대비)
        add_ratio("pf_preop", IS_y["preop"] * ann, avg_a)           # 충전영업이익률
        add_ratio("pf_credit", IS_y["credit"] * ann, avg_a)         # 대손부담률
        add_ratio("pf_sga", IS_y["sga"] * ann, avg_a)               # 판관비부담률
        add_ratio("pf_opr", IS_y["op"] * ann, avg_a)                # 영업이익률
        add_ratio("pf_cir", IS_y["cost"], IS_y["rev"])              # 수지비율(비용/수익)
        avg_q = (asset + asset.shift(1, axis=1)) / 2
        avg_eq_q = (equity + equity.shift(1, axis=1)) / 2
        add_ratio("pf_roa_q", IS_q["ni"] * 4, avg_q)
        add_ratio("pf_roe_q", IS_q["ni"] * 4, avg_eq_q)
        asset5 = asset.T.rolling(5, min_periods=5).mean().T
        add_ratio("pf_roa_4", self._ltm(IS_q["ni"]), asset5)
        add_ratio("pf_roe_4", self._ltm(IS_q["ni"]), equity.T.rolling(5, min_periods=5).mean().T)

        # ================= 자산건전성 (SK008 / SK117)
        h = lambda c: g("008", c)
        add_sum("aq_total", h("A")); add_sum("aq_sub", h("A4")); add_sum("aq_fix", h("A1")); add_sum("aq_dbt", h("A2")); add_sum("aq_loss", h("A3"))
        add_sum("aq_req", h("B")); add_sum("aq_allow", h("C"))
        add_ratio("aq_subr", h("A4"), h("A"))
        add_ratio("aq_cov", h("C"), h("A4"))                 # 대손충당금/고정이하여신
        add_ratio("aq_cov_req", h("C"), h("B"))              # 요적립액 대비
        add_ratio("aq_cov_tot", h("C"), h("A"))              # 총채권 대비
        d = lambda c: g("117", c)
        add_sum("aq_del_base", d("A")); add_sum("aq_del", d("A5"))
        add_sum("aq_del3", f0(d("A3")) + f0(d("A4")))
        add_sum("aq_del_lt1", d("A1")); add_sum("aq_del_13", d("A2")); add_sum("aq_del_36", d("A3")); add_sum("aq_del_6", d("A4"))
        add_ratio("aq_delr", d("A5"), d("A"))
        add_ratio("aq_del3r", (f0(d("A3")) + f0(d("A4"))).where(d("A").notna()), d("A"))
        add_ratio("aq_delcov", h("C"), d("A5"))              # 충당금/연체채권(1개월이상)
        add_ratio("aq_credit_cost", IS_y["credit"] * ann, h("A"))   # 대손비용/건전성분류 채권 (연환산)

        # ================= 자본적정성 (SK007)
        c7 = lambda c: g("007", c)
        add_sum("cp_adjcap", c7("A1")); add_sum("cp_adjasset", c7("A2"))
        add_ratio("cp_adjr", c7("A1"), c7("A2"))              # 조정자기자본비율
        add_ratio("cp_simple", c7("B1"), c7("B2"))            # 단순자기자본비율
        add_ratio("cp_lev", asset, equity, mult=1.0)          # 총자산/자기자본 (배)
        add_ratio("cp_eqr", equity, asset)
        add_ratio("cp_borrow_eq", borrow, equity, mult=1.0)   # 차입부채/자기자본 (배)

        # ================= 유동성 (SK010)
        l10 = lambda c: g("010", c)
        add_sum("lq_assets", l10("A1")); add_sum("lq_liab", l10("A2"))
        add_ratio("lq_ratio", l10("A1"), l10("A2"))            # 원화 유동성비율
        add_sum("lq_instant_a", l10("C1")); add_sum("lq_instant_l", l10("C2"))
        add_ratio("lq_instant", l10("C1"), l10("C2"))          # 즉시가용유동성비율
        add_sum("lq_short_bal", l10("D1")); add_sum("lq_fund_bal", l10("D2"))
        add_ratio("lq_shortr", l10("D1"), l10("D2"))           # 단기조달비중

    # ---- 회사 / 합산 시계열
    def value(self, key):
        m = self.metrics[key]
        if m["kind"] in ("sum", "share"):
            return m["df"]
        # 회사별 비율은 분모(자기자본 등)가 0 이하면 의미가 없어서 비운다 (전체 합산에는 그대로 포함)
        return m["num"] / m["den"].where(m["den"] > 0) * m["mult"]

    def payload(self) -> dict:
        names = self.names
        series: dict[str, dict] = {c: {} for c in names + [ALL_LABEL]}

        def to_list(row):
            return [None if (v is None or not np.isfinite(v)) else round(float(v), 3) for v in row]

        for key, m in self.metrics.items():
            per = self.value(key).reindex(names)
            if m["kind"] == "sum":
                agg = per.sum(min_count=1)
            elif m["kind"] == "ratio":
                num, den = m["num"].reindex(names), m["den"].reindex(names)
                ok = num.notna() & den.notna() & (den != 0)
                agg = num.where(ok).sum(min_count=1) / den.where(ok).sum(min_count=1) * m["mult"]
            else:
                agg = None
            for c in names:
                vals = to_list(per.loc[c].to_numpy())
                if any(v is not None for v in vals):
                    series[c][key] = vals
            if agg is not None:
                vals = to_list(agg.to_numpy())
                if any(v is not None for v in vals):
                    series[ALL_LABEL][key] = vals

        asset_latest = self.metrics["bs_asset"]["df"][self.cal[-1]].fillna(0)
        companies_sorted = sorted([n for n in names if asset_latest.get(n, 0) > 0], key=lambda c: -asset_latest.get(c, 0))
        return {
            "quarters": [format_ym(int(q)) for q in self.cal],
            "allLabel": ALL_LABEL,
            "groups": [],
            "ratedLabel": "",
            "companies": [ALL_LABEL] + companies_sorted,
            "rated": [ALL_LABEL] + companies_sorted,
            "allco": [c for c in companies_sorted if c in RATED],
            "series": {k: v for k, v in series.items() if v},
        }


LIST_KEYS = ("bs_asset", "bs_equity", "pf_roa", "cp_adjr", "aq_subr", "aq_delr", "ms_asset")


def build_list_rows():
    """FISIS 캐피탈사별 총자산·자기자본·ROA·조정자기자본비율·고정이하여신비율 (전체 리스트 탭용)."""
    cd = CapitalData()
    last = cd.cal[-1]
    cols = {k: cd.value(k)[last] for k in LIST_KEYS}
    pick = lambda x: None if x is None or not np.isfinite(x) else float(x)
    rows = [{"name": n, "type": cd.type_of.get(n, ""), **{k: pick(cols[k].get(n)) for k in LIST_KEYS}} for n in cd.names if pick(cols["bs_asset"].get(n))]
    return rows, format_ym(int(last))


def build_capital_payload() -> dict | None:
    if latest_final_df_path(SECTOR) is None:
        return None
    return CapitalData().payload()


if __name__ == "__main__":
    p = build_capital_payload()
    print(len(p["quarters"]), p["quarters"][0], p["quarters"][-1], len(p["series"]), p["companies"])
