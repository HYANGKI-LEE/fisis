"""한국은행 ECOS에서 일별 기준금리·국고채(3년) 금리를 받아 data/ecos_rates.csv 에 쌓는다 (대시보드 금리-NIM 차트용).

    python scripts/ecos_rates.py        # 마지막 저장일 다음 날부터 오늘까지 이어받기
    python scripts/ecos_rates.py --full # 2008-01-01부터 다시 받기

키는 .env 의 ECOS_API_KEY (값은 출력하지 않는다). 키가 없거나 네트워크가 안 되면 기존 csv를 그대로 쓴다.
기준금리는 변경일에만 값이 있어서(ECOS 일별) 앞의 값을 이어 채우고, 국고채는 영업일만 있어 영업일 기준으로 합친다.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CSV = ROOT / "data" / "ecos_rates.csv"
START = dt.date(2008, 1, 1)
SERIES = {  # 열 이름: (통계표 코드, 항목 코드)
    "base": ("722Y001", "0101000"),     # 한국은행 기준금리
    "ktb3": ("817Y002", "010200000"),   # 시장금리(일별) 국고채(3년)
}


def _key() -> str:
    import config  # noqa: F401  (import 시 .env를 환경변수로 읽어 둔다)
    return os.environ.get("ECOS_API_KEY", "")


def fetch(stat: str, item: str, start: dt.date, end: dt.date, key: str) -> dict[str, float]:
    out, lo = {}, 1
    while True:
        url = f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/{lo}/{lo + 9999}/{stat}/D/{start:%Y%m%d}/{end:%Y%m%d}/{item}"
        d = json.loads(urllib.request.urlopen(url, timeout=90).read().decode("utf-8"))
        if "StatisticSearch" not in d:
            if "INFO-200" in json.dumps(d):   # 해당 기간 데이터 없음
                return out
            raise RuntimeError("ECOS 응답 오류: " + json.dumps(d, ensure_ascii=False)[:200])
        rows = d["StatisticSearch"]["row"]
        for r in rows:
            if r["DATA_VALUE"] not in ("", None):
                out[r["TIME"]] = float(r["DATA_VALUE"])
        if lo + len(rows) > d["StatisticSearch"]["list_total_count"]:
            return out
        lo += 10000


def load() -> list[dict]:
    if not CSV.exists():
        return []
    with open(CSV, encoding="utf-8") as f:
        return [{"date": r["date"], "base": float(r["base"]), "ktb3": float(r["ktb3"]) if r["ktb3"] else None} for r in csv.DictReader(f)]


def refresh(full: bool = False, verbose: bool = True) -> int:
    """csv를 갱신하고 행 수를 돌려준다. 실패하면 기존 파일을 그대로 두고 예외 대신 메시지만 낸다."""
    key = _key()
    if not key:
        if verbose:
            print("ECOS_API_KEY가 없어서 기존 금리 파일을 그대로 써요.")
        return len(load())
    have = {} if full else {r["date"]: r for r in load()}
    start = START if not have else dt.date.fromisoformat(max(have)) - dt.timedelta(days=10)
    end = dt.date.today()
    try:
        base = fetch(*SERIES["base"], start, end, key)
        ktb = fetch(*SERIES["ktb3"], start, end, key)
    except Exception as e:   # noqa: BLE001
        if verbose:
            print("ECOS 금리 갱신 실패(기존 파일 사용):", str(e).replace(key, "***")[:160])
        return len(load())
    # 기준금리는 변경일에만 값이 오므로, 구간 시작 직전 값을 찾아 영업일마다 이어 채움
    last_base = None
    if have:
        prev = [r for r in have.values() if r["date"] < start.isoformat()]
        if prev:
            last_base = prev[-1]["base"] if isinstance(prev[-1]["base"], float) else None
    days = sorted(set(ktb) | set(base))
    for t in days:
        if t in base:
            last_base = base[t]
        d = f"{t[:4]}-{t[4:6]}-{t[6:]}"
        if t in ktb and last_base is not None:
            have[d] = {"date": d, "base": last_base, "ktb3": ktb[t]}
    rows = [have[k] for k in sorted(have)]
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "base", "ktb3"])
        for r in rows:
            w.writerow([r["date"], r["base"], "" if r["ktb3"] is None else r["ktb3"]])
    if verbose:
        print(f"금리 {len(rows):,}행 ({rows[0]['date']} ~ {rows[-1]['date']})")
    return len(rows)


# ---- 월별: 비은행금융기관 수신금리(신규취급액 기준) 121Y004 중 상호저축은행 정기예금(1년)
SB_CSV = ROOT / "data" / "ecos_sb_deposit.csv"
SB_START = "200801"


def load_sb_deposit() -> list[dict]:
    if not SB_CSV.exists():
        return []
    with open(SB_CSV, encoding="utf-8") as f:
        return [{"m": r["month"], "v": float(r["rate"])} for r in csv.DictReader(f)]


def refresh_sb_deposit(verbose: bool = True) -> int:
    """월별 저축은행 정기예금(1년) 금리를 통째로 다시 받아 data/ecos_sb_deposit.csv 에 저장 (월별이라 호출 1번). 실패하면 기존 파일 유지."""
    key = _key()
    if not key:
        return len(load_sb_deposit())
    end = dt.date.today().strftime("%Y%m")
    try:
        url = f"https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/1000/121Y004/M/{SB_START}/{end}/BEBBBE01"
        d = json.loads(urllib.request.urlopen(url, timeout=90).read().decode("utf-8"))
        rows = d["StatisticSearch"]["row"]
    except Exception as e:   # noqa: BLE001
        if verbose:
            print("ECOS 저축은행 정기예금 금리 갱신 실패(기존 파일 사용):", str(e).replace(key, "***")[:160])
        return len(load_sb_deposit())
    out = sorted((r["TIME"], float(r["DATA_VALUE"])) for r in rows if r.get("DATA_VALUE") not in ("", None))
    SB_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(SB_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "rate"])
        w.writerows(out)
    if verbose:
        print(f"저축은행 정기예금(1년) 금리 {len(out)}개월 ({out[0][0]} ~ {out[-1][0]})")
    return len(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    refresh(ap.parse_args().full)
    refresh_sb_deposit()
