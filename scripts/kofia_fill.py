"""FISIS에 아직 없는 분기를 금융투자협회 공시(data/kofia)로 채운다.

FISIS와 협회는 같은 업무보고서를 쓰므로, 두 곳에 모두 있는 분기의 값을 대조하면 FISIS의 (통계표, 코드, 항목)이 협회의
어느 계정인지 알 수 있다. 값이 정확히 일치한 항목만 새 분기에 채우고 나머지는 비워 둔다(추정값을 만들지 않음).
  - 잔액·누계: 협회 값 그대로
  - 손익 '당분기': 협회 누계에서 같은 회계연도의 직전 분기 누계를 뺀 값
FISIS가 그 분기를 올리면 final_df에 컬럼이 생기므로 자동으로 FISIS 값이 쓰인다.
"""
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

KOFIA_DIR = Path(__file__).resolve().parent.parent / "data" / "kofia"
KOFIA_SECTOR = {"증권사": "증권", "자산운용사": "자산운용", "부동산신탁": "신탁업"}
LEARN_QUARTERS = 3          # 대조에 쓰는 최근 분기 수
TOL = 1.5                   # 원 단위 허용 오차
MIN_AMOUNT = 100_000        # 이 금액(원) 이상인 값으로만 계정을 찾음


def quarters_available() -> list[str]:
    return sorted(p.name[:6] for p in KOFIA_DIR.glob("2*.csv.gz"))


@lru_cache(maxsize=None)
def _raw(ym: str) -> pd.DataFrame:
    d = pd.read_csv(KOFIA_DIR / f"{ym}.csv.gz", dtype={"계정": str, "회사코드": str, "결산월": str})
    d["값"] = pd.to_numeric(d["값"], errors="coerce")
    return d


def _wide(ym: str, ksec: str) -> pd.DataFrame:
    """계정 x 회사. 그 분기에 공시한 회사의 빠진 계정은 0(협회 파일은 0을 생략)."""
    d = _raw(ym)
    d = d[d["업권"] == ksec]
    return d.pivot_table(index="계정", columns="회사코드", values="값", aggfunc="first").fillna(0.0)


def _norm(name: str) -> str:
    return re.sub(r"\(.*?\)|주식회사|㈜|\s", "", str(name)).upper().replace("디비", "DB")


def _match_companies(df: pd.DataFrame, ksec: str, ym: str) -> dict:
    """FISIS 금융회사코드 -> 협회 회사코드 (이름, 안 되면 값 겹침)."""
    k = _raw(ym)
    k = k[k["업권"] == ksec]
    by_name = {_norm(n): c for c, n in k[["회사코드", "회사명"]].drop_duplicates().values}
    kvals = {c: set(g[g.abs() > 1e8]) for c, g in k.groupby("회사코드")["값"]}
    out = {}
    live = df[df[ym].notna()].drop_duplicates("금융회사코드")[["금융회사코드", "금융회사명"]]
    for code, name in live.values:
        if _norm(name) in by_name:
            out[code] = by_name[_norm(name)]
            continue
        vals = {v for v in df.loc[df["금융회사코드"] == code, ym].dropna() if abs(v) > 1e8}
        if not vals or not kvals:
            continue
        best = max(kvals, key=lambda c: len(vals & kvals[c]))
        if len(vals & kvals[best]) >= 3:
            out[code] = best
    return out


def fill(df: pd.DataFrame, qcols: list[str], sector: str, upto: str | None = None) -> tuple[pd.DataFrame, list[str]]:
    """final_df(값 컬럼은 숫자)에 협회에만 있는 분기 컬럼을 붙여서 돌려준다. (df, 추가한 분기들)"""
    ksec = KOFIA_SECTOR.get(sector)
    avail = quarters_available()
    new = [q for q in avail if q > max(qcols) and (upto is None or q <= upto)]
    learn = [q for q in avail if q in qcols][-LEARN_QUARTERS:]
    if not ksec or not new or not learn:
        return df, []

    fmap = _match_companies(df, ksec, learn[-1])
    comps = list(fmap)
    item = df["항목"].fillna("").astype(str)
    keys = pd.MultiIndex.from_arrays([df["통계표코드"].astype(str), df["코드"].astype(str), item], names=["t", "c", "i"])
    sub = df[df["금융회사코드"].isin(comps)].copy()
    sub["_i"] = sub["항목"].fillna("").astype(str)
    piv = sub.pivot_table(index=["통계표코드", "코드", "_i"], columns="금융회사코드", values=learn, aggfunc="first")
    cols = pd.MultiIndex.from_product([learn, comps])
    Fm = piv.reindex(columns=cols).to_numpy(float)

    wides = {q: _wide(q, ksec) for q in learn}
    accounts = sorted(set().union(*[set(w.index) for w in wides.values()]))
    Km = np.hstack([wides[q].reindex(index=accounts, columns=[fmap[c] for c in comps]).fillna(0.0).to_numpy() for q in learn])

    mapping = {}
    for i, key in enumerate(piv.index):
        v = Fm[i]
        ok = ~np.isnan(v)
        nz = ok & (np.abs(np.nan_to_num(v)) >= MIN_AMOUNT)    # 비율·건수는 대조 대상이 아님 (작은 값은 협회의 0과 '일치'해 버림)
        if nz.sum() < 3 or key[2] == "당분기":
            continue
        nz_hit = (np.abs(Km[:, nz] - v[nz]) <= TOL).mean(axis=1)
        all_hit = (np.abs(Km[:, ok] - v[ok]) <= TOL).mean(axis=1)
        j = int(np.lexsort((all_hit, nz_hit))[-1])
        last = slice(len(comps) * (len(learn) - 1), None)                 # 대조 분기 중 가장 최근 것
        recent_ok, recent_nz = ok[last], nz[last]
        recent_exact = recent_nz.sum() >= 3 and (np.abs(Km[j, last][recent_ok] - v[last][recent_ok]) <= TOL).all()
        if (nz_hit[j] >= 0.95 and all_hit[j] >= 0.98) or (recent_exact and nz_hit[j] >= 0.9):
            mapping[key] = accounts[j]

    # 값이 없어서 대조 못 한 (항상 0인) 행은 0으로 둔다
    zero_keys = {key for i, key in enumerate(piv.index) if not (np.nan_to_num(Fm[i]) != 0).any() and (~np.isnan(Fm[i])).any()}

    out = df.copy()
    allq = {q: _wide(q, ksec) for q in avail}
    fye = {c: int(re.sub(r"\D", "", str(m)) or 12) for c, m in _raw(learn[-1])[["회사코드", "결산월"]].drop_duplicates("회사코드").values}
    row_t = out["통계표코드"].astype(str).to_numpy()
    row_c = out["코드"].astype(str).to_numpy()
    row_i = item.to_numpy()
    row_co = out["금융회사코드"].map(fmap).to_numpy()

    for q in new:
        cur = allq[q]
        prev_q = avail[avail.index(q) - 1] if avail.index(q) > 0 else None
        month = int(q[4:])
        col = np.full(len(out), np.nan)
        for r in range(len(out)):
            co = row_co[r]
            if not isinstance(co, str) or co not in cur.columns:
                continue
            kind = row_i[r]
            look = (row_t[r], row_c[r], "누계" if kind == "당분기" else kind)
            acct = mapping.get(look)
            if acct is None:
                if look in zero_keys:
                    col[r] = 0.0
                continue
            v = cur[co].get(acct, 0.0)
            if kind == "당분기":
                elapsed = (month - fye.get(co, 12)) % 12 or 12        # 회계연도 시작부터 지난 개월
                if elapsed > 3:                                        # 첫 분기가 아니면 직전 누계를 뺀다
                    p = allq.get(prev_q)
                    if p is None or co not in p.columns:
                        continue
                    v = v - p[co].get(acct, 0.0)
            col[r] = v
        out[q] = col
    return out, new


def fill_frame(df: pd.DataFrame, sector: str) -> pd.DataFrame:
    """분기 컬럼(YYYYMM)이 있는 final_df를 받아, 협회에만 있는 분기를 붙여서 돌려준다."""
    qcols = [c for c in df.columns if re.fullmatch(r"\d{6}", str(c))]
    if sector not in KOFIA_SECTOR or not qcols or not any(q > max(qcols) for q in quarters_available()):
        return df
    df = df.copy()
    df[qcols] = df[qcols].apply(pd.to_numeric, errors="coerce")
    return fill(df, qcols, sector)[0]


def pending_quarters(sector: str, path: str | None) -> list[str]:
    """이 업권 페이지에서 협회 공시로 채워지는 분기."""
    if sector not in KOFIA_SECTOR or not path:
        return []
    m = re.search(r"_(\d{6})\.csv", path)
    return [q for q in quarters_available() if m and q > m.group(1)]


def mask_unverified(target, real, test, check_q: str) -> None:
    """협회로 채운 분기는, check_q를 같은 방식으로 다시 만들었을 때(test) FISIS 값(real)과 일치한 지표만 남긴다."""
    def value(m):
        if m["kind"] == "ratio":
            return (m["num"][check_q] / m["den"][check_q].where(m["den"][check_q] != 0)) * m["mult"]
        return m["df"][check_q]
    target.verified = set()
    for key, m in real.metrics.items():
        if m["kind"] == "company":
            continue
        a, b = value(m), value(test.metrics[key])
        ok = a.notna()
        if not ok.any():
            continue
        tol = np.maximum(a[ok].abs() * 0.005, 0.05)
        hit = ((b[ok] - a[ok]).abs() <= tol).mean()
        total = abs(b[ok].sum(min_count=1) - a[ok].sum()) <= max(abs(a[ok].sum()) * 0.01, 1.0)
        if hit >= 0.95 and (total or m["kind"] == "ratio"):
            target.verified.add(key)
    for key, m in target.metrics.items():
        if key in target.verified:
            continue
        for part in ("df", "num", "den", "total"):
            if m.get(part) is None:
                continue
            x = m[part].copy()
            if isinstance(x, pd.Series):
                x[x.index.isin(target.kofia_quarters)] = np.nan
            else:
                x[[c for c in target.kofia_quarters if c in x.columns]] = np.nan
            m[part] = x
