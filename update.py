"""전 업권 일괄 재수집: 첫 데이터(2007.03)부터 --final_date까지 FISIS를 다시 받아서 final_df를 새로 만든다.

    python3 update.py --final_date 202609

README의 step1~3(request.py -> process.py -> merge.py)을 output/ 아래 모든 업권(A 국내은행, C 신용카드사, ...)에
대해 한 번에 돌리고, 마지막에 cross_append.py로 보험사(H+I)/캐피탈사(K+N+T) 합산본까지 다시 만든다.
(scheduler/auto_update.py가 "새 분기만" 이어 붙이는 증분 갱신이라면, 이건 처음부터 전부 다시 받는 전체 재구축이다.)

동작
  1. 업권별로 2007.03 ~ final_date를 API 한도(40분기)씩 끊어 구간(예: 200703_201612, 201703_202609)을 만든다.
  2. 업권별 스레드로 동시에 request.py를 돌린다 (회사 100곳 초과 업권은 통계표를 4개 프로세스로 나눠 수집).
     이미 받은 통계표 파일은 request.py가 건너뛰므로, 중간에 끊겨도 같은 명령을 다시 실행하면 이어서 받는다.
  3. process.py(long -> wide) -> merge.py(final_df 생성) -> 100MB 가까우면 .csv.gz 압축.
  4. 새 final_df를 기존 final_df와 비교해서 행 수·기간·겹치는 값의 변동을 리포트로 보여준다.
  5. 보험사/캐피탈사 cross_append.

덮어쓰기 안전장치
  * process.py/merge.py는 long_df 구간 폴더를 전부 합산하므로, 예전 구간(200703_201612 등)이 섞여 있으면 값이 두 번 더해진다.
    그래서 이번 구간 이름과 다른 long_df 폴더와 wide_df/merged_df는 output/_backup_intermediate/{시각}/ 로 옮겨 둔다(삭제 아님,
    .gitignore 대상). 같은 명령을 재실행(이어받기)할 때는 이번 구간 폴더가 그대로 남아 있어서 이어서 받는다.
  * 기존 최신 final_df는 같은 백업 폴더에 복사해 둔다(같은 분기 파일명이면 덮어써지므로).
  * final_date가 기존 최신 분기보다 이르면 중단한다.

주의
  * 이 스크립트는 git commit/push, 대시보드 빌드를 하지 않는다.
  * 실행 중에는 매일 23:00 자동 업데이트(scheduler/run_daily.py)와 겹치지 않게 하고, 끝난 뒤 output/ 변경을 commit하기 전까지는
    run_daily.py가 "output/에 미확정 변경이 있음"으로 스스로 중단한다.
  * 전체를 다시 받으므로 오래 걸린다 (--dry-run으로 호출 수와 예상 시간을 먼저 확인할 수 있다).

옵션
  --final_date YYYYMM   (필수) 마지막 분기. 03/06/09/12월만 가능
  --start YYYYMM        시작 분기 (기본 200703)
  --only 업권명 ...      지정한 업권만 (예: --only 국내은행 증권사)
  --dry-run             수집하지 않고 계획(구간, 통계표 수, API 호출 수, 예상 시간)만 출력
"""
import argparse
import datetime
import os
import re
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(REPO_ROOT)                     # request.py/process.py/merge.py가 상대경로(output/...)를 쓴다
sys.path.insert(0, REPO_ROOT)

import pandas as pd  # noqa: E402

import config  # noqa: E402
import fisis_getter  # noqa: E402
from config import Div_dict, display_cols, smlDiv_dict  # noqa: E402
from dashboard.loader import latest_final_df_path  # noqa: E402
from scheduler.incremental_merge import merge_into_final_df  # noqa: E402
from scheduler.auto_update import (  # noqa: E402
    BIG_SECTOR_COMPANIES, HEAVY_STEP_SLOTS, INITIAL_SHARDS_BIG, INITIAL_START, SectorLogger, _safe_print,
    compress_if_large, existing_max_period, initial_chunks, next_quarter_label, run_step, sector_lrgdiv_code,
)

OUTPUT_DIR = os.path.join(REPO_ROOT, "output")
FOLDER_RE = re.compile(r"^\((\w)\)(.+)$")
SECONDS_PER_CALL = 3            # fisis_getter.getRawData_byListNo의 회사당 sleep(3)
SECONDS_PER_TABLE = 30          # request.py가 통계표마다 쉬는 30초
KEY_COLS = ["분류"] + display_cols + ["항목"]
DATE_RE = re.compile(r"^\d{6}$")
CROSS_APPEND = {"보험사": ["생명보험", "손해보험"], "캐피탈사": ["리스사", "신기술금융사", "할부금융사"]}
PRINT_LOCK = threading.Lock()


def say(msg: str) -> None:
    with PRINT_LOCK:
        _safe_print(msg)
        sys.stdout.flush()


# ------------------------------------------------------------------ 계획
def discover_sectors(only: list[str] | None) -> dict[str, str]:
    """output/ 아래 '(코드)업권명' 폴더 -> {업권명: 폴더명}. config.Div_dict에 있는 코드만."""
    found = {}
    for name in sorted(os.listdir(OUTPUT_DIR)):
        m = FOLDER_RE.match(name)
        if m and os.path.isdir(os.path.join(OUTPUT_DIR, name)) and m.group(1) in Div_dict:
            found[m.group(2)] = name
    if only:
        unknown = [s for s in only if s not in found]
        if unknown:
            sys.exit(f"output/에 없는 업권: {unknown} (있는 업권: {list(found)})")
        found = {s: f for s, f in found.items() if s in only}
    return found


def validate_quarter(label: str, value: str) -> int:
    if not re.fullmatch(r"\d{6}", value) or int(value[4:]) not in (3, 6, 9, 12):
        sys.exit(f"{label}은 YYYYMM 형식의 분기 말월(03/06/09/12)이어야 해요: {value}")
    return int(value)


def sector_plan(lrgDiv: str) -> dict:
    """회사 수, 통계표 수(분류별)를 API로 조회."""
    companies = [c for c in fisis_getter.getCompanySearch(partDiv=lrgDiv)["result"]["list"] if "[폐]" not in c["finance_nm"]]
    n_tables = 0
    for sml in Div_dict[lrgDiv]["SmlDiv"]:
        n_tables += len(fisis_getter.getStatisticsListSearch(lrgDiv=lrgDiv, smlDiv=sml)["result"]["list"])
    n_shards = INITIAL_SHARDS_BIG if len(companies) > BIG_SECTOR_COMPANIES else 1
    return {"companies": len(companies), "tables": n_tables, "shards": n_shards}


def estimate_hours(plan: dict, n_chunks: int) -> float:
    seconds = plan["tables"] * n_chunks * (plan["companies"] * SECONDS_PER_CALL + SECONDS_PER_TABLE)
    return seconds / plan["shards"] / 3600


# ------------------------------------------------------------------ 중간 산출물 정리
def move_aside(src: str, backup_root: str, logger: SectorLogger) -> None:
    rel = os.path.relpath(src, OUTPUT_DIR)
    dst = os.path.join(backup_root, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    logger.log(f"백업으로 이동: {rel}", echo=False)


def prepare_intermediates(folder: str, chunk_names: set[str], backup_root: str, logger: SectorLogger) -> None:
    """이번 구간과 다른 long_df 폴더, 그리고 wide_df/merged_df를 백업으로 옮긴다."""
    sector_dir = os.path.join(OUTPUT_DIR, folder)
    for sml in sorted(os.listdir(sector_dir)):
        sml_dir = os.path.join(sector_dir, sml)
        if not (sml.startswith("(") and os.path.isdir(sml_dir)):
            continue
        long_dir = os.path.join(sml_dir, "long_df")
        if os.path.isdir(long_dir):
            for bucket in sorted(os.listdir(long_dir)):
                if bucket not in chunk_names and not bucket.startswith("."):
                    move_aside(os.path.join(long_dir, bucket), backup_root, logger)
        for name in ("wide_df", "merged_df"):
            d = os.path.join(sml_dir, name)
            if os.path.isdir(d) and os.listdir(d):
                move_aside(d, backup_root, logger)


def backup_old_final(sector: str, backup_root: str, logger: SectorLogger) -> str | None:
    old = latest_final_df_path(sector) if sector in _final_df_sectors() else _folder_latest_final(sector)
    if old is None:
        return None
    dst_dir = os.path.join(backup_root, "final_df_before")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, f"{sector}__{os.path.basename(old)}")
    shutil.copy2(old, dst)
    logger.log(f"기존 final_df 복사: {os.path.basename(old)} -> {dst}", echo=False)
    return dst


def newest_final_file(folder: str) -> str | None:
    """방금 merge.py가 쓴 파일 = final_df 폴더에서 가장 최근에 수정된 csv(.gz)."""
    d = os.path.join(OUTPUT_DIR, folder, "final_df")
    files = [os.path.join(d, f) for f in os.listdir(d) if f.endswith((".csv", ".csv.gz")) and "업데이트" not in f] if os.path.isdir(d) else []
    return max(files, key=os.path.getmtime) if files else None


def _final_df_sectors() -> set[str]:
    from dashboard.loader import SECTOR_FOLDERS
    return set(SECTOR_FOLDERS)


def _folder_latest_final(sector: str) -> str | None:
    """dashboard.loader에 없는 업권(예: 신기술금융사 폴더 안 final_df)도 최신 파일을 찾는다."""
    from dashboard.loader import SECTOR_FOLDERS  # noqa: F401
    for folder in os.listdir(OUTPUT_DIR):
        m = FOLDER_RE.match(folder)
        if m and m.group(2) == sector:
            d = os.path.join(OUTPUT_DIR, folder, "final_df")
            if os.path.isdir(d):
                files = sorted(f for f in os.listdir(d) if f.endswith((".csv", ".csv.gz")) and "업데이트" not in f)
                files = [f for f in files if re.search(r"_(\d{6})\.csv(\.gz)?$", f)]
                if files:
                    return os.path.join(d, max(files, key=lambda f: re.search(r"_(\d{6})\.", f).group(1)))
    return None


# ------------------------------------------------------------------ 신구 비교
def _load(path: str) -> pd.DataFrame:
    return pd.read_csv(path, index_col=0, encoding="cp949", low_memory=False)


def compare_final(old_path: str, new_path: str, logger: SectorLogger) -> list[str]:
    """새 final_df를 직전 final_df와 비교: 행 수, 기간, 겹치는 분기의 값 변동."""
    lines = []
    old, new = _load(old_path), _load(new_path)
    old_dates = sorted(c for c in old.columns if DATE_RE.match(str(c)))
    new_dates = sorted(c for c in new.columns if DATE_RE.match(str(c)))
    lines.append(f"행 수 {len(old):,} -> {len(new):,} ({len(new) - len(old):+,}), 기간 {old_dates[0]}~{old_dates[-1]} -> {new_dates[0]}~{new_dates[-1]}")

    keys = [c for c in KEY_COLS if c in old.columns and c in new.columns]
    for df in (old, new):
        for c in keys:
            df[c] = df[c].fillna("__NA__").astype(str)
    old_k = old.drop_duplicates(keys).set_index(keys)
    new_k = new.drop_duplicates(keys).set_index(keys)
    only_old, only_new = old_k.index.difference(new_k.index), new_k.index.difference(old_k.index)
    lines.append(f"기존에만 있던 행 {len(only_old):,}개, 새로 생긴 행 {len(only_new):,}개")

    common_idx = old_k.index.intersection(new_k.index)
    common_dates = [c for c in old_dates if c in new_dates]
    o = old_k.loc[common_idx, common_dates].apply(pd.to_numeric, errors="coerce")
    n = new_k.loc[common_idx, common_dates].apply(pd.to_numeric, errors="coerce")
    both = o.notna() & n.notna()
    diff = ((o - n).abs() > 1e-6 * (o.abs().clip(lower=1))) & both
    lost = o.notna() & n.isna()
    gained = o.isna() & n.notna()
    lines.append(f"겹치는 분기 {len(common_dates)}개: 값이 달라진 셀 {int(diff.values.sum()):,}개 / 값이 사라진 셀 {int(lost.values.sum()):,}개 / 새로 채워진 셀 {int(gained.values.sum()):,}개 "
                 f"(비교 대상 {int(both.values.sum()):,}개)")
    if diff.values.any():
        by_col = diff.sum().sort_values(ascending=False)
        top = ", ".join(f"{c}:{int(v):,}" for c, v in by_col.head(5).items() if v)
        lines.append(f"  값이 달라진 셀이 많은 분기: {top}")
    for ln in lines:
        logger.log("  [비교] " + ln, echo=False)
    return lines


# ------------------------------------------------------------------ 업권별 재구축
def rebuild_sector(sector: str, folder: str, start: int, final: int, backup_root: str, full: bool = True) -> dict:
    logger = SectorLogger(sector)
    result = {"sector": sector, "ok": False, "new_path": None, "report": [], "error": None}
    try:
        lrgDiv = sector_lrgdiv_code(folder)
        lrgDivNm = Div_dict[lrgDiv]["Name"]
        existing = existing_max_period(sector) if sector in _final_df_sectors() else None
        if existing is not None and final < existing:
            raise RuntimeError(f"기존 최신 분기({existing})보다 이른 final_date({final})라서 중단")

        incremental = (not full) and existing is not None
        if not full and existing is None:
            logger.log("기존 final_df가 없어서 증분이 불가능 - 전체 수집으로 진행")
        if incremental:
            if existing >= final:
                logger.log(f"[{sector}] 이미 {existing}까지 있음 (>= {final}) - 건너뜀")
                result.update(ok=True, skipped=True, new_path=latest_final_df_path(sector), last=str(existing))
                return result
            start = next_quarter_label(existing)

        chunks = initial_chunks(start, final)
        if incremental and len(chunks) > 1:
            raise RuntimeError(f"증분 구간 {start}~{final}이 40분기를 넘어요 - --full로 실행하세요")
        chunk_names = {f"{s}_{e}" for s, e in chunks}
        plan = sector_plan(lrgDiv)
        logger.log(f"{'증분 갱신' if incremental else '재구축'} 시작: {start}~{final}, 구간 {chunks}, 회사 {plan['companies']}개, 통계표 {plan['tables']}개, 병렬 {plan['shards']}개")

        prepare_intermediates(folder, chunk_names, backup_root, logger)
        old_copy = backup_old_final(sector, backup_root, logger)

        def collect(shard_i: int) -> bool:
            for s, e in chunks:
                ok = False
                for attempt in (1, 2):
                    ok = run_step([sys.executable, "request.py", "--lrgDiv_", lrgDiv, "--startBaseMm_", str(s), "--endBaseMm_", str(e),
                                   "--shard", f"{shard_i}/{plan['shards']}"], logger)
                    if ok:
                        break
                    logger.log(f"request.py 실패 (shard {shard_i}, {s}~{e}, 시도 {attempt}/2)")
                if not ok:
                    return False
            return True

        with ThreadPoolExecutor(max_workers=plan["shards"]) as ex:
            shard_ok = list(ex.map(collect, range(plan["shards"])))
        if not all(shard_ok):
            raise RuntimeError("일부 수집 실패 - 병합하지 않음. 같은 명령을 다시 실행하면 받은 통계표는 건너뛰고 이어서 받아요")

        with HEAVY_STEP_SLOTS:
            if not run_step([sys.executable, "process.py", "--lrgDiv_", lrgDiv], logger):
                raise RuntimeError("process.py 실패")
            if incremental:
                new_path = merge_into_final_df(sector, lrgDiv, lrgDivNm)  # 기존 final_df에 새 분기 열만 추가(과거 값은 그대로)
                if new_path is None:
                    raise RuntimeError("새 분기 데이터가 없음 (FISIS에 아직 공시되지 않았을 수 있어요)")
            else:
                if not run_step([sys.executable, "merge.py", "--lrgDiv_", lrgDiv], logger):
                    raise RuntimeError("merge.py 실패")
                new_path = newest_final_file(folder)
                if new_path is None:
                    raise RuntimeError("merge.py 후에도 final_df가 없음")
            new_path = compress_if_large(new_path, logger)
            if old_copy:
                try:
                    result["report"] = compare_final(old_copy, new_path, logger)
                except Exception as e:  # noqa: BLE001  비교 실패가 재구축 성공을 가리지 않게
                    result["report"] = [f"신구 비교 실패: {e}"]

        got = re.search(r"_(\d{6})\.csv", os.path.basename(new_path)).group(1)
        size_mb = os.path.getsize(new_path) / 1024 / 1024
        logger.log(f"[{sector}] {'증분 갱신' if incremental else '재구축'} 완료: {new_path} ({size_mb:.1f}MB, 반영된 마지막 분기 {got})")
        if int(got) < final:
            result["report"].append(f"주의: 요청한 {final}이 아니라 {got}까지만 반영됨 (FISIS에 아직 없는 분기일 수 있어요)")
        result.update(ok=True, new_path=new_path, last=got)
    except Exception as e:  # noqa: BLE001
        result["error"] = str(e)
        logger.log(f"[{sector}] 실패: {e}")
    finally:
        logger.close()
    return result


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description="전 업권 일괄 업데이트 (기본: 새 분기만 받아 기존 final_df에 추가 / --full: 첫 데이터부터 전부 다시)")
    ap.add_argument("--final_date", required=True, help="마지막 분기 YYYYMM (예: 202609)")
    ap.add_argument("--full", action="store_true", help="증분 대신 첫 데이터부터 전부 다시 수집해 final_df를 새로 만듦 (오래 걸림)")
    ap.add_argument("--start", default=str(INITIAL_START), help=f"--full일 때 시작 분기 YYYYMM (기본 {INITIAL_START})")
    ap.add_argument("--only", nargs="*", help="지정한 업권만 (예: 국내은행 증권사)")
    ap.add_argument("--dry-run", action="store_true", help="수집 없이 계획만 출력")
    args = ap.parse_args()

    final = validate_quarter("--final_date", args.final_date)
    start = validate_quarter("--start", args.start)
    if start > final:
        sys.exit("--start가 --final_date보다 늦어요")
    if not config.myAPIkey:
        env_path = os.path.join(REPO_ROOT, ".env")
        names = []
        if os.path.isfile(env_path):
            with open(env_path, encoding="utf-8-sig", errors="replace") as f:
                names = [ln.split("=", 1)[0].strip() for ln in f if "=" in ln and not ln.lstrip().startswith("#")]
        sys.exit("FISIS_API_KEY가 비어 있어요.\n"
                 f"  .env 위치: {env_path} ({'있음' if os.path.isfile(env_path) else '없음'})\n"
                 f"  .env 안의 변수 이름: {names if names else '(없음)'}\n"
                 f"  실행 폴더: {os.getcwd()}\n"
                 "  .env에 FISIS_API_KEY=키값 한 줄이 이 폴더에 있어야 해요. 키 값은 화면에 출력하지 않아요.")
    today_ym = datetime.date.today().year * 100 + datetime.date.today().month
    if final > today_ym:
        say(f"주의: final_date {final}이 오늘({today_ym})보다 미래예요. FISIS에 없는 분기는 비어서 들어와요.")

    sectors = discover_sectors(args.only)
    chunks = initial_chunks(start, final)
    mode = "전체 재구축" if args.full else "증분 갱신(새 분기만)"
    say(f"=== FISIS 전 업권 {mode}: ~{final}{' [dry-run]' if args.dry_run else ''} ===")
    say(f"대상 업권 {len(sectors)}개: {', '.join(sectors)}")

    if args.dry_run:
        total_h = 0.0
        for sector, folder in sectors.items():
            try:
                plan = sector_plan(sector_lrgdiv_code(folder))
            except Exception as e:  # noqa: BLE001
                say(f"  {sector}: 조회 실패 ({e})")
                continue
            n_chunks, note = len(chunks), ""
            if not args.full:
                ex_p = existing_max_period(sector) if sector in _final_df_sectors() else None
                if ex_p is not None:
                    if ex_p >= final:
                        say(f"  {sector}: 이미 {ex_p}까지 있음 - 건너뜀")
                        continue
                    n_chunks, note = 1, f" (기존 {ex_p} 이후 새 분기만)"
            calls = plan["companies"] * plan["tables"] * n_chunks
            hours = estimate_hours(plan, n_chunks)
            total_h = max(total_h, hours)
            say(f"  {sector}: 회사 {plan['companies']}개 x 통계표 {plan['tables']}개 x 구간 {n_chunks}개 = API {calls:,}회, 병렬 {plan['shards']}개, 예상 약 {hours:.1f}시간{note}")
        say(f"업권을 동시에 돌리므로 전체 예상 시간은 가장 오래 걸리는 업권 기준 약 {total_h:.1f}시간 (API 지연에 따라 달라짐)")
        return 0

    backup_root = os.path.join(OUTPUT_DIR, "_backup_intermediate", datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    say(f"백업 폴더: {backup_root}")
    results = []
    with ThreadPoolExecutor(max_workers=len(sectors)) as ex:
        futs = {ex.submit(rebuild_sector, s, f, start, final, backup_root, args.full): s for s, f in sectors.items()}
        for fut in as_completed(futs):
            r = fut.result()
            results.append(r)
            say(f"[{r['sector']}] {'완료' if r['ok'] else '실패: ' + str(r['error'])}")

    ok_sectors = {r["sector"] for r in results if r["ok"]}
    changed_sectors = {r["sector"] for r in results if r["ok"] and not r.get("skipped")}
    if changed_sectors:
        say("=== 보험사/캐피탈사 합산본(cross_append) 생성 ===")
        logger = SectorLogger("cross_append")
        for cat, parts in CROSS_APPEND.items():
            need = set(parts)
            if not (need & changed_sectors):
                continue
            if need - ok_sectors:
                say(f"  {cat}: {sorted(need - ok_sectors)} 업권이 이번에 갱신되지 않아 예전 final_df와 섞일 수 있어요")
            run_step([sys.executable, "cross_append.py", "--Category_", cat], logger)
        logger.close()

    say("\n=== 결과 요약 ===")
    for r in sorted(results, key=lambda r: r["sector"]):
        if r.get("skipped"):
            say(f"[건너뜀] {r['sector']}: 이미 {r['last']}까지 있음")
        elif r["ok"]:
            say(f"[성공] {r['sector']}: {os.path.relpath(r['new_path'], REPO_ROOT)}")
            for ln in r["report"]:
                say("    " + ln)
        else:
            say(f"[실패] {r['sector']}: {r['error']}")
    done = [f"{r['sector']} → {r['last']}" for r in sorted(results, key=lambda r: r["sector"]) if r["ok"] and not r.get("skipped")]
    if done and all(r["ok"] for r in results):
        from scheduler.notify import notify_updated
        notify_updated(done)
    say(f"\n로그: scheduler/logs/{{업권}}.log, 중간 산출물 백업: {backup_root}")
    say("git commit/push와 대시보드 빌드(scripts/generate_static_site.py)는 하지 않았어요. 결과를 확인한 뒤 알려주세요.")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
