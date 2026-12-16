"""텔레그램 완료 알림. 데이터가 실제로 갱신됐을 때만 호출해서 한 통 보낸다.

.env(또는 환경변수 / GitHub Secrets)에 두 값이 있어야 동작하고, 없으면 조용히 건너뛴다.
  FISIS_TELEGRAM_BOT_TOKEN   BotFather가 준 토큰
  FISIS_TELEGRAM_CHAT_ID     알림 받을 대화방 번호
알림이 실패해도 업데이트 자체에는 영향을 주지 않는다(예외를 삼키고 False 반환).
"""
import json
import os
import sys
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)


def _load_env() -> None:
    import config  # .env 읽기 로직 재사용 (python-dotenv 없어도 동작)
    path = os.path.join(REPO_ROOT, ".env")
    if os.path.isfile(path):
        config._read_env_file(path)  # 이미 있는 환경변수는 덮어쓰지 않음


def send_telegram(text: str) -> bool:
    try:
        _load_env()
        token = os.environ.get("FISIS_TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("FISIS_TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat_id:
            return False
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status == 200
    except Exception:  # noqa: BLE001  알림 실패가 업데이트를 망치면 안 됨 (토큰이 에러 메시지에 섞일 수 있어 내용도 출력하지 않음)
        return False


def notify_updated(lines: list[str]) -> bool:
    return send_telegram("✅ FISIS 데이터 업데이트 완료\n" + "\n".join(lines))
