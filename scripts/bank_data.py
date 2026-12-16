"""국내은행 페이지용 데이터: FISIS final_df(국내은행)에서 은행 x 항목 x 분기 시계열을 만든다.

항목 구성은 신평사(한기평 Data Sheet / 한신평 Data Package / NICE NDB) 은행 자료의 합집합을 따르되, 숫자는 전부 FISIS(업무보고서)에서 계산한다.
금액은 억원. 손익은 FISIS가 주는 당분기 값(요약손익계산서 '당분기' 행)을 그대로 쓰고, 누계·4분기 합계는 여기서 만든다.
  * 2008.Q1부터 시작: 연체율·충당금·유가증권 구성 등 세부 통계표가 2008.03부터 있다(FISIS에는 2001.12부터 일부 있음).
  * 20개 은행 전체(4대 시중 4 · 기타 시중 3 · 지방 5 · 특수 5 · 인터넷전문 3). 비교선: 국내은행 전체와 은행 유형 5개 그룹.
정의 메모(2026.06 한기평·한신평 자료와 대조):
  * 이자이익 = 이자수익 - 이자비용, 수수료이익 = 수수료수익 - 수수료비용
  * 대손비용 = 대손상각비 + 미사용약정충당금전입액 + 지급보증충당금전입액 - 충당금환입액
  * 영업순수익 = 이자이익 + 수수료이익 + (기타영업수익 - 충당금환입) - (기타영업비용 - 대손비용 요소), 충전영업이익 = 영업이익 + 대손비용
  * 판관비/영업순수익(CIR) = 판매비와관리비 ÷ 영업순수익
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

SECTOR = "국내은행"
START_YM = 200803
ALL_LABEL = "국내은행 전체"
# (표시명, FISIS 금융회사코드, 유형) - 유형은 FISIS 홈페이지 회사 선택 트리(일반은행: 시중·지방·인터넷전문, 특수은행)의 분류를 따른다. 시중은행은 4대(국민·신한·우리·하나)와 기타(iM뱅크·SC제일·한국씨티)로 나눴다.
BANKS = [
    ("국민은행", 10927, "4대 시중은행"), ("신한은행", 11625, "4대 시중은행"), ("우리은행", 10001, "4대 시중은행"), ("하나은행", 13909, "4대 시중은행"),
    ("SC제일은행", 10002, "기타 시중은행"), ("한국씨티은행", 10006, "기타 시중은행"),
    ("iM뱅크", 10016, "기타 시중은행"), ("부산은행", 10017, "지방은행"), ("경남은행", 10024, "지방은행"), ("광주은행", 10019, "지방은행"),
    ("전북은행", 10022, "지방은행"), ("제주은행", 10020, "지방은행"),
    ("NH농협은행", 13175, "특수은행"), ("수협은행", 14807, "특수은행"), ("IBK기업은행", 10026, "특수은행"), ("KDB산업은행", 10030, "특수은행"),
    ("수출입은행", 10031, "특수은행"),
    ("카카오뱅크", 15130, "인터넷전문은행"), ("케이뱅크", 14674, "인터넷전문은행"), ("토스뱅크", 17801, "인터넷전문은행"),
]
GROUPS = ["4대 시중은행", "기타 시중은행", "지방은행", "특수은행", "인터넷전문은행"]
MEMBERS = {g: [n for n, _, gg in BANKS if gg == g] for g in GROUPS}
# 회사별 비교선 차트에 그리는 은행 = 총자산 상위 15개
RATED_N = 15


def _calendar(first: str, last: str) -> list[str]:
    cal, y, m = [], int(first) // 100, int(first) % 100
    while y * 100 + m <= int(last):
        cal.append(f"{y * 100 + m:06d}")
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return cal


class BankData:
    def __init__(self):
        path = latest_final_df_path(SECTOR)
        if path is None:
            raise RuntimeError("국내은행 final_df가 없어요")
        df = pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)
        self.qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and int(c) >= START_YM]
        df["금융회사코드"] = pd.to_numeric(df["금융회사코드"], errors="coerce")
        df = df[df["금융회사코드"].isin({c for _, c, _ in BANKS})].copy()
        df[self.qcols] = df[self.qcols].apply(pd.to_numeric, errors="coerce")
        df["코드"] = df["코드"].astype(str)
        self.tables = {t: d for t, d in df.groupby(df["통계표코드"].astype(str))}
        self.cal = _calendar(self.qcols[0], self.qcols[-1])
        self.cal_i = np.array([int(c) for c in self.cal])
        self.names = [n for n, _, _ in BANKS]
        self.code_of = {c: n for n, c, _ in BANKS}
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

    def _sum(self, parts):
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
        PCT = 1.0

        def add_sum(key, d):
            M[key] = {"kind": "sum", "df": d}

        def add_ratio(key, num, den, mult=100.0):
            M[key] = {"kind": "ratio", "num": num, "den": den, "mult": mult}

        def add_share(key, d):
            M[key] = {"kind": "share", "df": d.div(d.sum(axis=0, min_count=1), axis=1) * 100}

        def add_rate(key, rate, weight):
            """FISIS가 비율(%)로만 주는 값은 평잔 가중평균으로 합산한다."""
            M[key] = {"kind": "ratio", "num": rate * weight, "den": weight.where(rate.notna()), "mult": 1.0}

        # ================= 재무상태표 (SA003/SA004)
        a = lambda c: g("SA003", c, "금액")
        b = lambda c: g("SA004", c, "금액")
        asset = a("A"); cash = a("A1"); sec = a("A2"); loan = a("A3"); fixed = a("A4"); other = a("A5")
        liab = b("A1"); oth_l = b("A14"); borrow = b("A15"); hyb_l = b("A16")
        dep = (liab - f0(oth_l) - f0(borrow) - f0(hyb_l)).where(liab.notna())
        equity = b("A2"); capital = b("A21"); capsur = b("A22"); earn = b("A23"); capadj = b("A24"); hybrid = b("A25"); oci = b("A26")
        for k, v in (("bs_asset", asset), ("bs_cash", cash), ("bs_sec", sec), ("bs_loan", loan), ("bs_fixed", fixed), ("bs_other", other),
                     ("bs_liab", liab), ("bs_dep", dep), ("bs_borrow", borrow), ("bs_oth_l", oth_l + f0(hyb_l)), ("bs_equity", equity),
                     ("bs_capital", capital), ("bs_capsur", capsur), ("bs_earn", earn), ("bs_capadj", capadj), ("bs_hybrid", hybrid), ("bs_oci", oci),
                     ("bo_loan", b("A150")), ("bo_bond", b("A151"))):
            add_sum(k, v)
        for k, v in (("loan", loan), ("sec", sec), ("cash", cash), ("dep", dep), ("borrow", borrow), ("equity", equity)):
            add_ratio(f"mix_{k}", v, asset)

        # ================= 여신 (SA047 원화대출금 여신종별, SA043)
        n = lambda c: g("SA047", c)
        ln_total, ln_corp, ln_large, ln_sme, ln_sole = n("D"), n("A"), n("A1"), n("A2"), n("A20")
        ln_hh, ln_mort, ln_cred, ln_pub = n("B"), n("B1"), n("B2"), n("C")
        ln_smecorp = ln_sme - f0(ln_sole)
        for k, v in (("ln_total", ln_total), ("ln_corp", ln_corp), ("ln_large", ln_large), ("ln_sme", ln_sme), ("ln_sole", ln_sole),
                     ("ln_smecorp", ln_smecorp.where(ln_sme.notna())), ("ln_hh", ln_hh), ("ln_mort", ln_mort), ("ln_cred", ln_cred), ("ln_pub", ln_pub),
                     ("ln_fx", g("SA043", "A2")), ("ln_won_bank", g("SA043", "A1")), ("ln_gross", g("SA027", "C"))):
            add_sum(k, v)
        for k, v in (("corp", ln_corp), ("large", ln_large), ("sme", ln_sme), ("sole", ln_sole), ("hh", ln_hh), ("mort", ln_mort), ("cred", ln_cred), ("pub", ln_pub)):
            add_ratio(f"lm_{k}", v, ln_total)
        add_ratio("lm_mort_hh", ln_mort, ln_hh)
        add_ratio("lm_sole_sme", ln_sole, ln_sme)

        # ================= 예수금 (SA028, 2011.03~) / 총수신 (SA027)
        d = lambda c: g("SA028", c)
        dp_won, dp_dem, dp_sav, dp_cd, dp_fx = d("A"), d("A1"), d("A2"), d("B"), d("C")
        for k, v in (("dp_won", dp_won), ("dp_dem", dp_dem), ("dp_sav", dp_sav), ("dp_cd", dp_cd), ("dp_fx", dp_fx), ("dp_total", g("SA027", "D1"))):
            add_sum(k, v)
        dp_all = f0(dp_won) + f0(dp_cd) + f0(dp_fx)
        dp_all = dp_all.where(dp_won.notna())
        add_ratio("dp_demr", dp_dem, dp_won)
        add_ratio("dp_savr", dp_sav, dp_won)
        add_ratio("dp_cdr", dp_cd, dp_all)
        add_ratio("dp_fxr", dp_fx, dp_all)
        add_ratio("ldr", g("SA043", "A1"), dp_won)               # 예대율 = 원화대출금 / 원화예수금

        # 유가증권 구성 (SA034)
        sc = lambda c: g("SA034", c)
        sc_tot = sc("A")
        for k, c in (("mbond", "A1"), ("gov", "A2"), ("local", "A3"), ("corp", "A4"), ("stock", "A5"), ("fx", "A6"), ("fund", "A7"), ("etc", "A8")):
            add_sum(f"sc_{k}", sc(c))
            add_ratio(f"scr_{k}", sc(c), sc_tot)
        add_sum("sc_total", sc_tot)

        # ================= 손익 (SA021 당분기)
        q = lambda c: g("SA021", c, "당분기")
        rev, i_rev, f_rev, o_rev = q("A"), q("A1"), q("A2"), q("A3")
        cost, i_cost, f_cost, o_cost, sga = q("B"), q("B1"), q("B2"), q("B3"), q("B4")
        credit = (S([q("B34"), q("B310"), q("B39")]) - f0(q("A38"))).where(rev.notna())
        nii = (i_rev - i_cost).where(i_rev.notna())
        fee_net = (f_rev - f_cost).where(f_rev.notna())
        oth_ex = ((o_rev - f0(q("A38"))) - (o_cost - f0(q("B34")) - f0(q("B310")) - f0(q("B39")))).where(o_rev.notna())
        core = nii + f0(fee_net) + f0(oth_ex)                  # 영업순수익
        nonint = f0(fee_net) + f0(oth_ex)
        opinc = q("C")
        IS_q = {
            "rev": rev, "i_rev": i_rev, "f_rev": f_rev, "o_rev": o_rev, "cost": cost, "i_cost": i_cost, "f_cost": f_cost, "o_cost": o_cost,
            "sga": sga, "credit": credit, "nii": nii, "fee": fee_net, "oth": oth_ex, "nonint": nonint.where(rev.notna()), "core": core.where(rev.notna()),
            "ppop": (opinc + f0(credit)).where(opinc.notna()), "opinc": opinc, "nonop": q("R"), "pretax": q("I"), "tax": q("J"), "ni": q("K"),
            "bdres": q("K1"), "ni_adj": q("K2"),
            "i_dep": q("B11"), "i_bor": q("B12"), "i_bond": q("B13"),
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
        for k, v in (("asset", asset), ("loan", ln_total), ("corp", ln_corp), ("hh", ln_hh), ("dep", dp_won), ("sme", ln_sme),
                     ("large", ln_large), ("sole", ln_sole), ("mort", ln_mort), ("cred", ln_cred), ("pub", ln_pub)):
            ly = v.shift(4, axis=1)
            add_ratio(f"gry_{k}", v - ly, ly)
        pf_l = self._prev_fye(ln_total)
        add_ratio("gr_loan", ln_total - pf_l, pf_l)
        for k, v in (("asset", asset), ("loan", ln_total), ("dep", dp_won), ("hh", ln_hh), ("corp", ln_corp), ("ni", IS_y["ni"])):
            if k == "ni":
                continue
            add_share(f"ms_{k}", v)

        # ================= 수익성
        months = self._months()
        ann = 12.0 / months
        avg_a = (asset + pf_a) / 2
        avg_e = (equity + self._prev_fye(equity)) / 2
        avg_l = (ln_total + pf_l) / 2
        add_ratio("pf_roa", IS_y["ni"] * ann, avg_a)
        add_ratio("pf_roe", IS_y["ni"] * ann, avg_e)
        add_ratio("pf_roa_pre", IS_y["pretax"] * ann, avg_a)
        add_ratio("pf_ppop", IS_y["ppop"] * ann, avg_a)             # 충전영업이익률
        add_ratio("pf_nii_r", IS_y["nii"] * ann, avg_a)             # 이자이익률(총자산 대비)
        add_ratio("pf_credit", IS_y["credit"] * ann, avg_l)         # 대손비용률 (원화대출금 평균 대비)
        add_ratio("pf_cir", IS_y["sga"], IS_y["core"])              # 판관비/영업순수익
        add_ratio("pf_nonint", IS_y["nonint"], IS_y["core"])        # 비이자이익 비중
        add_ratio("pf_niishare", IS_y["nii"], IS_y["core"])         # 이자이익 비중
        add_ratio("pf_sga_a", IS_y["sga"] * ann, avg_a)             # 판관비/총자산
        add_ratio("pf_cost_rev", IS_y["cost"], IS_y["rev"])         # 영업비용/영업수익
        avg_q = (asset + asset.shift(1, axis=1)) / 2
        avg_eq_q = (equity + equity.shift(1, axis=1)) / 2
        add_ratio("pf_roa_q", IS_q["ni"] * 4, avg_q)
        add_ratio("pf_roe_q", IS_q["ni"] * 4, avg_eq_q)
        add_ratio("pf_roa_4", self._ltm(IS_q["ni"]), asset.T.rolling(5, min_periods=5).mean().T)
        add_ratio("pf_roe_4", self._ltm(IS_q["ni"]), equity.T.rolling(5, min_periods=5).mean().T)
        # FISIS 수익성 표 (SA017) 값은 평잔 가중평균으로 합산
        p = lambda c: g("SA017", c, scale=1.0)
        w_asset, w_loan, w_dep = g("SA017", "A1"), g("SA017", "B11"), g("SA017", "B21")
        add_rate("pf_nim", p("C"), w_asset)          # 명목순이자마진
        add_rate("pf_nim_w", p("C1"), w_loan)        # 원화순이자마진
        add_rate("pf_lend", p("B1"), w_loan)         # 원화대출채권 평균이자율
        add_rate("pf_depr", p("B2"), w_dep)          # 원화예수금 평균이자율
        add_rate("pf_spread", p("B"), w_loan)        # 원화예대금리차
        add_rate("pf_ldiff", p("B1") - p("B2"), w_loan)  # 대출채권 평균이자율 - 예수금 평균이자율 (위 두 선의 차이)

        # ================= 자산건전성 (SA015 / SA042 / SA040 / SA041)
        h = lambda c: g("SA015", c)
        aq_total, aq_sub, aq_watch, aq_normal = h("A"), h("B4"), h("B6"), h("B5")
        allow = g("SA042", "A")
        for k, v in (("aq_total", aq_total), ("aq_fix", h("B1")), ("aq_dbt", h("B2")), ("aq_loss", h("B3")), ("aq_sub", aq_sub),
                     ("aq_watch", aq_watch), ("aq_normal", aq_normal), ("aq_allow", allow)):
            add_sum(k, v)
        sub_watch = (f0(aq_sub) + f0(aq_watch)).where(aq_sub.notna())
        add_sum("aq_subwatch", sub_watch)
        add_ratio("aq_subr", aq_sub, aq_total)
        add_ratio("aq_watchr", aq_watch, aq_total)
        add_ratio("aq_subwatchr", sub_watch, aq_total)
        add_ratio("aq_cov", allow, aq_sub)                          # 충당금/고정이하여신
        add_ratio("aq_cov_tot", allow, aq_total)                    # 충당금/총여신
        add_ratio("aq_netsub_eq", aq_sub - allow, equity)           # 순고정이하여신/자기자본 (음수면 충당금이 더 많음)
        add_ratio("aq_netsubr", aq_sub - allow, aq_total)
        dl = lambda c: g("SA040", c)
        add_sum("del_amt", dl("A2")); add_sum("del_base", dl("A1"))
        for k, (nu, de) in {"total": ("A2", "A1"), "corp": ("B2", "B1"), "large": ("BA2", "BA1"), "sme": ("BB2", "BB1"),
                            "sole": ("BBA2", "BBA1"), "hh": ("C2", "C1")}.items():
            add_ratio(f"del_{k}", dl(nu), dl(de))
        sb = lambda c, i: g("SA041", c, i)
        for k, c in (("corp", "A"), ("large", "A1"), ("sme", "A2"), ("sole", "A20"), ("hh", "B")):
            add_ratio(f"sb_{k}", sb(c, "고정이하여신"), sb(c, "총여신"))
            add_sum(f"sbn_{k}", sb(c, "고정이하여신"))

        # ================= 자본적정성 (SA014)
        c14 = lambda c: g("SA014", c)
        rwa = c14("C")
        add_sum("cp_cap", c14("B")); add_sum("cp_rwa", rwa)
        add_ratio("cp_bis", c14("B"), rwa)
        add_ratio("cp_t1", g("SA014", "A1", scale=1.0) / 100 * rwa, rwa)     # 기본자본 = 비율 x 위험가중자산
        add_ratio("cp_cet1", g("SA014", "A2", scale=1.0) / 100 * rwa, rwa)
        add_ratio("cp_rwad", rwa, asset)                                      # 위험가중자산/총자산
        add_ratio("cp_lev", asset, equity, mult=1.0)
        add_ratio("cp_eqr", equity, asset)

        # ================= 유동성 (SA018)
        l18 = lambda c: g("SA018", c)
        add_sum("lq_lcr_a", l18("C11")); add_sum("lq_lcr_l", l18("C12"))
        add_ratio("lq_lcr", l18("C11"), l18("C12"))
        add_ratio("lq_nsfr", l18("E11"), l18("E12"))
        add_ratio("lq_fxlcr", l18("D11"), l18("D12"))
        add_ratio("lq_fixed", l18("B11"), l18("B12"))
        add_ratio("lq_borrow_dep", borrow, dep)

    # ---- 은행 / 그룹 / 합산 시계열
    def value(self, key):
        m = self.metrics[key]
        if m["kind"] in ("sum", "share"):
            return m["df"]
        return m["num"] / m["den"].where(m["den"] > 0) * m["mult"]

    def payload(self) -> dict:
        names = self.names
        labels = names + GROUPS + [ALL_LABEL]
        series: dict[str, dict] = {c: {} for c in labels}

        def to_list(row):
            return [None if (v is None or not np.isfinite(v)) else round(float(v), 3) for v in row]

        def aggregate(m, members):
            if m["kind"] == "sum":
                return m["df"].reindex(members).sum(min_count=1)
            if m["kind"] == "share":
                return m["df"].reindex(members).sum(min_count=1)
            num, den = m["num"].reindex(members), m["den"].reindex(members)
            ok = num.notna() & den.notna() & (den != 0)
            return num.where(ok).sum(min_count=1) / den.where(ok).sum(min_count=1) * m["mult"]

        for key, m in self.metrics.items():
            per = self.value(key).reindex(names)
            for c in names:
                vals = to_list(per.loc[c].to_numpy())
                if any(v is not None for v in vals):
                    series[c][key] = vals
            aggs = {gname: MEMBERS[gname] for gname in GROUPS}
            if m["kind"] != "share":
                aggs[ALL_LABEL] = names
            for lab, members in aggs.items():
                vals = to_list(aggregate(m, members).to_numpy())
                if any(v is not None for v in vals):
                    series[lab][key] = vals

        asset_latest = self.metrics["bs_asset"]["df"][self.cal[-1]].fillna(0)
        banks_sorted = sorted([n for n in names if asset_latest.get(n, 0) > 0], key=lambda c: -asset_latest.get(c, 0))
        return {
            "quarters": [format_ym(int(q)) for q in self.cal],
            "allLabel": ALL_LABEL,
            "groups": GROUPS,
            "solid": True,      # 비교선을 점선 없이 실선으로(색으로만 구분)
            "ratedLabel": "",
            "companies": [ALL_LABEL] + GROUPS + banks_sorted,
            "rated": [ALL_LABEL] + GROUPS + banks_sorted,
            "allco": banks_sorted[:RATED_N],
            "members": MEMBERS,
            "series": {k: v for k, v in series.items() if v},
        }


LIST_KEYS = ("bs_asset", "bs_equity", "pf_roa", "pf_roe", "cp_bis", "aq_subr", "del_total", "ms_asset")


def build_list_rows():
    """FISIS 국내은행별 총자산·자기자본·ROA·BIS·고정이하여신비율 (전체 리스트 탭용)."""
    bd = BankData()
    last = bd.cal[-1]
    cols = {k: bd.value(k)[last] for k in LIST_KEYS}
    pick = lambda x: None if x is None or not np.isfinite(x) else float(x)
    group_of = {n: gg for n, _, gg in BANKS}
    rows = [{"name": n, "group": group_of[n], **{k: pick(cols[k].get(n)) for k in LIST_KEYS}} for n in bd.names if pick(cols["bs_asset"].get(n))]
    return rows, format_ym(int(last))


def build_bank_payload() -> dict | None:
    if latest_final_df_path(SECTOR) is None:
        return None
    payload = BankData().payload()
    payload["rates"] = load_rates()
    return payload


def load_rates() -> dict:
    """data/ecos_rates.csv(한국은행 ECOS 일별 기준금리·국고채 3년)를 차트용 배열로. 키가 있으면 먼저 이어받아 최신으로 맞춘다."""
    import ecos_rates
    ecos_rates.refresh()
    rows = ecos_rates.load()
    return {"d": [r["date"] for r in rows], "base": [r["base"] for r in rows], "ktb3": [r["ktb3"] for r in rows]}


if __name__ == "__main__":
    p = build_bank_payload()
    print(len(p["quarters"]), p["quarters"][0], p["quarters"][-1], len(p["series"]), p["companies"])
