"""Windows 작업 스케줄러에서 매일 호출하는 래퍼.

scheduler/auto_update.py를 돌려서 새 분기 데이터가 있으면 받아오고,
output/**/final_df (및 보험사/캐피탈사)에 실제 변경이 생겼으면 git commit/push까지
자동으로 처리한다. 모든 출력은 scheduler/run_daily.log에 누적 기록됨
(백그라운드로 도는 작업이라 콘솔을 볼 사람이 없음).

반드시 fisis/.venv/Scripts/python.exe로 실행할 것 (작업 스케줄러 등록 시 이걸로
지정돼 있음) - 시스템 python의 유저 site-packages(AppData\\Roaming)는 작업
스케줄러의 백그라운드 실행 컨텍스트에서 접근이 안 돼서 requests 등을 못 찾고
바로 죽는 문제가 있었음. .venv는 로밍 프로필과 무관한 로컬 폴더라 문제없음.
"""
import datetime
import os
import re
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_PATH = os.path.join(REPO_ROOT, "scheduler", "run_daily.log")

UPDATED_RE = re.compile(r"^\[(.+?)\] 업데이트됨: (\d+) -> (\d+)$", re.M)


def log(msg: str) -> None:
    line = f"[{datetime.datetime.now().isoformat(timespec='seconds')}] {msg}"
    # 콘솔 코드페이지(cp949)가 못 그리는 문자 때문에 로그 출력 자체가 죽는 걸 방지
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(line.encode(enc, errors="replace").decode(enc))
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", **kwargs.pop("env", {})}
    return subprocess.run(
        args, cwd=REPO_ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, **kwargs
    )


def keep_system_awake() -> None:
    """절전에서 깨운 직후 몇 시간짜리 수집을 도는 동안 윈도우가 다시 절전으로
    들어가 버리지 않게 막는다 (프로세스가 끝나면 자동 해제됨)."""
    if os.name != "nt":
        return
    import ctypes
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


def update_kofia() -> list[str]:
    """금융투자협회 최신 2개 분기를 다시 받고, 내용이 바뀐 분기를 돌려준다. 실패하면 빈 목록(일일 작업은 계속)."""
    result = run([sys.executable, "scripts/kofia_data.py", "--update"], timeout=3600)
    log((result.stdout + result.stderr).strip())
    if result.returncode != 0:
        log("협회 공시 다운로드 실패 - 이번에는 건너뜀")
        run(["git", "checkout", "--", "data/kofia/"])
        return []
    status = run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-uall", "--", "data/kofia/"])
    return sorted({m.group(1) for m in re.finditer(r"data/kofia/(\d{6})\.csv\.gz", status.stdout)})


def main() -> int:
    log("=== 일일 자동 업데이트 시작 ===")
    log(f"[진단] sys.executable={sys.executable}")
    keep_system_awake()

    # 다른 PC(예: Mac의 update.py)가 먼저 올린 결과를 받아 둠 - 안 받으면 최신 분기를 중복 수집하거나 push가 거절됨
    pull = run(["git", "pull", "--rebase", "--autostash", "origin", "main"])
    log("git pull: " + (pull.stdout + pull.stderr).strip().replace("\n", " | ")[:300])
    if pull.returncode != 0:
        log("git pull 실패 - 충돌/네트워크 문제일 수 있어 안전을 위해 중단")
        log("=== 종료(중단) ===\n")
        return 1

    # 시작 전에 output/ 아래가 깨끗한지부터 확인 - 수동 테스트하다 남긴 파일 등
    # 이 스크립트와 무관한 변경사항이 있으면, 그걸 "새로 받은 데이터"로 착각해서
    # 엉뚱한 걸 commit/push하는 사고를 막기 위함 (실제로 한 번 발생했었음)
    pre_status = run(["git", "status", "--porcelain", "--", "output/"])
    if pre_status.stdout.strip():
        log("시작 전부터 output/ 아래에 미확정 변경사항이 있음 - 안전을 위해 중단")
        log(pre_status.stdout)
        log("=== 종료(중단) ===\n")
        return 1

    kofia_changed = update_kofia()

    result = run([sys.executable, "scheduler/auto_update.py"])
    log(result.stdout)
    if result.stderr:
        log("stderr: " + result.stderr)

    # auto_update.py는 exit 0/1로 "갱신 있었음/없었음"을 표시하는데, 이건 모듈
    # import 실패 같은 진짜 크래시와 구분이 안 됨 - stderr에 트레이스백이 있으면
    # 실행 자체가 깨진 것으로 보고 commit/push 없이 바로 중단
    if "Traceback (most recent call last)" in result.stderr:
        log("auto_update.py 실행 중 에러 발생 - commit/push 하지 않고 중단")
        log("=== 종료(실패) ===\n")
        return 1

    updated_sectors = [
        f"{m.group(1)}({m.group(2)}->{m.group(3)})"
        for m in UPDATED_RE.finditer(result.stdout)
    ]

    status = run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-uall", "--", "output/"])   # -uall: 새 폴더도 파일 하나하나 나열(대용량 파일 검사용)
    changed_paths = [line[3:] for line in status.stdout.splitlines() if line.strip()]

    if not changed_paths and not kofia_changed:
        log("변경된 파일 없음 - commit/push 생략")
        log("=== 종료 ===\n")
        return 0

    # GitHub는 100MB 넘는 파일 push를 거부함 - 새로 만든 대용량 final_df가 있으면
    # commit까지 해버려 push가 계속 막히는 상황을 만들기 전에 여기서 멈춤
    too_big = []
    for rel in changed_paths:
        path = os.path.join(REPO_ROOT, rel.strip('"'))
        if os.path.isfile(path) and os.path.getsize(path) > 95 * 1024 * 1024:
            too_big.append(f"{rel} ({os.path.getsize(path) / 1024 / 1024:.0f}MB)")
    if too_big:
        log("100MB에 가까운 대용량 파일이 있어 commit/push 하지 않고 중단: " + ", ".join(too_big))
        log("=== 종료(대용량 파일) ===\n")
        return 1

    log(f"변경 파일 {len(changed_paths)}개 감지 - commit/push 진행")
    if changed_paths:
        run(["git", "add", "--", "output/"])
    if kofia_changed:
        run(["git", "add", "--", "data/kofia/"])
        updated_sectors.append(f"금융투자협회 공시({', '.join(kofia_changed)})")

    summary = ", ".join(updated_sectors) if updated_sectors else "변경 감지"
    commit_msg = f"FISIS·협회 데이터 자동 업데이트: {summary}"
    commit_result = run(["git", "commit", "-m", commit_msg])
    log(commit_result.stdout + commit_result.stderr)

    push_result = run(["git", "push", "origin", "main"])
    log(push_result.stdout + push_result.stderr)

    if push_result.returncode != 0:
        log("push 실패!")
        return 1

    log("push 완료")
    from scheduler.notify import notify_updated
    notify_updated(updated_sectors if updated_sectors else ["변경 감지"])
    log("=== 종료 ===\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
