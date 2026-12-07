"""생명보험 페이지용 데이터: FISIS final_df에서 회사 x 항목 x 분기 시계열을 만든다.

항목 구성은 신평사(한신평 Data package / 한기평 Data Sheet / NICE NDB) 생명보험 자료의 합집합을 따르되, 숫자는 전부 FISIS(업무보고서)에서 계산한다.
금액은 억원, 손익·보험료는 당분기(누계를 같은 해 직전 분기 누계와 차분).
  * 2014.Q1부터 시작: 생보사는 2013년까지 3월 결산이라 누계 기준이 달라 이어 붙일 수 없다.
  * 2022년까지는 IFRS4/RBC 통계표(SH003·004·136·018·017·016), 2023년부터 IFRS17/K-ICS 통계표(SH150·151·155·156·166·161·160).
정의 메모(2026.06 3사 자료와 대조):
  * 보험수익 = 보험수익 + 재보험수익, 보험비용 = 보험서비스비용 + 재보험서비스비용 + 기타사업비용 (2022까지는 보험영업수익/비용)
  * 안전자산 = 현금및예치금 + 국공채 + 특수채 + 금융채 + 보험약관대출(2022까지만 자산에 있음)
  * 위험자산 = 수익증권(관계·종속기업투자 '기타' 포함) + 기타유가증권 + 신용대출 + 기타대출
  * CSM/보험부채 = CSM / (보험계약부채 잔여보장(최선추정+위험조정+CSM) + 실적배당형 특별계정 보험계약부채)
  * 월납 점유율 = 수입보험료 중 월납(초회+2회 이후) 점유율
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

SECTOR = "생명보험"
START_YM = 201403
IFRS17_YM = 202303
ALL_LABEL = "생명보험 전체"
# (표시명, FISIS 금융회사코드)
CO_LIST = [
    ("삼성생명", 10595), ("한화생명", 10593), ("교보생명", 10597), ("신한라이프", 10599), ("농협생명", 13173), ("KB라이프", 10616),
    ("동양생명", 10622), ("미래에셋생명", 10608), ("흥국생명", 10596), ("DB생명", 10619), ("메트라이프", 10620), ("AIA생명", 10615),
    ("라이나생명", 11434), ("ABL생명", 10594), ("KDB생명", 10607), ("푸본현대생명", 11320), ("iM라이프", 10605), ("하나생명", 10618),
    ("IBK연금", 12455), ("BNP파리바카디프", 11226), ("처브라이프", 10625), ("교보라이프플래닛", 13436),
]
# 회사별 비교선 차트에 그리는 회사 = 신평사 3곳 중 한 곳이라도 개별 자료를 내는 14개사
RATED = ["삼성생명", "한화생명", "교보생명", "신한라이프", "농협생명", "KB라이프", "동양생명", "미래에셋생명", "흥국생명", "DB생명",
         "ABL생명", "KDB생명", "푸본현대생명", "iM라이프"]


def _calendar(first: str, last: str) -> list[str]:
    cal, y, m = [], int(first) // 100, int(first) % 100
    while y * 100 + m <= int(last):
        cal.append(f"{y * 100 + m:06d}")
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return cal


class LifeData:
    def __init__(self):
        path = latest_final_df_path(SECTOR)
        if path is None:
            raise RuntimeError("생명보험 final_df가 없어요")
        df = pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)
        self.qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and int(c) >= START_YM]
        df["금융회사코드"] = pd.to_numeric(df["금융회사코드"], errors="coerce")
        df = df[df["금융회사코드"].isin({c for _, c in CO_LIST})].copy()
        df[self.qcols] = df[self.qcols].apply(pd.to_numeric, errors="coerce")
        df["코드"] = df["코드"].astype(str)
        self.tables = {t: d for t, d in df.groupby(df["통계표코드"].astype(str))}
        self.cal = _calendar(self.qcols[0], self.qcols[-1])
        self.cal_i = np.array([int(c) for c in self.cal])
        self.names = [n for n, _ in CO_LIST]
        self.code_of = {c: n for n, c in CO_LIST}
        self._cache: dict = {}
        self.metrics: dict[str, dict] = {}
        self._build()

    # ---- FISIS 행렬
    def g(self, table, code, item=None, scale=1e8):
        key = (table, code, item)
        if key not in self._cache:
            t = self.tables.get(table)
            if t is not None:
                t = t[t["코드"] == code]
                if item is not None:
                    t = t[t["항목"] == item]
            if t is None or t.empty:
                m = pd.DataFrame(np.nan, index=self.names, columns=self.cal)
            else:
                m = t.groupby("금융회사코드")[self.qcols].first().rename(index=self.code_of).reindex(index=self.names, columns=self.cal)
            self._cache[key] = m.astype(float)
        return self._cache[key] / scale

    def _sum(self, table, codes, item=None):
        """여러 코드 합 (전부 비어 있으면 NaN)."""
        parts = [self.g(table, c, item) for c in codes]
        out = parts[0].fillna(0)
        has = parts[0].notna()
        for p in parts[1:]:
            out = out + p.fillna(0)
            has = has | p.notna()
        return out.where(has)

    def _era(self, old, new):
        """2022.Q4까지는 구 통계표, 2023.Q1부터는 신 통계표."""
        cut = self.cal_i >= IFRS17_YM
        out = old.copy()
        out.loc[:, cut] = new.loc[:, cut]
        return out

    def _new(self, x):
        out = x.copy()
        out.loc[:, self.cal_i < IFRS17_YM] = np.nan
        return out

    def _old(self, x):
        out = x.copy()
        out.loc[:, self.cal_i >= IFRS17_YM] = np.nan
        return out

    def _flow(self, cumdf):
        v = cumdf.to_numpy()
        out = np.full(v.shape, np.nan)
        for j, t in enumerate(self.cal_i):
            if t % 100 == 3:
                out[:, j] = v[:, j]
            elif j > 0:
                out[:, j] = v[:, j] - v[:, j - 1]
        return pd.DataFrame(out, index=cumdf.index, columns=cumdf.columns)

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
        era, new, old = self._era, self._new, self._old
        f0 = lambda x: x.fillna(0)

        def add_sum(key, d):
            M[key] = {"kind": "sum", "df": d}

        def add_ratio(key, num, den, mult=100.0):
            M[key] = {"kind": "ratio", "num": num, "den": den, "mult": mult}

        def add_share(key, d):
            M[key] = {"kind": "share", "df": d.div(d.sum(axis=0, min_count=1), axis=1) * 100}

        def add_wavg(key, ratio, weight):
            """FISIS가 비율로만 주는 지표: 합산은 가중평균."""
            w = weight.where(ratio.notna())
            M[key] = {"kind": "ratio", "num": ratio * w, "den": w, "mult": 1.0}

        # ================= 재무상태표
        asset = era(g("SH003", "A"), g("SH150", "A"))
        oper = era(g("SH003", "A1"), g("SH150", "A1"))
        cash = era(g("SH003", "A11"), g("SH150", "A11"))
        sec = era(g("SH003", "A12"), g("SH150", "A2"))
        loan = era(g("SH003", "A14"), g("SH150", "A3"))
        reest = era(g("SH003", "A15"), g("SH150", "A4"))
        nonop = era(g("SH003", "A2"), g("SH150", "B"))
        special = era(g("SH003", "A3"), g("SH150", "C"))
        liab = era(g("SH004", "A1"), g("SH151", "A"))
        reserve = era(g("SH004", "A11"), g("SH151", "B"))
        pha = era(g("SH004", "A12"), g("SH151", "C"))
        oth_l = era(g("SH004", "A13"), g("SH151", "D"))
        spec_l = era(g("SH004", "A14"), g("SH151", "E"))
        borrow = era(S("SH004", ["A137", "A138"]), S("SH151", ["D5", "D6"]))
        equity = era(g("SH004", "A2"), g("SH151", "F"))
        capital = era(g("SH004", "A21"), g("SH151", "F1"))
        capsur = era(g("SH004", "A22"), g("SH151", "F2"))
        hybrid = era(g("SH004", "A25"), g("SH151", "F3"))
        earn = era(g("SH004", "A23"), g("SH151", "F4"))
        capadj = era(g("SH004", "A24"), g("SH151", "F5"))
        oci = era(g("SH004", "A248"), g("SH151", "F6"))
        for k, v in (("bs_asset", asset), ("bs_oper", oper), ("bs_cash", cash), ("bs_sec", sec), ("bs_loan", loan), ("bs_re", reest),
                     ("bs_nonop", nonop), ("bs_special", special), ("bs_gen", asset - f0(special)), ("bs_liab", liab), ("bs_reserve", reserve),
                     ("bs_ins_l", new(g("SH151", "B1"))), ("bs_reins_l", new(g("SH151", "B2"))), ("bs_inv_l", new(g("SH151", "B3"))),
                     ("bs_pha", pha), ("bs_oth_l", oth_l), ("bs_spec_l", spec_l), ("bs_borrow", borrow), ("bs_equity", equity),
                     ("bs_capital", capital), ("bs_capsur", capsur), ("bs_hybrid", hybrid), ("bs_earn", earn),
                     ("bs_surr", new(g("SH151", "F46"))), ("bs_bdres", era(g("SH004", "A235"), g("SH151", "F43"))),
                     ("bs_capadj", capadj), ("bs_oci", oci)):
            add_sum(k, v)

        # ================= 운용자산 구성 (유가증권 종류별)
        stock = era(S("SH003", ["A12B2", "A12C0", "A12C1", "A12E2", "A12E3"]), S("SH150", ["A211", "A212", "A221", "A222", "A241", "A242"]))
        gov = era(S("SH003", ["A12B3", "A12B4", "A12C2", "A12C3", "A12D0", "A12D1"]), S("SH150", ["A213", "A214", "A223", "A224", "A232", "A233"]))
        fin = era(S("SH003", ["A12B5", "A12C4", "A12D2"]), S("SH150", ["A215", "A225", "A234"]))
        corp = era(S("SH003", ["A12B6", "A12C5", "A12D3"]), S("SH150", ["A216", "A226", "A235"]))
        fund = era(S("SH003", ["A12B7", "A12C6", "A12D4", "A12E4"]), S("SH150", ["A217", "A227", "A236", "A243"]))
        fx = era(S("SH003", ["A12B8", "A12C7", "A12D5"]), S("SH150", ["A218", "A228", "A237"]))
        etc_sec = sec - f0(stock) - f0(gov) - f0(fin) - f0(corp) - f0(fund) - f0(fx)
        policy = old(g("SH003", "A144"))
        ln_re = era(g("SH003", "A146"), g("SH150", "A35"))
        ln_cr = era(g("SH003", "A147"), g("SH150", "A36"))
        ln_etc = era(g("SH003", "A14A"), g("SH150", "A39"))
        ln_guar = era(g("SH003", "A149"), g("SH150", "A38"))
        allow = era(g("SH003", "A142"), g("SH150", "A31")).abs()
        for k, v in (("iv_stock", stock), ("iv_gov", gov), ("iv_fin", fin), ("iv_corp", corp), ("iv_fund", fund), ("iv_fx", fx),
                     ("iv_etc", etc_sec), ("ln_policy", policy), ("ln_re", ln_re), ("ln_cr", ln_cr), ("ln_etc", ln_etc),
                     ("ln_guar", ln_guar), ("ln_allow", allow)):
            add_sum(k, v)
        for k, v in (("cash", cash), ("sec", sec), ("loan", loan), ("re", reest), ("stock", stock), ("gov", gov), ("fin", fin),
                     ("corp", corp), ("fund", fund), ("fx", fx), ("etc", etc_sec), ("policy", policy)):
            add_ratio(f"iv_{k}_r", v, oper)
        safe = f0(cash) + f0(gov) + f0(fin) + f0(policy)
        risky = f0(fund) + f0(etc_sec) + f0(ln_cr) + f0(ln_etc)
        add_ratio("aq_safer", safe.where(oper.notna()), oper)
        add_ratio("aq_riskr", risky.where(oper.notna()), oper)

        # ================= 손익 (누계 -> 당분기)
        o, n = lambda c: g("SH136", c), lambda c: g("SH155", c)
        IS_y = {
            "ins": era(o("A"), n("A")),
            "ins_rev": era(o("A1"), S("SH155", ["A1", "A3"])),
            "ins_cost": era(o("A2"), S("SH155", ["A2", "A4", "A5"])),
            "inv": era(o("B"), n("B")), "inv_rev": era(o("B1"), n("B1")), "inv_cost": era(o("B2"), n("B2")),
            "resv": old(o("C")),
            "op": era(o("D"), n("C")), "nonop": era(o("E"), n("D")),
            "pretax": era(o("G"), n("E")), "tax": era(o("H"), n("F")), "ni": era(o("I"), n("G")),
        }
        # 보험료 (누계)
        po = lambda c, it="합계": g("SH018", c, it)
        pn = lambda c, it="합계": g("SH166", c, it)
        IS_y["pm_total"] = era(po("C"), pn("C"))
        IS_y["pm_gen"] = era(po("A"), pn("A"))
        IS_y["pm_special"] = era(po("B"), pn("B"))
        IS_y["pm_prot"] = era(po("A3"), pn("A11"))
        IS_y["pm_sav"] = era(po("A4"), pn("A12"))
        IS_y["pm_group"] = new(pn("A2"))
        IS_y["pm_ret"] = era(po("B3"), pn("B3"))
        IS_y["pm_var"] = era(po("B2"), pn("B5"))
        IS_y["pm_other"] = (IS_y["pm_total"] - f0(IS_y["pm_prot"]) - f0(IS_y["pm_sav"]) - f0(IS_y["pm_ret"]) - f0(IS_y["pm_var"]))
        IS_y["pm_first"] = era(po("C", "초회"), pn("C", "초회"))
        IS_y["pm_month"] = g("SH028", "C3", "누계")
        IS_y["ct_new"] = era(g("SH016", "A", "금액"), g("SH160", "A", "금액"))
        IS_q = {k: self._flow(v) for k, v in IS_y.items()}
        self.IS_y, self.IS_q = IS_y, IS_q
        for k in IS_y:
            add_sum(f"is_{k}", IS_q[k])
            add_sum(f"is_{k}_ltm", self._ltm(IS_q[k]))
            add_sum(f"is_{k}_ytd", IS_y[k])

        # ================= 성장성·시장지위·상품믹스
        pf_a = self._prev_fye(asset)
        add_ratio("gr_asset", asset - pf_a, pf_a)
        prem = IS_y["pm_total"]
        prem_ly = prem.shift(4, axis=1)
        add_ratio("gr_prem", prem - prem_ly, prem_ly)
        add_share("ms_asset", asset)
        add_share("ms_prem", IS_y["pm_total"])
        add_share("ms_month", IS_y["pm_month"])
        add_share("ms_prot", IS_y["pm_prot"])
        add_share("ms_rev", IS_y["ins_rev"])
        for k in ("prot", "sav", "ret", "var", "other", "gen", "special"):
            add_ratio(f"mix_{k}", IS_y[f"pm_{k}"], IS_y["pm_total"])
        hold = era(g("SH017", "A", "금액"), g("SH161", "A", "금액"))
        hold_p = era(g("SH017", "A3", "금액"), g("SH161", "A11", "금액"))
        add_sum("ct_hold", hold)
        add_sum("ct_hold_prot", hold_p)
        add_ratio("ct_protr", hold_p, hold)
        add_wavg("ct_newr", g("SH114", "C", scale=1), hold)
        add_wavg("ct_lapse", g("SH114", "D", scale=1), hold)

        # ================= 보험부채·CSM (2023~)
        r = lambda c: new(g("SH156", c))
        csm = r("A113")
        bel = new(S("SH156", ["A111", "A121"]))
        ra = new(S("SH156", ["A112", "A122"]))
        spec_ins = new(g("SH153", "A3A"))
        den_csm = (r("A111") + r("A112") + r("A113") + f0(spec_ins))
        add_sum("li_csm", csm); add_sum("li_bel", bel); add_sum("li_ra", ra)
        add_sum("li_paa", r("A114")); add_sum("li_ibnr", r("A12")); add_sum("li_spec", spec_ins)
        add_sum("li_remain", r("A11"))
        add_ratio("li_csmr", csm, den_csm)
        add_ratio("li_csm_eq", csm, equity, mult=1.0)
        pf_c = self._prev_fye(csm)
        add_ratio("gr_csm", csm - pf_c, pf_c)
        add_share("ms_csm", csm)

        # ================= 수익성
        months = self._months()
        ann = 12.0 / months
        avg_a = (asset + pf_a) / 2
        avg_e = (equity + self._prev_fye(equity)) / 2
        add_ratio("pf_roa", IS_y["ni"] * ann, avg_a)
        add_ratio("pf_roa_pre", IS_y["pretax"] * ann, avg_a)
        add_ratio("pf_roe", IS_y["ni"] * ann, avg_e)
        add_ratio("pf_insm", new(IS_y["ins"]), new(IS_y["ins_rev"]))                 # 보험손익/보험수익 (2023~)
        add_wavg("pf_yield", g("SH114", "B", scale=1), oper)                          # 운용자산이익률
        add_wavg("pf_payout", g("SH114", "E", scale=1), IS_y["pm_total"])             # 보험금지급률
        add_wavg("pf_expense", old(g("SH114", "F", scale=1)), IS_y["pm_total"])       # 사업비율 (~2022)
        add_wavg("pf_mort", old(g("SH114", "G", scale=1)), IS_y["pm_total"])          # 위험보험료 대 사망보험금 (~2022)
        avg_q = (asset + asset.shift(1, axis=1)) / 2
        avg_eq_q = (equity + equity.shift(1, axis=1)) / 2
        add_ratio("pf_roa_q", IS_q["ni"] * 4, avg_q)
        add_ratio("pf_roe_q", IS_q["ni"] * 4, avg_eq_q)
        asset5 = asset.T.rolling(5, min_periods=5).mean().T
        add_ratio("pf_roa_4", self._ltm(IS_q["ni"]), asset5)

        # ================= 자산건전성
        it = lambda c, k: g("SH111", c, k)
        add_sum("aq_total", it("K", "전체")); add_sum("aq_sub", it("K", "금액"))
        add_sum("aq_loan_total", it("A", "전체")); add_sum("aq_loan_sub", it("A", "금액"))
        add_sum("aq_wasset", g("SH112", "A1")); add_sum("aq_delamt", g("SH113", "A0", "연체금액"))
        add_ratio("aq_wnpl", g("SH112", "A1"), g("SH112", "A2"))
        add_ratio("aq_subr", it("K", "금액"), it("K", "전체"))
        add_ratio("aq_loan_subr", it("A", "금액"), it("A", "전체"))
        add_ratio("aq_delr", g("SH113", "A0", "연체금액"), g("SH113", "A0", "금액"))
        add_ratio("aq_delr_re", g("SH113", "A4", "연체금액"), g("SH113", "A4", "금액"))
        add_ratio("aq_delr_cr", g("SH113", "A5", "연체금액"), g("SH113", "A5", "금액"))
        add_ratio("aq_cov", allow, it("A", "금액"))

        # ================= 자본적정성
        pre_amt, pre_req = g("SH021", "B"), g("SH021", "C")
        post_amt, post_req = g("SH021", "E"), g("SH021", "F")
        applied = post_req.fillna(0) > 0
        reg_amt = pre_amt.mask(applied, post_amt)
        reg_req = pre_req.mask(applied, post_req)
        add_sum("cp_avail", reg_amt); add_sum("cp_req", reg_req); add_sum("cp_surplus", reg_amt - reg_req)
        add_ratio("cp_solv", reg_amt, reg_req)                # 규제비율 (경과조치 적용사는 적용 후)
        add_ratio("cp_solv_pre", pre_amt, pre_req)            # 경과조치 전
        dac = g("SH003", "A2E")
        lev_num = era(asset - f0(special) - f0(dac), asset)
        add_ratio("cp_lev", lev_num.where(asset.notna()), equity, mult=1.0)
        add_ratio("cp_eqr", equity, asset)
        add_ratio("cp_csm_adj", equity + csm, asset)          # (자기자본+CSM)/총자산 (2023~)

        # ================= 유동성
        add_sum("lq_assets", g("SH115", "B1")); add_sum("lq_pay", g("SH115", "B2"))
        add_ratio("lq_ratio", g("SH115", "B1"), g("SH115", "B2"))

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


LIST_KEYS = ("bs_asset", "bs_equity", "li_csm", "pf_roa", "cp_solv", "aq_subr", "ms_asset")


def build_list_rows():
    """FISIS 생보사별 총자산·자기자본·CSM·ROA·지급여력비율·고정이하자산비율 (전체 리스트 탭용)."""
    ld = LifeData()
    last = ld.cal[-1]
    cols = {k: ld.value(k)[last] for k in LIST_KEYS}
    pick = lambda x: None if x is None or not np.isfinite(x) else float(x)
    rows = [{"name": n, **{k: pick(cols[k].get(n)) for k in LIST_KEYS}} for n in ld.names if pick(cols["bs_asset"].get(n))]
    return rows, format_ym(int(last))


def build_life_payload() -> dict | None:
    if latest_final_df_path(SECTOR) is None:
        return None
    return LifeData().payload()


if __name__ == "__main__":
    p = build_life_payload()
    print(len(p["quarters"]), p["quarters"][0], p["quarters"][-1], len(p["series"]), p["companies"])
