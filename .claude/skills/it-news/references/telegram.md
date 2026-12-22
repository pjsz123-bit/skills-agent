# 텔레그램으로 보고서 보내기

사용자가 텔레그램으로 보내 달라고 했을 때만 쓴다. 경로는 모두 작업 폴더(`day6`) 기준이다.

## 보내기

```
python3 .claude/skills/it-news/scripts/send_telegram.py reports/IT뉴스_{날짜}.md
```

- 방금 만든 보고서 파일의 경로를 그대로 넣는다. 주제가 있는 보고서는 이름에 주제가 붙어 있다(예: `reports/IT뉴스_2026-12-22_AI반도체.md`). 같은 날 만든 다른 보고서를 잘못 보내면 되돌릴 수 없으니 파일 이름을 확인하고 보낸다.
- PDF가 아니라 보고서(.md)의 글을 메시지로 보낸다. 긴 보고서는 스크립트가 알아서 나눠 보낸다.
- 스크립트가 `.env`의 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`를 읽는다. `.env` 파일을 직접 열어 보거나 토큰을 화면에 출력하지 않는다. 토큰은 비밀번호와 같다.
- 보내기 전에 모양만 보고 싶으면 끝에 `--preview`를 붙인다(실제로 보내지 않음).
- 보내지 못했다면 스크립트가 알려 준 이유를 그대로 전하고, 아래 "처음 한 번 설정"을 안내한다. 성공한 것처럼 말하지 않는다.

## 처음 한 번 설정

설정이 비어 있을 때 사용자에게 안내할 순서다.

1. 텔레그램에서 `@BotFather`를 찾아 `/newbot`을 보내고, 안내에 따라 봇을 만든다. 마지막에 나오는 토큰을 복사한다.
2. `day6` 폴더에서 `cp .env.example .env`로 설정 파일을 만들고, `TELEGRAM_BOT_TOKEN=` 뒤에 토큰을 붙여 넣는다.
3. 텔레그램에서 방금 만든 봇과의 대화방을 열어 "시작"을 누르고 아무 말이나 보낸다.
4. `python3 .claude/skills/it-news/scripts/send_telegram.py --chat-id`를 실행해 나온 숫자를 `TELEGRAM_CHAT_ID=` 뒤에 넣는다.
5. `python3 .claude/skills/it-news/scripts/send_telegram.py --test`로 테스트 메시지가 오는지 확인한다.

토큰은 대화창에 붙여 넣지 말고 `.env` 파일에만 적도록 안내한다.
