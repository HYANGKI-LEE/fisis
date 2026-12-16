"""FISIS 수집이 안 되는 통계표를 전 업권에서 점검해 엑셀로 정리한다.

request.py와 똑같은 호출(통계표 x 회사, term='Q' (SE010만 'Y'))을 통계표당 최대 N개 회사에 대해 한 번씩만 해 보고,
정상(000)이 한 번도 안 나온 통계표를 '수집 실패'로 기록한다. 실패 시 다른 주기(Y/H)로 가능한지도 확인한다.
(회사별로 일부만 실패하는 경우까지는 잡지 못한다 - 전체 수집 로그의 err_cd 줄로 별도 확인)

    python scripts/failed_tables_report.py [출력.xlsx] [--companies 5]
"""
import argparse
import os
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO)
sys.path.insert(0, REPO)

import pandas as pd  # noqa: E402

import fisis_getter  # noqa: E402
from config import Div_dict, smlDiv_dict  # noqa: E402

SECTORS = ["A", "C", "E", "F", "G", "H", "I", "K", "L", "M", "N", "T"]   # output/에 있는 업권
SLEEP = 0.6


def call(cd, list_no, term, start, end):
    time.sleep(SLEEP)
    try:
        res = fisis_getter.getStatisticsInfoSearch(financeCd=cd, listNo=list_no, term=term, startBaseMm=start, endBaseMm=end)
        r = res["result"]
        return r.get("err_cd"), r.get("err_msg", ""), len(r.get("list") or [])
    except Exception as e:  # noqa: BLE001
        return "EXC", type(e).__name__, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=os.path.join(REPO, "FISIS_수집실패_통계표.xlsx"))
    ap.add_argument("--companies", type=int, default=5)
    args = ap.parse_args()

    rows, checked = [], 0
    for div in SECTORS:
        name = Div_dict[div]["Name"]
        comps = [c for c in fisis_getter.getCompanySearch(partDiv=div)["result"]["list"] if "[폐]" not in c["finance_nm"]]
        print(f"== {name}: 회사 {len(comps)}개", flush=True)
        for sml in Div_dict[div]["SmlDiv"]:
            tables = fisis_getter.getStatisticsListSearch(lrgDiv=div, smlDiv=sml)["result"]["list"]
            for t in tables:
                checked += 1
                list_no, list_nm = t["list_no"], t["list_nm"]
                term = "Y" if list_no == "SE010" else "Q"
                errs, ok, empty = [], False, 0
                for c in comps[: args.companies]:
                    code, msg, n = call(c["finance_cd"], list_no, term, "202506", "202606")
                    if code == "000":
                        ok = n > 0 or ok
                        empty += n == 0
                        if n > 0:
                            break
                    else:
                        errs.append((code, msg))
                if ok:
                    continue
                if not errs:   # 모두 정상 응답이지만 데이터가 0건
                    rows.append(dict(업권=name, 업권코드=div, 통계표분류=smlDiv_dict[sml], 통계표코드=list_no, 통계표명=list_nm,
                                     오류코드="000", 오류내용="정상 응답이지만 최근 8분기 데이터가 없음", 시도한회사수=empty, 다른주기가능="-", 비고="데이터 없음(수집 대상 아님일 수 있음)"))
                    continue
                code, msg = errs[0]
                alt = []
                if "term" in msg:
                    for tt in ("Y", "H", "M"):
                        c2, m2, n2 = call(comps[0]["finance_cd"], list_no, tt, "2025", "2026") if tt == "Y" else call(comps[0]["finance_cd"], list_no, tt, "202506", "202606")
                        if c2 == "000" and n2 > 0:
                            alt.append(tt)
                rows.append(dict(업권=name, 업권코드=div, 통계표분류=smlDiv_dict[sml], 통계표코드=list_no, 통계표명=list_nm,
                                 오류코드=code, 오류내용=msg, 시도한회사수=len(errs), 다른주기가능=",".join(alt) or "-",
                                 비고="분기(Q) 주기 미지원" if "term" in msg else ("회사 코드 부적합 - 이 통계표는 해당 업권 회사코드로 조회 불가" if "financeCd" in msg else "")))
        print(f"   누적 점검 {checked}개 / 실패 {len(rows)}개", flush=True)

    df = pd.DataFrame(rows)
    summary = (df.groupby(["업권", "오류내용"]).size().reset_index(name="통계표 수")) if len(df) else pd.DataFrame()
    with pd.ExcelWriter(args.out, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="실패 통계표", index=False)
        summary.to_excel(xw, sheet_name="요약", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) * 1.6))
            ws.freeze_panes = "A2"
    print(f"완료: 점검 {checked}개 통계표 중 실패 {len(df)}개 -> {args.out}")


if __name__ == "__main__":
    main()
