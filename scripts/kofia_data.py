"""금융투자협회 전자공시(dis.kofia.or.kr)에서 금융투자회사 전 계정 재무제표를 받는다.

FISIS보다 분기 실적이 먼저 올라온다(2026.12월 기준 2026.Q3가 협회에는 있고 FISIS에는 없음).
'회사총괄현황비교 > 계정과목별 현황' 화면이 쓰는 XML 서비스를 그대로 호출한다. 로그인·키 없이 열려 있는 공시 화면이고,
분기당 50회 남짓만 요청하며 요청 사이에 쉰다.

저장: data/kofia/{YYYYMM}.csv.gz (회사 x 계정 긴 형식, 0은 생략), data/kofia/accounts.csv (계정 코드표)
사용: python scripts/kofia_data.py 202609 [202606 ...] / python scripts/kofia_data.py --update
"""
import csv
import datetime
import gzip
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_DIR / "data" / "kofia"
URL = "https://dis.kofia.or.kr/proframeWeb/XMLSERVICES/"
BATCH = 35                     # 응답 한 줄에 값 칸이 35개(val5~val39)뿐이다
REPORTS = {"2RA0450": "BS", "2RA0451": "PL"}
SECTORS = {"증권", "자산운용", "신탁업", "선물"}   # 대시보드에 쓰는 업권 (투자자문·ATS 제외)


def _call(service: str, dto: str, fields: dict) -> ET.Element:
    body = ('<?xml version="1.0" encoding="utf-8"?><message><proframeHeader><pfmAppName>FS-DIS2</pfmAppName>'
            f'<pfmSvcName>{service}</pfmSvcName><pfmFnName>select</pfmFnName></proframeHeader><systemHeader></systemHeader>'
            f'<{dto}>' + "".join(f"<{k}>{v}</{k}>" for k, v in fields.items()) + f'</{dto}></message>')
    req = urllib.request.Request(URL, data=body.encode("utf-8"), headers={"Content-Type": "text/xml; charset=utf-8",
                                                                          "User-Agent": "Mozilla/5.0 (fisis-dashboard)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return ET.fromstring(r.read())
        except Exception:
            if attempt == 2:
                raise
            time.sleep(10)


def fetch_accounts(ym: str) -> list[dict]:
    out = []
    for tx, kind in REPORTS.items():
        root = _call("DISAccLsnSrchSO", "DISAccLsnSrchListDTO", {"standardDt": _date(ym), "txCd": tx})
        for e in root.iter():
            code = e.findtext("accountLsnCd")
            if code:
                out.append({"kind": kind, "code": code, "parent": e.findtext("parentAccLsnCd"),
                            "level": e.findtext("vLevel"), "name": (e.findtext("accountNmKor") or "").strip()})
    return out


def _date(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[4:])
    return f"{y}{m:02d}{ {3: 31, 6: 30, 9: 30, 12: 31}[m]}"


def fetch_values(ym: str, codes: list[str]) -> list[tuple]:
    """(회사코드, 회사명, 업권, 결산월, 계정코드, 값) - 값이 0인 칸은 뺀다."""
    rows = []
    for i in range(0, len(codes), BATCH):
        part = codes[i:i + BATCH]
        root = _call("DISCmpAnnSO", "DISCmpAnnDTO", {
            "val1": "accLsnStut", "val2": "S", "val4": "", "standardDt": _date(ym),
            "uItemCdList": ",".join(f"'{c}'" for c in part)})
        for e in root.iter("list"):
            sector = e.findtext("val4")
            if sector not in SECTORS:
                continue
            fye = e.findtext("val40") or ""
            for j, code in enumerate(part):
                v = e.findtext(f"val{5 + j}")
                if v and v != "0":
                    rows.append((e.findtext("val2"), e.findtext("val3"), sector, fye, code, v))
        time.sleep(0.5)
    return rows


def path_of(ym: str) -> Path:
    return OUT_DIR / f"{ym}.csv.gz"


def download(ym: str) -> int:
    """해당 분기를 받아 저장한다. 아직 공시가 없으면 0을 돌려주고 아무것도 쓰지 않는다."""
    accounts = fetch_accounts(ym)
    if not accounts:
        return 0
    totals = [a["code"] for a in accounts if a["parent"] == "*"]
    probe = fetch_values(ym, totals[:BATCH])
    if len({r[0] for r in probe if r[2] == "증권"}) < 30:       # 제출이 덜 된 분기는 건너뛴다
        return 0
    rows = fetch_values(ym, [a["code"] for a in accounts])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(path_of(ym), "wb", mtime=0) as gz:       # mtime=0: 내용이 같으면 파일도 같게
        gz.write("".join(",".join(x.replace(",", " ") for x in r) + "\n"
                         for r in [("회사코드", "회사명", "업권", "결산월", "계정", "값")] + sorted(rows)).encode("utf-8"))
    with open(OUT_DIR / "accounts.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["kind", "code", "parent", "level", "name"])
        w.writeheader()
        w.writerows(accounts)
    return len(rows)


def quarter_ends(n: int) -> list[str]:
    """오늘 이전에 끝난 분기말 n개(최신 먼저)."""
    t = datetime.date.today()
    y, m = t.year, ((t.month - 1) // 3) * 3
    out = []
    while len(out) < n:
        if m == 0:
            y, m = y - 1, 12
        out.append(f"{y}{m:02d}")
        m -= 3
    return out


def main(argv: list[str]) -> int:
    if argv == ["--update"]:
        # 최신 2개 분기를 다시 받는다(늦게 내거나 정정한 회사 반영)
        argv = quarter_ends(2)
    for ym in argv:
        n = download(ym)
        print(f"[협회공시] {ym}: " + (f"{n}행 저장" if n else "아직 공시 없음(또는 제출 회사 부족)"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
