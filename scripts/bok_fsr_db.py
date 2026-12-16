"""한국은행 금융안정보고서 '그림 데이터' 엑셀(보고서별 1개, 시트 = 그림 1개)을 모아 SQLite DB 하나로 만든다.

    python scripts/bok_fsr_db.py            # bok_fsr/raw/*.xlsx -> bok_fsr/bok_fsr.db
    python scripts/bok_fsr_db.py --download # 한국은행 홈페이지에서 새 보고서 엑셀을 받고 DB 갱신

엑셀 한 시트의 모양: 1행 '<절> 그림 제목', 2행 '자료 : 출처', 그 아래에 '항목' 행(계열 이름)과 '단위' 행, 이어서 값.
한 시트에 표가 가로로 여러 개 나란히 있을 수 있어서(왼쪽부터 각각 '항목' 열로 시작) 표마다 따로 읽는다.
값은 긴 형태(tidy)로 풀어서 observations 표에 넣고, 같은 그림·계열·시점이 여러 보고서에 겹치면 최신 보고서 값을 쓰는 latest 뷰를 따로 둔다.
"""
import argparse
import datetime as dt
import html
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "bok_fsr" / "raw"
DB = ROOT / "bok_fsr" / "bok_fsr.db"
BASE = "https://www.bok.or.kr"
LIST_URL = BASE + "/portal/singl/newsData/listCont.do"
VIEW_URL = BASE + "/portal/bbs/P0000593/view.do?nttId={ntt}&menuNo=200068&depth2=200699&depth3=200068&depth=200068&programType=newsData&oldMenuNo=200068"
UA = {"User-Agent": "Mozilla/5.0"}


# ------------------------------------------------------------------ 다운로드
def _get(url: str, data: bytes | None = None) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url.replace(" ", "%20"), data=data, headers=UA), timeout=120).read()


def list_reports() -> list[tuple[str, str]]:
    q = urllib.parse.urlencode({"pageIndex": 1, "targetDepth": 3, "menuNo": 200068, "syncMenuChekKey": 1, "searchCnd": 1, "searchKwd": "",
                                "depth2": 200699, "depth3": 200068, "sort": 1, "pageUnit": 100, "date": "", "sdate": "", "edate": ""})
    s = _get(LIST_URL + "?" + q).decode("utf-8", "replace")
    out = []
    for m in re.finditer(r'<a[^>]+href="[^"]*view\.do\?nttId=(\d+)[^"]*"[^>]*>(.*?)</a>', s, re.S):
        title = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", m.group(2))).strip().replace("공지사항 --> ", "")
        out.append((m.group(1), title))
    return out


def download_new() -> int:
    """아직 없는 보고서의 그림 데이터 엑셀을 받는다. 받은 파일 수를 돌려준다."""
    RAW.mkdir(parents=True, exist_ok=True)
    have = {p.stem.split("_")[-1] for p in RAW.glob("FSR_*.xlsx")}
    n = 0
    for ntt, title in list_reports():
        if ntt in have:
            continue
        s = _get(VIEW_URL.format(ntt=ntt)).decode("utf-8", "replace")
        date = re.search(r"등록일[^0-9]*(\d{4})[.\-](\d{2})[.\-](\d{2})", re.sub(r"<[^>]+>", " ", s))
        files = [(html.unescape(m.group(1)), re.sub(r"\s+", " ", re.sub("<[^>]+>", "", m.group(2))).strip())
                 for m in re.finditer(r'href="([^"]+\.xlsx?[^"]*)"[^>]*>(.*?)</a>', s, re.S)]
        files = [f for f in files if f[1].lower().endswith((".xlsx", ".xls"))]
        if not files or not date:
            continue
        dest = RAW / f"FSR_{''.join(date.groups())}_{ntt}.xlsx"
        dest.write_bytes(_get(urllib.parse.urljoin(BASE, files[0][0])))
        print("받음:", dest.name, title)
        n += 1
        time.sleep(0.5)
    return n


# ------------------------------------------------------------------ 시점 해석
def parse_period(v):
    """(원래 표기, ISO 날짜 또는 None, 주기 D/M/Q/H/A 또는 '') 로 돌려준다. 날짜는 해당 기간의 말일."""
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d"), v.date().isoformat(), "D"
    if isinstance(v, dt.date):
        return v.isoformat(), v.isoformat(), "D"
    if isinstance(v, (int, float)):
        if float(v).is_integer() and 1900 <= v <= 2100:
            return str(int(v)), f"{int(v)}-12-31", "A"
        v = str(v)
    t = str(v).strip()
    t0 = t
    t = t.replace(" ", "").replace("말", "").replace("월", "")

    def eom(y, mth):
        d = dt.date(y, mth, 1)
        nxt = dt.date(y + (mth == 12), mth % 12 + 1, 1)
        return (nxt - dt.timedelta(days=1)).isoformat()

    m = re.fullmatch(r"(\d{4})\.(\d{1,2})/4", t)          # 2024.1/4
    if m:
        return t0, eom(int(m[1]), int(m[2]) * 3), "Q"
    m = re.fullmatch(r"(\d{4})\.(\d)Q", t) or re.fullmatch(r"(\d{4})Q(\d)", t)
    if m:
        return t0, eom(int(m[1]), int(m[2]) * 3), "Q"
    m = re.fullmatch(r"(\d{4})\.(\d)/2|(\d{4})\.([12])H|(\d{4})H([12])", t)
    if m:
        g = [x for x in m.groups() if x]
        return t0, eom(int(g[0]), int(g[1]) * 6), "H"
    m = re.fullmatch(r"(\d{4})\.?(상|하)(?:반기)?", t)
    if m:
        return t0, eom(int(m[1]), 6 if m[2] == "상" else 12), "H"
    m = re.fullmatch(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", t)   # 2024.1.2
    if m:
        try:
            return t0, dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat(), "D"
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{4})[.\-](\d{1,2})", t)            # 2024.1 / 2024-01
    if m and 1 <= int(m[2]) <= 12:
        return t0, eom(int(m[1]), int(m[2])), "M"
    m = re.fullmatch(r"(\d{4})\.?(?:년)?", t)
    if m:
        return t0, f"{m[1]}-12-31", "A"
    m = re.fullmatch(r"(\d{2})\.(\d{1,2})", t)               # 08.1 (두 자리 연도)
    if m and 1 <= int(m[2]) <= 12:
        y = 2000 + int(m[1])
        return t0, eom(y, int(m[2])), "M"
    return t0, None, ""


# ------------------------------------------------------------------ 시트 해석
def _clean(x):
    if x is None:
        return ""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return re.sub(r"\s+", " ", str(x)).strip()


def parse_title(raw: str) -> tuple[str, str]:
    m = re.match(r"\s*<([^>]+)>\s*(.*)", raw or "", re.S)
    if m:
        return _clean(m[1]), _clean(m[2])
    return "", _clean(raw)


def parse_sheet(ws):
    """시트 하나 -> (절, 제목, 출처, 표 목록). 표: {'sub': 위쪽 제목, 'cols': [(열 번호, 계열 이름, 단위)], 'rows': [(시점 표기, 값 목록)]}"""
    rows = []
    for r in ws.iter_rows(values_only=True):
        r = list(r)
        while r and (r[-1] is None or r[-1] == ""):
            r.pop()
        rows.append(r)
    if not rows:
        return None
    section, title = parse_title(rows[0][0] if rows[0] else "")
    source = ""
    for r in rows[1:4]:
        if r and isinstance(r[0], str) and r[0].strip().startswith("자료"):
            source = _clean(r[0]).lstrip("자료 :：").strip()
            break
    get = lambda r, c: rows[r][c] if r < len(rows) and c < len(rows[r]) else None
    tables = []
    for ri, r in enumerate(rows):
        starts = [c for c, v in enumerate(r) if _clean(v) == "항목"]
        if not starts:
            continue
        for si, c0 in enumerate(starts):
            c1 = starts[si + 1] if si + 1 < len(starts) else max(len(r), max((len(x) for x in rows[ri:ri + 3]), default=0))
            cols = []
            for c in range(c0 + 1, c1):
                nm = _clean(get(ri, c))
                if nm:
                    cols.append((c, nm, _clean(get(ri + 1, c)) if _clean(get(ri + 1, c0)) == "단위" else ""))
            # 위쪽 제목(병합 셀이라 첫 칸에만 값이 있다)
            sub = ""
            for c in range(c0, c1):
                v = _clean(get(ri - 1, c)) if ri >= 1 else ""
                if v:
                    sub = v
                    break
            data_r = ri + 2 if _clean(get(ri + 1, c0)) == "단위" else ri + 1
            body = []
            rr = data_r
            while rr < len(rows):
                lab = get(rr, c0)
                if _clean(lab).startswith("차례로") or _clean(lab) == "항목":
                    break
                vals = [get(rr, c) for c, _, _ in cols]
                if _clean(lab) == "" and all(_clean(v) == "" for v in vals):
                    break
                body.append((lab if lab is not None else "", vals))
                rr += 1
            if cols and body:
                tables.append({"sub": sub, "cols": cols, "rows": body})
    if not tables:
        tables = parse_headerless(rows, get)
    return section, title, source, tables


def _is_unit_row(r):
    cells = [_clean(x) for x in r if _clean(x)]
    return bool(cells) and all(isinstance(x, str) and len(x) <= 14 for x in r if _clean(x)) and not any(re.fullmatch(r"-?[\d.]+", c) for c in cells)


def parse_headerless(rows, get):
    """'항목' 글자가 없는 시트: [위 제목] / 계열 이름 / 단위 / 값... 모양. 빈 열로 나뉜 블록마다 한 표."""
    tables = []
    ri = 2
    while ri + 2 < len(rows):
        names, units, first = rows[ri], rows[ri + 1], rows[ri + 2]
        has_num = any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in first)
        if names and units and has_num and sum(1 for x in names if _clean(x)) >= 1 and _is_unit_row(units) and all(isinstance(x, str) for x in names if _clean(x)):
            width = max(len(names), len(units), len(first))
            nonblank = [any(_clean(get(r, c)) for r in (ri, ri + 1, ri + 2)) for c in range(width)]
            blocks, c = [], 0
            while c < width:
                if nonblank[c]:
                    c1 = c
                    while c1 < width and nonblank[c1]:
                        c1 += 1
                    blocks.append((c, c1))
                    c = c1
                else:
                    c += 1
            for c0, c1 in blocks:
                lab_col = c0 if not _clean(get(ri, c0)) else None   # 시점 열은 계열 이름이 비어 있다
                cols = [(c, _clean(get(ri, c)), _clean(get(ri + 1, c))) for c in range(c0, c1) if c != lab_col and _clean(get(ri, c))]
                sub = ""
                for rr in (ri - 1, ri - 2):
                    if rr >= 2:
                        sub = next((_clean(get(rr, c)) for c in range(c0, c1) if _clean(get(rr, c))), "")
                        if sub:
                            break
                body, rr = [], ri + 2
                while rr < len(rows):
                    lab = get(rr, lab_col) if lab_col is not None else ""
                    vals = [get(rr, c) for c, _, _ in cols]
                    if _clean(lab).startswith("차례로"):
                        break
                    if _clean(lab) == "" and all(_clean(v) == "" for v in vals):
                        break
                    body.append((lab if lab is not None else "", vals))
                    rr += 1
                if cols and body:
                    tables.append({"sub": sub, "cols": cols, "rows": body})
            break
        ri += 1
    return tables


# ------------------------------------------------------------------ DB
SCHEMA = """
CREATE TABLE reports (report_id TEXT PRIMARY KEY, report_date TEXT, title TEXT, file TEXT);
CREATE TABLE figures (fig_id INTEGER PRIMARY KEY, report_id TEXT, sheet TEXT, section TEXT, title TEXT, source TEXT, panel INTEGER, panel_title TEXT);
CREATE TABLE observations (fig_id INTEGER, series TEXT, unit TEXT, period_label TEXT, period_date TEXT, freq TEXT, value REAL, text_value TEXT);
CREATE INDEX ix_obs_fig ON observations(fig_id);
CREATE INDEX ix_obs_series ON observations(series);
CREATE INDEX ix_fig_title ON figures(title);
"""

VIEWS = """
-- 같은 그림 제목·표 제목·계열·시점이 여러 보고서에 겹치면 가장 최신 보고서의 값만 남긴다.
CREATE VIEW latest AS
SELECT r.report_date, f.section, f.title, f.panel_title, o.series, o.unit, o.period_label, o.period_date, o.freq, o.value, o.text_value, f.sheet, r.report_id
FROM observations o JOIN figures f USING (fig_id) JOIN reports r USING (report_id)
WHERE r.report_date = (
    SELECT MAX(r2.report_date) FROM observations o2 JOIN figures f2 USING (fig_id) JOIN reports r2 USING (report_id)
    WHERE f2.title = f.title AND f2.panel_title = f.panel_title AND o2.series = o.series AND o2.period_label = o.period_label);
"""


def report_meta(path: Path):
    m = re.match(r"FSR_(\d{4})(\d{2})(\d{2})_(\d+)", path.stem)
    return m[4], f"{m[1]}-{m[2]}-{m[3]}"


def build(db_path: Path = DB, verbose=True):
    files = sorted(RAW.glob("FSR_*.xlsx"))
    if not files:
        sys.exit(f"{RAW} 에 엑셀이 없어요. --download 로 먼저 받으세요.")
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    fig_id = 0
    for path in files:
        rid, rdate = report_meta(path)
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        con.execute("INSERT INTO reports VALUES (?,?,?,?)", (rid, rdate, f"금융안정보고서({rdate[:7]})", path.name))
        nobs = nfig = 0
        for sn in wb.sheetnames:
            if sn.strip() == "차례":
                continue
            parsed = parse_sheet(wb[sn])
            if not parsed:
                continue
            section, title, source, tables = parsed
            for pi, t in enumerate(tables):
                fig_id += 1
                nfig += 1
                con.execute("INSERT INTO figures VALUES (?,?,?,?,?,?,?,?)", (fig_id, rid, sn.strip(), section, title, source, pi + 1, t["sub"]))
                obs = []
                for lab, vals in t["rows"]:
                    pl, pd_, fq = parse_period(lab)
                    for (c, series, unit), v in zip(t["cols"], vals):
                        if v is None or v == "":
                            continue
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            obs.append((fig_id, series, unit, pl, pd_, fq, float(v), None))
                        else:
                            obs.append((fig_id, series, unit, pl, pd_, fq, None, _clean(v)))
                con.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?)", obs)
                nobs += len(obs)
        wb.close()
        con.commit()
        if verbose:
            print(f"{rdate} {path.name}: 그림 표 {nfig}개, 관측치 {nobs:,}개", flush=True)
    con.executescript(VIEWS)
    con.commit()
    con.execute("VACUUM")
    con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true", help="새 보고서 엑셀을 받고 DB를 다시 만든다")
    a = ap.parse_args()
    if a.download:
        print(f"새로 받은 파일 {download_new()}개")
    build()
    print("완료:", DB)
