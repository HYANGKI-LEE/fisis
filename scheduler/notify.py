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


def _api(method: str, token: str) -> dict:
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def setup() -> int:
    """.env의 토큰으로 봇을 확인하고, 봇에게 보낸 메시지에서 채팅 ID를 찾아 .env에 저장한다. (토큰은 출력하지 않음)"""
    _load_env()
    token = os.environ.get("FISIS_TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print(".env에 FISIS_TELEGRAM_BOT_TOKEN= 줄이 없어요.")
        return 1
    problems = [n for n, bad in (("공백", any(c.isspace() for c in token)), ("따옴표", '"' in token or "'" in token),
                                 ("': ' 없음", ":" not in token), ("bot으로 시작", token.lower().startswith("bot"))) if bad]
    if problems:
        print(f"토큰 모양이 이상해요({', '.join(problems)}). BotFather 메시지에서 토큰만 다시 복사해 .env를 고치세요. 길이={len(token)}")
        return 1
    try:
        me = _api("getMe", token)
    except Exception as e:  # noqa: BLE001
        print(f"토큰 확인 실패: {type(e).__name__} (HTTP 404면 토큰이 틀린 거예요). 길이={len(token)}")
        return 1
    print(f"봇 확인됨: @{me['result']['username']}")
    if os.environ.get("FISIS_TELEGRAM_CHAT_ID", "").strip():
        print("채팅 ID가 .env에 이미 있어요 - 시험 메시지만 보내요.")
        ok = send_telegram("✅ 데이터 알리미 연결 테스트")
        print("시험 메시지 전송:", "성공" if ok else "실패 (채팅 ID가 틀렸거나, 봇 대화창에서 /start를 안 눌렀을 수 있어요)")
        return 0 if ok else 1
    chats = {}
    try:
        hook = _api("getWebhookInfo", token).get("result", {}).get("url", "")
    except Exception:  # noqa: BLE001
        hook = ""
    if hook:
        print("이 봇에는 웹훅이 설정돼 있어서 getUpdates로 메시지를 못 읽어요(다른 프로그램이 이 봇을 쓰는 중일 수 있어요).")
        return 1
    try:
        updates = _api("getUpdates", token).get("result", [])
    except Exception as e:  # noqa: BLE001
        print(f"getUpdates 실패: {type(e).__name__} (HTTP 409면 이 봇을 다른 프로그램이 동시에 읽는 중이에요)")
        return 1
    print(f"봇에게 쌓인 업데이트 {len(updates)}건 (종류: {sorted({k for u in updates for k in u if k != 'update_id'}) or '없음'})")
    for upd in updates:
        msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member") or {}
        if msg.get("chat"):
            chats[msg["chat"]["id"]] = msg["chat"].get("title") or msg["chat"].get("first_name") or "?"
    if not chats:
        print("봇에게 온 메시지가 없어요. 텔레그램에서 봇 대화창을 열어 /start를 보낸 뒤 다시 실행하세요.")
        return 1
    chat_id, name = next(iter(chats.items()))
    print(f"채팅 찾음: {name} (id {chat_id})")
    path = os.path.join(REPO_ROOT, ".env")
    existing = open(path, encoding="utf-8-sig").read() if os.path.isfile(path) else ""
    if "FISIS_TELEGRAM_CHAT_ID" not in existing:
        with open(path, "a", encoding="utf-8") as f:
            f.write(("" if existing.endswith("\n") or not existing else "\n") + f"FISIS_TELEGRAM_CHAT_ID={chat_id}\n")
        print(".env에 FISIS_TELEGRAM_CHAT_ID를 저장했어요.")
    else:
        print(".env에 이미 FISIS_TELEGRAM_CHAT_ID가 있어요(그대로 둠).")
    os.environ["FISIS_TELEGRAM_CHAT_ID"] = str(chat_id)
    print("시험 메시지 전송:", "성공" if send_telegram("✅ 데이터 알리미 연결 테스트") else "실패")
    return 0


if __name__ == "__main__":
    sys.exit(setup())
