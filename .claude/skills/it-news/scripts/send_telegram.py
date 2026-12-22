"""보고서 파일을 텔레그램 봇으로 나에게 보낸다.

실행 (day6 폴더에서):
  python3 .claude/skills/it-news/scripts/send_telegram.py reports/IT뉴스_2026-12-22.md
  python3 .claude/skills/it-news/scripts/send_telegram.py --test       (테스트 메시지 한 번 보내기)
  python3 .claude/skills/it-news/scripts/send_telegram.py --chat-id    (내 채팅 ID 알아내기)
  python3 .claude/skills/it-news/scripts/send_telegram.py 파일 --preview  (보내지 않고 화면으로만 보기)

- 봇 토큰과 채팅 ID는 day6/.env 파일의 TELEGRAM_BOT_TOKEN=, TELEGRAM_CHAT_ID= 줄에서 읽는다.
- 봇 토큰은 비밀번호와 같다. 화면 출력에 토큰이 들어가지 않게 가린다.
- 텔레그램 메시지는 한 번에 4096자까지라, 긴 보고서는 줄 단위로 나눠 여러 번 보낸다.
- 추가로 설치할 것이 없다(파이썬 기본 기능만 사용).
"""

import argparse
import html
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOKEN_NAME = "TELEGRAM_BOT_TOKEN"
CHAT_NAME = "TELEGRAM_CHAT_ID"
MAX_LENGTH = 3500  # 텔레그램 한도는 4096자. 꾸밈 기호가 늘어날 것을 생각해 여유를 둔다
HIDDEN = "(봇 토큰 가림)"

# 맥에 새로 설치한 파이썬은 보안 인증서 묶음이 비어 있을 수 있다.
# 그럴 때는 맥에 기본으로 들어 있는 인증서 묶음을 쓴다(보안 확인은 그대로 유지).
MAC_CERT_FILE = Path("/etc/ssl/cert.pem")
SSL_CONTEXT = ssl.create_default_context()
if not SSL_CONTEXT.cert_store_stats()["x509_ca"] and MAC_CERT_FILE.exists():
    SSL_CONTEXT.load_verify_locations(cafile=str(MAC_CERT_FILE))


def find_env_file():
    """.env 파일을 찾는다. 지금 폴더와 이 스킬이 든 프로젝트 폴더(day6)만 본다.

    더 위쪽 폴더까지 올라가며 찾으면 상관없는 .env의 값을 쓰게 될 수 있어서 범위를 좁혀 둔다.
    """
    folders = [Path.cwd()]
    for parent in Path(__file__).resolve().parents:
        if parent.name == ".claude":  # .claude 폴더가 든 곳이 프로젝트 폴더다
            folders.append(parent.parent)
            break
    for folder in folders:
        candidate = folder / ".env"
        if candidate.is_file():
            return candidate
    return None


def load_setting(name):
    """설정값을 읽는다. 없으면 빈 글자를 돌려준다."""
    value = os.environ.get(name, "").strip()  # 터미널에서 따로 지정했으면 그것을 먼저 쓴다
    env_file = find_env_file()
    if not value and env_file:
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("#") or "=" not in line:
                continue
            key, found = line.split("=", 1)
            if key.strip() == name:
                value = found.strip()
    return value.strip("\"'")


def explain_missing(name):
    """설정이 비어 있을 때 어디를 고치면 되는지 알려 준다."""
    env_file = find_env_file()
    print(f"텔레그램으로 보내지 못했습니다. .env 파일의 {name}= 뒤가 비어 있습니다.")
    if env_file:
        print(f"아래 파일을 열어 값을 넣고 꼭 저장해 주세요.\n  {env_file}")
    else:
        print("day6 폴더에서 아래 명령으로 .env 파일을 만든 뒤 값을 넣어 주세요.\n  cp .env.example .env")


def call(token, method, payload):
    """텔레그램에 요청을 보낸다. (성공 여부, 결과 또는 실패 이유)를 돌려준다."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=20, context=SSL_CONTEXT) as response:
            return True, json.loads(response.read().decode("utf-8")).get("result")
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("description", "")
        except (ValueError, OSError):
            detail = ""
        if error.code in (401, 404):
            reason = "봇 토큰이 틀린 것 같습니다. BotFather에서 토큰을 다시 복사해 넣어 주세요."
        elif error.code == 403:
            reason = "봇이 나에게 메시지를 보낼 수 없습니다. 텔레그램에서 내 봇과의 대화방을 열고 '시작'을 눌러 주세요."
        elif error.code == 400 and "chat not found" in detail:
            reason = "채팅 ID가 틀렸거나, 봇에게 아직 말을 건 적이 없습니다. 봇에게 아무 말이나 보낸 뒤 --chat-id 로 다시 확인해 주세요."
        elif error.code == 429:
            reason = "짧은 시간에 너무 많이 보냈습니다. 잠시 뒤 다시 해 주세요."
        else:
            reason = "텔레그램이 메시지를 받지 않았습니다."
        return False, f"{reason} (응답 번호 {error.code}: {detail.replace(token, HIDDEN)})"
    except (OSError, ValueError) as error:
        # 오류 글에 토큰이 섞여 있을 수 있어 가린 뒤에 보여 준다
        return False, f"인터넷 연결을 확인해 주세요. ({str(error).replace(token, HIDDEN)})"


def to_html(line):
    """마크다운 한 줄을 텔레그램이 알아듣는 꾸밈(굵게, 링크)으로 바꾼다."""
    line = html.escape(line, quote=False)
    heading = re.match(r"^#{1,6}\s+(.*)$", line)
    if heading:
        return "<b>" + heading.group(1).replace("**", "") + "</b>"
    line = re.sub(r"^(\s*)[-*]\s+", r"\1• ", line)
    line = re.sub(r"\[([^\]]+)\]\((https?://[^\s)\"]+)\)", r'<a href="\2">\1</a>', line)
    line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
    return line


def split_chunks(text):
    """긴 글을 줄 단위로 나눈다. 한 덩어리가 MAX_LENGTH를 넘지 않게 한다."""
    chunks, current = [], ""
    for line in text.splitlines():
        while len(line) > MAX_LENGTH:  # 한 줄이 너무 길면 그 줄만 잘라서 보낸다
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:MAX_LENGTH])
            line = line[MAX_LENGTH:]
        if current and len(current) + len(line) + 1 > MAX_LENGTH:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current.strip():
        chunks.append(current)
    return [chunk.strip("\n") for chunk in chunks if chunk.strip()]


def send_text(text, preview=False):
    """글을 텔레그램으로 보낸다. 성공하면 True, 못 보내면 False."""
    chunks = split_chunks(text)
    if not chunks:
        print("보낼 내용이 비어 있습니다.")
        return False
    if preview:
        for number, chunk in enumerate(chunks, 1):
            print(f"----- 메시지 {number}/{len(chunks)} ({len(chunk)}자) -----")
            print("\n".join(to_html(line) for line in chunk.splitlines()))
        print(f"\n미리보기입니다. 실제로 보내지는 않았습니다. (메시지 {len(chunks)}개)")
        return True

    token, chat_id = load_setting(TOKEN_NAME), load_setting(CHAT_NAME)
    for name, value in ((TOKEN_NAME, token), (CHAT_NAME, chat_id)):
        if not value:
            explain_missing(name)
            return False

    for number, chunk in enumerate(chunks, 1):
        payload = {
            "chat_id": chat_id,
            "text": "\n".join(to_html(line) for line in chunk.splitlines()),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        ok, result = call(token, "sendMessage", payload)
        if not ok and "parse entities" in str(result):
            # 꾸밈 기호가 꼬였으면 꾸밈 없이 원래 글 그대로 다시 보낸다
            ok, result = call(
                token, "sendMessage", {"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True}
            )
        if not ok:
            print(f"텔레그램으로 보내지 못했습니다. {result}")
            if number > 1:
                print(f"(메시지 {len(chunks)}개 중 {number - 1}개까지는 보냈습니다.)")
            return False
    print(f"텔레그램으로 보냈습니다. (메시지 {len(chunks)}개) 텔레그램 앱을 확인해 주세요.")
    return True


def show_chat_id():
    """봇에게 최근에 말을 건 대화방의 채팅 ID를 보여 준다."""
    token = load_setting(TOKEN_NAME)
    if not token:
        explain_missing(TOKEN_NAME)
        return False
    ok, result = call(token, "getUpdates", {})
    if not ok:
        print(f"채팅 ID를 확인하지 못했습니다. {result}")
        return False
    chats = {}
    for update in result or []:
        chat = (update.get("message") or update.get("channel_post") or {}).get("chat")
        if chat:
            chats[chat["id"]] = chat.get("title") or chat.get("first_name") or chat.get("username") or ""
    if not chats:
        print("아직 봇이 받은 메시지가 없습니다.")
        print("텔레그램에서 내 봇과의 대화방을 열고 아무 말이나 보낸 뒤, 이 명령을 다시 실행해 주세요.")
        return False
    print("봇에게 말을 건 대화방입니다. 숫자를 .env 파일의 TELEGRAM_CHAT_ID= 뒤에 넣어 주세요.")
    for chat_id, name in chats.items():
        print(f"  {chat_id}  ({name})")
    return True


def main():
    parser = argparse.ArgumentParser(description="보고서 파일을 텔레그램으로 보냅니다.")
    parser.add_argument("file", nargs="?", help="보낼 보고서 파일 (.md 또는 .txt)")
    parser.add_argument("--test", action="store_true", help="테스트 메시지를 한 번 보냅니다")
    parser.add_argument("--chat-id", action="store_true", help="내 채팅 ID를 알아냅니다")
    parser.add_argument("--preview", action="store_true", help="보내지 않고 화면으로만 봅니다")
    args = parser.parse_args()

    if args.chat_id:
        return show_chat_id()
    if args.test:
        return send_text("테스트 메시지입니다. 이 글이 보이면 텔레그램 알림이 잘 연결된 것입니다.", args.preview)
    if not args.file:
        parser.print_help()
        return False
    path = Path(args.file)
    if not path.is_file():
        print(f"보낼 파일을 찾지 못했습니다. 파일 이름과 위치를 확인해 주세요.\n  {path.resolve()}")
        return False
    return send_text(path.read_text(encoding="utf-8-sig"), args.preview)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
