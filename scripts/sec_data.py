"""증권사 페이지용 데이터: FISIS final_df에서 회사 x 항목 x 분기 시계열을 만든다.

정의는 한국기업평가 증권업 재무자료(엑셀) '증권사비교' 시트/용어정의를 따랐고, 2026.06 기준으로 엑셀 값과
대조해 맞춘 것만 FISIS에서 직접 계산한다(verify_securities.py로 검증). FISIS에 없는 항목(영업순수익 구성,
수정NCR 등)은 쓰지 않는다 - 페이지의 모든 숫자는 FISIS 값이다.
금액은 억원, 손익은 당분기(누계 기준 비율은 분기 연율화).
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
import kofia_fill  # noqa: E402
from dashboard.loader import latest_final_df_path  # noqa: E402

SECTOR = "증권사"
START_YM = 201106       # '요약재무상태표/손익계산서(11.06월 이후)' 양식이 시작되는 시점
ALL_LABEL = "증권사 전체"

# (표시명, FISIS 금융회사코드, Peer 그룹, 결산월)  - 엑셀 용어정의의 Peer 그룹 기준(종합IB 9개사 / 일반증권사 16개사).
# '비교제외'(상상인증권)는 엑셀 비교표에 없어서 회사 선택은 되지만 업권 전체·Peer 합산에서는 뺀다.
CO_LIST = [
    ("미래에셋증권", 10094, "종합IB", 12), ("한국투자증권", 10129, "종합IB", 12), ("NH투자증권", 10101, "종합IB", 12),
    ("삼성증권", 10119, "종합IB", 12), ("KB증권", 10106, "종합IB", 12), ("하나증권", 10130, "종합IB", 12),
    ("신한투자증권", 10091, "종합IB", 12), ("키움증권", 10136, "종합IB", 12), ("대신증권", 10093, "종합IB", 12),
    ("교보증권", 10090, "일반증권사", 12), ("한화투자증권", 10110, "일반증권사", 12), ("신영증권", 10095, "일반증권사", 3),
    ("유안타증권", 10113, "일반증권사", 12), ("현대차증권", 10111, "일반증권사", 12), ("IBK투자증권", 12001, "일반증권사", 12),
    ("BNK투자증권", 12334, "일반증권사", 12), ("아이엠증권", 10128, "일반증권사", 12), ("유진투자증권", 10097, "일반증권사", 12),
    ("DB증권", 10120, "일반증권사", 12), ("엘에스증권", 10137, "일반증권사", 12), ("다올투자증권", 11981, "일반증권사", 12),
    ("SK증권", 10114, "일반증권사", 12), ("한양증권", 10098, "일반증권사", 12), ("디에스투자증권", 11980, "일반증권사", 12),
    ("케이프투자증권", 11978, "일반증권사", 12), ("상상인증권", 10104, "비교제외", 12), ("카카오페이증권", 11982, "일반증권사", 12),
]
GROUPS = ["종합IB", "일반증권사"]
SIZE_LABELS = ["대형", "중소형"]
BASE_GROUP = "유효등급 보유"
PEERS_JSON = REPO_DIR / "data" / "securities_peers.json"
# 자산건전성 분류 대상 자산 종류(SF311 코드) - 자산 종류별 고정이하/요주의이하 비율 차트용
AH_CODES = "ABCDEFGHIJKLMNOPQRSTUV"

# 대형/중소형 분류(3사 통합)에만 있고 위 목록에 없는 회사: 회사 선택은 되지만 업권 전체·Peer 합산에는 뺀다
EXTRA_CO = [("메리츠증권", 10099), ("부국증권", 10102), ("유화증권", 10112), ("리딩투자증권", 10132),
            ("노무라금융투자", 12390), ("우리투자증권", 13515)]
CO_LIST += [(n, c, "비교제외", 12) for n, c in EXTRA_CO]


def size_class_codes() -> dict[str, set[int]]:
    """3사 분류 통합: 한 곳이라도 대형이면 대형, 아니고 한 곳이라도 중소형이면 중소형 (전체 리스트 탭과 같은 기준)."""
    if not PEERS_JSON.exists():
        return {lab: set() for lab in SIZE_LABELS}
    peers = json.loads(PEERS_JSON.read_text(encoding="utf-8"))
    votes: dict[int, set[str]] = {}
    for src in peers.values():
        for c, g in src["groups"].items():
            votes.setdefault(int(c), set()).add(g)
    return {"대형": {c for c, v in votes.items() if "대형" in v},
            "중소형": {c for c, v in votes.items() if "대형" not in v and "중소형" in v}}


def _calendar(first: str, last: str) -> list[str]:
    cal, y, m = [], int(first) // 100, int(first) % 100
    while y * 100 + m <= int(last):
        cal.append(f"{y * 100 + m:06d}")
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return cal


def load_frame(all_entities: bool = False, use_kofia: bool = True, backtest: str | None = None):
    """use_kofia: FISIS에 없는 최신 분기를 협회 공시로 채움. backtest: 그 분기의 FISIS 값을 지우고 협회로 채움(검증용)."""
    path = latest_final_df_path(SECTOR)
    if path is None:
        return None
    df = pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)
    qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and int(c) >= START_YM]
    codes = {code for _, code, _, _ in CO_LIST}
    df[qcols] = df[qcols].apply(pd.to_numeric, errors="coerce")
    filled: list[str] = []
    if backtest:
        qcols = [c for c in qcols if c < backtest]
        df = df.drop(columns=[c for c in df.columns if re.fullmatch(r"\d{6}", str(c)) and c >= backtest])
    if use_kofia:
        df, filled = kofia_fill.fill(df, qcols, SECTOR, upto=backtest)
        qcols = qcols + filled
    all_df = df[df["통계표코드"].astype(str) == "SF307"]   # 업권 전체(외국계 지점 포함) 점유율 분모용
    if not all_entities:
        df = df[df["금융회사코드"].isin(codes)].copy()
    return df, qcols, all_df, filled


DOMESTIC_LABEL = "국내 증권사"
SEG_KEYS = ["seg_brk", "seg_ib", "seg_wm", "seg_int", "seg_fin", "seg_etc"]
FOREIGN_RE = re.compile("지점|골드만|메릴|모간|모건|씨엘에스에이|CLSA|CMS|맥쿼리|제이피|유비에스|UBS|노무라|다이와|씨지에스|CGS|"
                        "크레디|도이치|비엔피|소시에|씨티그룹|홍콩|미즈호|바클|아이엔지|나틱시스|제프리스")


class SecData:
    """FISIS 행렬 접근 + 지표 계산. self.metrics = {키: {kind: sum|ratio, ...}}"""

    def __init__(self, all_entities: bool = False, use_kofia: bool = True, backtest: str | None = None):
        """all_entities=True: 비교 대상 27개사가 아니라 FISIS 증권사 전체(외국계 지점 포함)를 회사로 둔다(전체 리스트 탭용)."""
        got = load_frame(all_entities, use_kofia, backtest)
        if got is None:
            raise RuntimeError("증권사 final_df가 없어요")
        self.df, qcols, self.df_all, self.kofia_quarters = got
        self.cal = _calendar(qcols[0], qcols[-1])
        self.cal_i = np.array([int(c) for c in self.cal])
        self.names = [n for n, *_ in CO_LIST]
        self.code_of = {c: n for n, c, _, _ in CO_LIST}
        self.group_of = {n: g for n, _, g, _ in CO_LIST}
        self.fye = {n: f for n, _, _, f in CO_LIST}
        if all_entities:
            for code_, nm in self.df.drop_duplicates("금융회사코드", keep="last").set_index("금융회사코드")["금융회사명"].items():
                if code_ in self.code_of:
                    continue
                short = re.sub(r"\(주\)|주식회사|\s+", " ", str(nm)).strip()
                if short in self.group_of:
                    short = f"{short}({code_})"
                self.names.append(short)
                self.code_of[code_] = short
                self.group_of[short] = "비교제외"
                self.fye[short] = 12
        self.qcols = qcols
        self._cache = {}
        self.metrics: dict[str, dict] = {}
        self._build()
        if self.kofia_quarters and use_kofia and not backtest:
            kofia_fill.mask_unverified(self, SecData(all_entities, use_kofia=False),
                                       SecData(all_entities, backtest=(q := [c for c in self.qcols if c not in self.kofia_quarters][-1])), q)

    # ---- FISIS 행렬 (원 -> 억원)
    def g(self, table: str, code: str, item: str | None = None, scale: float = 1e8) -> pd.DataFrame:
        key = (table, code, item)
        if key not in self._cache:
            t = self.df[(self.df["통계표코드"].astype(str) == table) & (self.df["코드"] == code)]
            if item is not None:
                t = t[t["항목"] == item]
            m = t.groupby("금융회사코드")[self.qcols].first().rename(index=self.code_of)
            self._cache[key] = m.reindex(index=self.names, columns=self.cal)
        return self._cache[key] / scale

    def gs(self, table, codes, item=None):
        """여러 코드의 합(없는 값은 0으로 보되 전부 NaN이면 NaN)."""
        parts = [self.g(table, c, item) for c in codes]
        return sum(p.fillna(0) for p in parts).where(sum(p.notna().astype(int) for p in parts) > 0)

    def _months(self):
        """분기말 월 기준 결산월별 경과 개월(1~12)."""
        out = np.zeros((len(self.names), len(self.cal)))
        for i, n in enumerate(self.names):
            f = self.fye[n]
            for j, t in enumerate(self.cal_i):
                mm = t % 100
                k = (mm - f) % 12
                out[i, j] = 12 if k == 0 else k
        return pd.DataFrame(out, index=self.names, columns=self.cal)

    def _prev_fye(self, x: pd.DataFrame, months: pd.DataFrame) -> pd.DataFrame:
        """직전 결산 시점(= 해당 보고 시점에서 경과 개월만큼 이전 분기말) 값."""
        v, mo = x.to_numpy(), months.to_numpy()
        out = np.full(v.shape, np.nan)
        for j in range(v.shape[1]):
            src = j - (mo[:, j] / 3).astype(int)
            ok = src >= 0
            rows = np.where(ok)[0]
            out[rows, j] = v[rows, src[rows]]
        return pd.DataFrame(out, index=x.index, columns=x.columns)

    # ---- 지표
    def _build(self):
        g, gs = self.g, self.gs
        M = self.metrics
        months = self._months()
        ann = 12.0 / months

        def add_sum(key, d):
            M[key] = {"kind": "sum", "df": d}

        def add_ratio(key, num, den, mult=100.0):
            M[key] = {"kind": "ratio", "num": num, "den": den, "mult": mult}

        f0 = lambda x: x.fillna(0)

        # ================= 재무상태표 (SF303 자산 / SF304 부채·자본)
        A = lambda c: g("SF303", c, "금액")
        L = lambda c: g("SF304", c, "금액")
        asset = A("I")
        cash, dep, sec, deriv_a, loan = A("A01"), A("A02"), A("B"), A("C"), A("D")
        # 증권 구성 (측정범주별 보유현황 표를 유형별로 재분류)
        h1 = lambda c: g("SF017", c).fillna(0) + f0(g("SF018", c))   # 당기손익 + 기타포괄
        Zs = lambda x: x.where(sec.notna())
        sec_stock = h1("A1") + f0(h1("A2"))           # 주식 + 신주인수권증서/출자금
        sec_gov = h1("A3") + h1("A4") + f0(g("SF019", "A1")) + f0(g("SF019", "A2"))
        sec_cp = Zs(h1("A7"))
        sec_fund = Zs(h1("A6"))
        sec_fx = Zs(h1("A8"))
        sec_assoc = A("B04")
        sec_dlsec = A("B05")
        sec_etc = f0(h1("A9")) + f0(g("SF019", "A4"))
        sec_corp = sec - (f0(sec_stock) + f0(sec_gov) + f0(sec_cp) + f0(sec_fund) + f0(sec_fx) + f0(sec_assoc) + f0(sec_dlsec) + f0(sec_etc))
        # 대출채권 구성
        Z = lambda x, ref: x.fillna(0).where(ref.notna())   # 상위 항목이 있는 시점의 빈 하위 항목은 0
        ln_call = Z(f0(A("D01")) + f0(A("D03")), loan)
        ln_margin = Z(A("D02"), loan)
        ln_corp = sum(f0(A(c)) for c in ("D05", "D08", "D10", "D11", "D12", "D13", "D14", "D15"))   # 대출금+매입대출채권+부도채권·사모사채 등
        ln_jg = f0(A("D06")) + f0(A("D07"))
        ln_etc = f0(A("D04")) + f0(A("D09"))          # 대여금 + 대지급금
        ln_allow = loan - (f0(ln_call) + f0(ln_margin) + ln_corp + ln_jg + ln_etc)
        # 기타자산
        oth_a = asset - f0(cash) - f0(dep) - f0(sec) - f0(deriv_a) - f0(loan)
        oth_recv = A("H01")
        oth_allow = -A("H17")
        oth_etc = oth_a - f0(oth_recv) - f0(oth_allow)
        # 부채
        dep_l, dep_inv = L("A"), L("A01")
        borrow_real = sum(f0(L(c)) for c in ("B01", "B02", "B10", "B12", "B06", "B08"))
        lb = L("B")
        b_call, b_loan = Z(L("B01"), lb), Z(f0(L("B02")) + f0(L("B10")) + f0(L("B12")), lb)
        b_bond, b_sub = Z(L("B06"), lb), Z(L("B08"), lb)
        liab_tot = L("F")
        eq = L("L")
        ima = liab_tot - (f0(L("A")) + f0(L("B")) + f0(L("C")) + f0(L("D")) + f0(L("E")))
        ima = ima.where(ima.abs() >= 0.5, 0.0).where(liab_tot.notna())
        client_borrow = sum(f0(L(c)) for c in ("B03", "B04", "B05", "B11", "B13")) + f0(ima)
        add_sum("bs_cash", cash); add_sum("bs_dep", dep); add_sum("bs_sec", sec)
        add_sum("bs_sec_stock", sec_stock); add_sum("bs_sec_gov", sec_gov); add_sum("bs_sec_corp", sec_corp)
        add_sum("bs_sec_cp", sec_cp); add_sum("bs_sec_fund", sec_fund); add_sum("bs_sec_fx", sec_fx)
        add_sum("bs_sec_assoc", sec_assoc); add_sum("bs_sec_dlsec", sec_dlsec); add_sum("bs_sec_etc", sec_etc)
        add_sum("bs_deriv_a", deriv_a); add_sum("bs_loan", loan)
        add_sum("bs_ln_call", ln_call); add_sum("bs_ln_margin", ln_margin); add_sum("bs_ln_corp", ln_corp)
        add_sum("bs_ln_jg", ln_jg); add_sum("bs_ln_etc", ln_etc); add_sum("bs_ln_allow", ln_allow)
        add_sum("bs_oth_a", oth_a); add_sum("bs_oth_recv", oth_recv); add_sum("bs_oth_etc", oth_etc); add_sum("bs_oth_allow", oth_allow)
        # 자산·부채 구성 추이 / 단기 시장성 조달 차트용 (리서치 자료의 증권사 총자산·총부채·단기 시장성 조달 추이 양식)
        add_sum("bs_cashdep", (f0(cash) + f0(dep)).where(asset.notna()))
        add_sum("bs_fvpl", A("B01")); add_sum("bs_fvoci", A("B02"))
        add_sum("bs_oth5", asset - f0(cash) - f0(dep) - f0(A("B01")) - f0(A("B02")) - f0(loan))
        add_sum("bs_tl_borrow", b_call.fillna(0) + b_loan.fillna(0))                    # 차입금(콜머니 포함)
        add_sum("bs_tl_bond", b_bond.fillna(0) + b_sub.fillna(0))                        # 사채(후순위사채 포함)
        add_sum("bs_cb_note13", Z(L("B13"), lb))                                          # 발행어음(종합금융투자사업자 발행분)
        # CP/STB 근사 = 전자단기사채(사채 중) + 차입금 중 기타(CP 포함) - FISIS 부채현황(차입부채)
        cpstb = Z(f0(g("SF325", "A60")) + f0(g("SF325", "A24")), lb)
        add_sum("stm_cpstb", cpstb)
        add_ratio("stm_share", f0(L("B03")) + cpstb + f0(L("B13")) + f0(L("B01")), lb)   # 단기·시장성차입 ÷ 차입부채
        add_sum("bs_sec_allow", sec * 0)              # 증권의 '대손충당금 등' (엑셀 양식 유지용, 항상 0)
        add_sum("bs_asset", asset)
        add_sum("bs_dep_l", dep_l); add_sum("bs_dep_inv", dep_inv)
        add_sum("bs_borrow_real", borrow_real); add_sum("bs_b_call", b_call); add_sum("bs_b_loan", b_loan)
        add_sum("bs_b_bond", b_bond); add_sum("bs_b_sub", b_sub)
        add_sum("bs_client", client_borrow)
        add_sum("bs_cb_rp", Z(L("B03"), lb)); add_sum("bs_cb_sec", Z(L("B04"), lb)); add_sum("bs_cb_dls", Z(L("B05"), lb))
        add_sum("bs_cb_note", Z(f0(L("B13")) + f0(L("B11")), lb)); add_sum("bs_cb_ima", ima)
        oth_l = L("D") + f0(L("E"))                   # 기타부채 = 기타부채 + 요구불상환지분(상환우선주 등)
        add_sum("bs_deriv_l", L("C")); add_sum("bs_oth_l", oth_l)
        add_sum("bs_oth_l_pay", L("D05")); add_sum("bs_oth_l_etc", oth_l - f0(L("D05")))
        add_sum("bs_liab", liab_tot); add_sum("bs_equity", eq); add_sum("bs_capital", L("G")); add_sum("bs_total", L("M"))

        # ================= 손익계산서 (SF307)
        def flow(code, kind="당분기"):
            return g("SF307", code, kind)

        def P(code):
            return flow(code, "당분기")

        def Y(code):
            return flow(code, "누계")

        def build_is(F):
            """F: 코드 -> 해당 기간(당분기/누계) 금액."""
            a5, a78, a79 = f0(F("A5")), f0(F("A78")), f0(F("A79"))
            rev = F("A") - a5 - a78 - a79
            b5, b805, b806 = f0(F("B5")), f0(F("B805")), f0(F("B806"))
            cost = F("B") - f0(F("B7")) - b5 - b805 - b806
            prov = b5 + b805 + b806 - a5 - a78 - a79
            return {
                "rev": rev, "r_fee": F("A1"), "r_sec": F("A2"), "r_der": F("A3"),
                "r_int": rev - f0(F("A1")) - f0(F("A2")) - f0(F("A3")),
                "cost": cost, "c_fee": F("B1"), "c_sec": F("B2"), "c_der": F("B3"),
                "c_int": cost - f0(F("B1")) - f0(F("B2")) - f0(F("B3")),
                "net": rev - cost, "prov": prov, "sga": F("B7"), "op": F("C"),
                "nonop_r": F("D"), "nonop_c": F("E"), "pretax": F("F"), "ni": F("J"),
            }
        IS_q, IS_y = build_is(P), build_is(Y)
        # 순영업수익 부문별 구성(당분기, 리서치 자료 양식): 순영업수익 = 영업이익 + 판관비, 브로커리지 = 수탁수수료 - 매매수수료
        seg_total = P("C") + P("B7")
        seg = {
            "seg_brk": f0(P("A101")) - f0(P("B10")),
            "seg_ib": sum(f0(P(c)) for c in ("A102", "A103", "A107", "A108", "A111")),
        }
        seg["seg_wm"] = f0(P("A1")) - f0(P("B1")) - seg["seg_brk"] - seg["seg_ib"]
        seg["seg_int"] = f0(P("A4")) - f0(P("B4"))
        # 운용손익 = 증권 + 파생상품 + 공정가치금융상품 + 외환거래 손익
        seg["seg_fin"] = sum(f0(P(c)) for c in ("A2", "A3", "A6", "A8")) - sum(f0(P(c)) for c in ("B2", "B3", "B6", "B9"))
        seg["seg_etc"] = seg_total - sum(seg.values())
        for k, v in seg.items():
            add_sum(k, v.where(seg_total.notna()))
        add_ratio("seg_brk_share", seg["seg_brk"].where(seg_total.notna()), seg_total)
        names_is = {"rev": "is_rev", "r_fee": "is_r_fee", "r_sec": "is_r_sec", "r_der": "is_r_der", "r_int": "is_r_int",
                    "cost": "is_cost", "c_fee": "is_c_fee", "c_sec": "is_c_sec", "c_der": "is_c_der", "c_int": "is_c_int",
                    "net": "is_net", "prov": "is_prov", "sga": "is_sga", "op": "is_op", "nonop_r": "is_nonop_r",
                    "nonop_c": "is_nonop_c", "pretax": "is_pretax", "ni": "is_ni"}
        for k, key in names_is.items():
            add_sum(key, IS_q[k])
        # 연도(12월) 열용: 최근 4개 분기 합계
        for k, key in names_is.items():
            add_sum(key + "_ltm", self._ltm(IS_q[k]))
        self.IS_q, self.IS_y = IS_q, IS_y

        # ================= 수익성 (엑셀 정의: 누계를 연환산 / (직전 결산말 + 당기말) 평균)
        avg_a = (asset + self._prev_fye(asset, months)) / 2
        avg_e = (eq + self._prev_fye(eq, months)) / 2
        add_ratio("pf_roa", IS_y["ni"] * ann, avg_a)
        add_ratio("pf_roe", IS_y["ni"] * ann, avg_e)
        add_ratio("pf_sga", IS_y["sga"], IS_y["net"])
        add_sum("pf_avg_a", avg_a)
        net_y = IS_y["net"]
        add_sum("is_net_ytd", net_y)
        # 수익성 표용 누계(연초~해당 분기) 금액과 이익률(영업수익 대비)
        for k in ("rev", "cost", "op", "pretax", "ni"):
            add_sum(f"is_{k}_ytd", IS_y[k])
        add_ratio("pf_opm", IS_y["op"], IS_y["rev"])
        add_ratio("pf_ptm", IS_y["pretax"], IS_y["rev"])
        add_ratio("pf_ntm", IS_y["ni"], IS_y["rev"])
        # 영업순수익 점유율 분모 = FISIS 증권사 전체(외국계 지점 포함) 영업순수익(누계) 합계 (엑셀 정의)
        def _tot(code, item="누계"):
            t = self.df_all[(self.df_all["코드"] == code) & (self.df_all["항목"] == item)].groupby("금융회사코드")[self.qcols].first()
            return t.sum(min_count=1).reindex(self.cal) / 1e8
        z0 = lambda x: x.fillna(0)

        def _net_all(item):
            return ((_tot("A", item) - z0(_tot("A5", item)) - z0(_tot("A78", item)) - z0(_tot("A79", item)))
                    - (_tot("B", item) - z0(_tot("B7", item)) - z0(_tot("B5", item)) - z0(_tot("B805", item)) - z0(_tot("B806", item))))
        M["pf_share"] = {"kind": "share", "df": net_y, "total": _net_all("누계")}
        M["pf_share_q"] = {"kind": "share", "df": IS_q["net"], "total": _net_all("당분기")}
        # 수익성 차트용 분기 개별 / 4분기 누적 이익률
        l_rev, l_net, l_op, l_ni = (self._ltm(IS_q[k]) for k in ("rev", "net", "op", "ni"))
        add_ratio("pf_netm_q", IS_q["net"], IS_q["rev"]); add_ratio("pf_netm_4", l_net, l_rev)
        add_ratio("pf_opm_q", IS_q["op"], IS_q["rev"]); add_ratio("pf_opm_4", l_op, l_rev)
        add_ratio("pf_ptm_q", IS_q["pretax"], IS_q["rev"])
        add_ratio("pf_ntm_q", IS_q["ni"], IS_q["rev"]); add_ratio("pf_ntm_4", l_ni, l_rev)
        add_ratio("pf_sga_q", IS_q["sga"], IS_q["net"])
        # 영업순수익 대비 비중 (참고)
        self.months, self.ann = months, ann

        # 총자산 대비 손익 구성 (분기 연율화, 분기 평잔은 직전 분기말 평균)
        avg_q = (asset + asset.shift(1, axis=1)) / 2
        q_ann = 4.0
        add_ratio("dc_fee", (f0(IS_q["r_fee"]) - f0(IS_q["c_fee"])) * q_ann, avg_q)
        add_ratio("dc_sec", (f0(IS_q["r_sec"]) - f0(IS_q["c_sec"])) * q_ann, avg_q)
        add_ratio("dc_der", (f0(IS_q["r_der"]) - f0(IS_q["c_der"])) * q_ann, avg_q)
        add_ratio("dc_int", (f0(IS_q["r_int"]) - f0(IS_q["c_int"])) * q_ann, avg_q)
        add_ratio("dc_sga", -f0(IS_q["sga"]) * q_ann, avg_q)
        add_ratio("dc_prov", -f0(IS_q["prov"]) * q_ann, avg_q)
        add_ratio("dc_roa_q", IS_q["ni"] * q_ann, avg_q)
        add_ratio("pf_roa_q", IS_q["ni"] * q_ann, avg_q)                                   # 분기 개별(연율화)
        add_ratio("pf_roe_q", IS_q["ni"] * q_ann, (eq + eq.shift(1, axis=1)) / 2)
        asset4 = asset.shift(4, axis=1)
        add_ratio("bs_asset_yoy", asset - asset4, asset4)
        ni4 = self._ltm(IS_q["ni"])
        add_ratio("pf_roa_ltm", ni4, (asset.T.rolling(5, min_periods=5).mean().T))

        # ================= 자산건전성 (SF311 V '계')
        def Vt(item):
            return g("SF311", "V", item)
        total_ast = Vt("합계")
        below = f0(Vt("고정")) + f0(Vt("회수의문")) + f0(Vt("추정손실"))
        below = below.where(total_ast.notna())
        watch = f0(Vt("요주의")) + below
        watch = watch.where(total_ast.notna())
        # 대손충당금: 대출채권 + 기타자산 + 증권 + CMA운용자산(종금) + 리스자산(종금)
        allow = sum((f0(A(c)) for c in ("D16", "H17", "B06", "F05", "G03")), 0)
        allow = allow.where(asset.notna())
        # 자산 종류별: 분류대상 합계 / 고정이하(고정+회수의문+추정손실) / 요주의이하(요주의+고정이하) 금액
        for c in AH_CODES:
            tot_c = g("SF311", c, "합계")
            sub_c = (f0(g("SF311", c, "고정")) + f0(g("SF311", c, "회수의문")) + f0(g("SF311", c, "추정손실"))).where(tot_c.notna())
            wat_c = (f0(g("SF311", c, "요주의")) + sub_c).where(tot_c.notna())
            add_sum(f"ah_{c}_tot", tot_c); add_sum(f"ah_{c}_sub", sub_c); add_sum(f"ah_{c}_wat", wat_c)
        add_sum("aq_total", total_ast); add_sum("aq_watch", watch); add_sum("aq_sub", below); add_sum("aq_allow", allow)
        add_ratio("aq_watch_r", watch, total_ast)
        add_ratio("aq_sub_r", below, total_ast)
        add_ratio("aq_nwatch", watch - allow, eq)
        add_ratio("aq_nsub", below - allow, eq)
        add_ratio("aq_cov", allow, below)

        # ================= 자본적정성 (연결기준 순자본비율 SF408 2016.03~, 개별기준 SF308 2015.03~)
        ncap = g("SF408", "A").combine_first(g("SF308", "A"))
        risk = g("SF408", "B").combine_first(g("SF308", "B"))
        req = g("SF408", "D").combine_first(g("SF308", "D"))
        add_sum("cp_ncap", ncap); add_sum("cp_risk", risk); add_sum("cp_req", req)
        add_ratio("cp_ncr", ncap - risk, req)
        add_sum("cp_surplus", ncap - risk)                  # 잉여자본(= 영업용순자본 - 총위험액)
        add_ratio("cp_ncapr", ncap, risk)                   # 영업용순자본비율(= 영업용순자본 ÷ 총위험액)
        lev_a, lev_e = g("SF331", "A"), g("SF331", "B")
        add_ratio("cp_lev", lev_a, lev_e, mult=1.0)
        add_sum("cp_lev_a", lev_a); add_sum("cp_lev_e", lev_e)

        # ================= 유동성 (SF209)
        la, lb = g("SF209", "A"), g("SF209", "B")
        add_sum("lq_assets", la); add_sum("lq_liab", lb); add_sum("lq_gap", la - lb)
        add_ratio("lq_ratio", la, lb)

        # ================= 파생결합증권 (FISIS: 재무상태표상 잔액)
        add_sum("dr_asset", sec_dlsec); add_sum("dr_sold", L("B05"))


    def _ltm(self, flow: pd.DataFrame) -> pd.DataFrame:
        """최근 4개 분기 합(4개 모두 값이 있을 때만)."""
        f = flow.to_numpy()
        out = np.full(f.shape, np.nan)
        for j in range(3, f.shape[1]):
            w = f[:, j - 3:j + 1]
            ok = ~np.isnan(w).any(axis=1)
            out[ok, j] = w[ok].sum(axis=1)
        return pd.DataFrame(out, index=flow.index, columns=flow.columns)

    # ---- 회사 / 업권 / Peer 시계열
    def payload(self) -> dict:
        names = self.names
        grp = {g_: [n for n in names if self.group_of[n] == g_] for g_ in GROUPS}
        size_codes = size_class_codes()
        size_grp = {lab: [n for n in names if next((c for c, nm in self.code_of.items() if nm == n), None) in size_codes[lab]]
                    for lab in SIZE_LABELS}
        size_grp = {lab: m for lab, m in size_grp.items() if m}
        # 유효등급 보유 = 전체 리스트 탭에서 대형 또는 중소형에 ○인 회사(합집합)
        union = [n for n in names if any(n in m for m in size_grp.values())]
        size_grp = {"유효등급 보유": union, **size_grp}
        grp.update(size_grp)
        agg_names = list(names)   # 업권 전체 = FISIS 증권사 전체(외국계 지점 포함)
        live = self.metrics["bs_asset"]["df"][self.cal[-1]].notna()   # 회사 선택 목록은 최근 분기 자산이 있는 현존 회사만
        series: dict[str, dict] = {c: {} for c in names + [ALL_LABEL] + GROUPS + list(size_grp)}

        def to_list(row):
            return [None if (v is None or not np.isfinite(v)) else round(float(v), 3) for v in row]

        for key, m in self.metrics.items():
            kind = m["kind"]
            if kind == "company":
                per, aggs = m["df"].reindex(names), {}
            elif kind == "sum":
                per = m["df"].reindex(names)
                aggs = {ALL_LABEL: per.loc[agg_names].sum(min_count=1)}
                for g_, cs in grp.items():
                    aggs[g_] = per.loc[cs].sum(min_count=1)
            elif kind == "share":   # 업권 합계 대비 점유율(%)
                per0 = m["df"].reindex(names)
                tot = m["total"]
                per = per0.div(tot, axis=1) * 100
                aggs = {}
                for g_, cs in grp.items():
                    aggs[g_] = per0.loc[cs].sum(min_count=1) / tot * 100
                aggs[ALL_LABEL] = per0.loc[agg_names].sum(min_count=1) / tot * 100
            else:
                num, den = m["num"].reindex(names), m["den"].reindex(names)
                ok = num.notna() & den.notna() & (den != 0)
                per = (num / den.where(den != 0)) * m["mult"]
                aggs = {ALL_LABEL: (num.loc[agg_names].where(ok.loc[agg_names]).sum(min_count=1)
                                    / den.loc[agg_names].where(ok.loc[agg_names]).sum(min_count=1) * m["mult"])}
                for g_, cs in grp.items():
                    aggs[g_] = (num.loc[cs].where(ok.loc[cs]).sum(min_count=1)
                                / den.loc[cs].where(ok.loc[cs]).sum(min_count=1) * m["mult"])
            ah = key.startswith("ah_")      # 자산 종류별 금액은 한 번도 값이 없는(전부 0) 회사 시리즈를 내장하지 않음(용량)
            for c in names:
                vals = to_list(per.loc[c].to_numpy())
                if any(v is not None and (v != 0 or not ah) for v in vals):
                    series[c][key] = vals
            for lab, agg in aggs.items():
                vals = to_list(agg.to_numpy())
                if any(v is not None and (v != 0 or not ah) for v in vals):
                    series[lab][key] = vals

        # 국내 증권사 전체(외국계 제외) - 부문별 구성 차트 전용(회사 선택 목록·다른 차트에는 쓰지 않음)
        dom = [n for n in names if not FOREIGN_RE.search(n)]
        total_dom = sum(self.metrics[k]["df"].reindex(names).loc[dom].sum(min_count=1) for k in SEG_KEYS)
        domestic = {k: to_list(self.metrics[k]["df"].reindex(names).loc[dom].sum(min_count=1).to_numpy()) for k in SEG_KEYS}
        brk = self.metrics["seg_brk"]["df"].reindex(names).loc[dom].sum(min_count=1)
        domestic["seg_brk_share"] = to_list((brk / total_dom.where(total_dom != 0) * 100).to_numpy())

        asset_latest = self.metrics["bs_asset"]["df"][self.cal[-1]].fillna(0)
        companies_sorted = sorted([n for n in names if live.get(n, False)], key=lambda c: -asset_latest.get(c, 0))
        keep = set(companies_sorted) | {ALL_LABEL} | set(size_grp)
        series = {k: v for k, v in series.items() if k in keep}
        series[DOMESTIC_LABEL] = domestic
        size_grp = {lab: [n for n in m if n in keep] for lab, m in size_grp.items()}
        return {
            "quarters": [format_ym(int(q)) for q in self.cal],
            "allLabel": ALL_LABEL,
            "groups": list(size_grp),      # 비교선: 증권사 전체 + 유효등급 보유 / 대형 / 중소형
            "ratedLabel": "",
            "companies": list(size_grp) + companies_sorted,      # 회사 선택 목록에는 '증권사 전체'를 두지 않음
            "rated": list(size_grp) + companies_sorted,
            "baseGroup": BASE_GROUP,       # 기본 선택(회사별 막대·표·자산 종류별 비교의 기준)
            "members": size_grp,
            "series": {k: v for k, v in series.items() if v},
        }


def build_list_rows() -> list[dict]:
    """FISIS 증권사 전체(최근 분기 자산이 있는 현존 회사)의 총자산·자기자본·ROA (전체 리스트 탭용)."""
    sd = SecData(all_entities=True)
    last = sd.cal[-1]

    def val(key):
        m = sd.metrics[key]
        if m["kind"] == "sum":
            return m["df"][last]
        return m["num"][last] / m["den"][last].where(m["den"][last] != 0) * m["mult"]

    asset, eq, roa = val("bs_asset"), val("bs_equity"), val("pf_roa")
    code_by = {n: c for c, n in sd.code_of.items()}
    rows = []
    for n in sd.names:
        a = asset.get(n)
        if a is None or not np.isfinite(a) or a <= 0:
            continue
        pick = lambda x: None if x is None or not np.isfinite(x) else float(x)
        rows.append({"name": n, "code": int(code_by[n]), "asset": pick(a), "equity": pick(eq.get(n)), "roa": pick(roa.get(n))})
    return rows, format_ym(int(last))


def build_sec_payload() -> dict | None:
    if latest_final_df_path(SECTOR) is None:
        return None
    return SecData(all_entities=True).payload()


if __name__ == "__main__":
    p = build_sec_payload()
    print(len(p["quarters"]), p["quarters"][0], p["quarters"][-1], len(p["series"]), len(p["companies"]))
