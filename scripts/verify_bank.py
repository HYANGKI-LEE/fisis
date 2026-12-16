"""국내은행 페이지 숫자를 한기평 Data Sheet 일반은행 횡단면(최신 반기 시트)과 대조한다.

    python scripts/verify_bank.py "<한기평 일반은행 재무자료 xlsx>" [시트명, 기본 2026(06)]

금액(억원)은 값이 같아야 하고, 비율은 한기평이 소수 첫째 자리로 반올림해 주므로 0.06%p 이내면 일치로 본다.
(엑셀은 외부 저작물이라 저장소에 두지 않는다 - 경로를 인자로 받는다)
"""
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bank_data as b  # noqa: E402

KR_NAME = {"아이엠뱅크": "iM뱅크", "한국스탠다드차타드은행": "SC제일은행"}
# (KR 항목명, 내 지표 키, 종류, 허용오차)  종류: amt=금액(억원), pct=비율(%)
CHECKS = [
    ("원화대출금", "ln_won_bank", "amt", 1), ("총자산", "bs_asset", "amt", 1), ("예수부채", "bs_dep", "amt", 1), ("차입부채", "bs_borrow", "amt", 1),
    ("자기자본", "bs_equity", "amt", 1), ("이자 순이익", "is_nii_ytd", "amt", 1), ("수수료 관련", "is_fee_ytd", "amt", 1), ("당기순이익", "is_ni_ytd", "amt", 1),
    ("영업외손익", "is_nonop_ytd", "amt", 1),
    ("총자산순이익률(ROA)", "pf_roa", "pct", 0.06), ("자기자본순이익률(ROE)", "pf_roe", "pct", 0.06), ("명목순이자마진(NIM)", "pf_nim", "pct", 0.06),
    ("충당금/고정이하여신", "aq_cov", "pct", 0.06), ("요주의이하여신비율", "aq_subwatchr", "pct", 0.06), ("고정이하여신비율", "aq_subr", "pct", 0.06),
    ("순고정이하여신/자기자본", "aq_netsub_eq", "pct", 0.06), ("총자산/자기자본 (배)", "cp_lev", "pct", 0.06), ("BIS 총자본비율", "cp_bis", "pct", 0.06),
    ("BIS 기본자본비율", "cp_t1", "pct", 0.06), ("BIS 보통주자본비율", "cp_cet1", "pct", 0.06), ("(원화)예대율", "ldr", "pct", 0.06),
    ("유동성커버리지비율(1개월 평잔 기준)", "lq_lcr", "pct", 0.06),
]


def main():
    path = sys.argv[1]
    sheet = sys.argv[2] if len(sys.argv) > 2 else "2026(06)"
    ws = openpyxl.load_workbook(path, data_only=True, read_only=True)[sheet]
    rows = list(ws.iter_rows(min_row=4, max_row=75, values_only=True))
    banks = {j: KR_NAME.get(str(v).strip(), str(v).strip()) for j, v in enumerate(rows[0]) if j >= 5 and v}
    label_row = {}
    for r in rows:
        if r[4] is not None:
            label_row.setdefault(str(r[4]).strip(), r)
    bd = b.BankData()
    last = bd.cal[-1]
    print(f"대조 기준: {sheet} 시트 vs 대시보드 {last} (FISIS), 은행 {len(banks)}개")
    total = bad = 0
    for label, key, kind, tol in CHECKS:
        r = label_row.get(label)
        if r is None:
            print(f"  (KR에 항목 없음) {label}")
            continue
        v = bd.value(key)[last]
        diffs = []
        for j, name in banks.items():
            kr = r[j]
            if not isinstance(kr, (int, float)) or name not in v.index or v[name] != v[name]:
                continue
            total += 1
            d = abs(float(v[name]) - float(kr))
            if d > tol:
                bad += 1
                diffs.append(f"{name} KR {kr:,.1f} / 대시보드 {v[name]:,.1f}")
        print(f"  {'OK ' if not diffs else 'NG '} {label}" + ("" if not diffs else f"  불일치 {len(diffs)}건: " + "; ".join(diffs[:4])))
    print(f"비교 {total}건 중 불일치 {bad}건")


if __name__ == "__main__":
    main()
