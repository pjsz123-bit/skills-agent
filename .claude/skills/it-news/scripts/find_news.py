"""구글 뉴스에서 최근에 나온 기사 목록을 받아 보여 준다.

실행 (day6 폴더에서):
  python3 .claude/skills/it-news/scripts/find_news.py "AI 반도체"
  python3 .claude/skills/it-news/scripts/find_news.py "AI 반도체" "HBM" --days 3   (최근 3일)
  python3 .claude/skills/it-news/scripts/find_news.py "AI chips" --lang en           (영어권 기사)

- 웹 검색이 오늘 기사를 못 찾을 때 쓴다. 최근 하루(기본) 안에 나온 기사만 보도 시각과 함께 보여 준다.
- 여기 나온 주소는 구글 뉴스를 거쳐 가는 주소라 그대로는 출처 링크로 쓸 수 없다.
  제목으로 웹 검색을 해서 언론사 원문 주소를 찾은 뒤 fetch_article.py로 본문을 확인한다.
- 추가로 설치할 것이 없다(파이썬 기본 기능만 사용).
"""

import argparse
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

KST = timezone(timedelta(hours=9))
TIMEOUT = 20
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
REGIONS = {"ko": "hl=ko&gl=KR&ceid=KR:ko", "en": "hl=en-US&gl=US&ceid=US:en"}

# 맥에 새로 설치한 파이썬은 보안 인증서 묶음이 비어 있을 수 있다.
MAC_CERT_FILE = Path("/etc/ssl/cert.pem")
SSL_CONTEXT = ssl.create_default_context()
if not SSL_CONTEXT.cert_store_stats()["x509_ca"] and MAC_CERT_FILE.exists():
    SSL_CONTEXT.load_verify_locations(cafile=str(MAC_CERT_FILE))


def search(query, days, lang):
    """검색어 하나로 기사 목록을 받는다. (기사 목록, 실패 이유)를 돌려준다."""
    words = urllib.parse.quote(f"{query} when:{days}d")
    url = f"https://news.google.com/rss/search?q={words}&{REGIONS[lang]}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=SSL_CONTEXT) as response:
            root = ET.fromstring(response.read())
    except urllib.error.HTTPError as error:
        return [], f"구글 뉴스가 열어 주지 않았습니다. (응답 번호 {error.code})"
    except (OSError, ValueError, ET.ParseError) as error:
        return [], f"목록을 받지 못했습니다. ({error})"

    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        source = (item.findtext("source") or "").strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        try:
            when = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(KST)
        except (TypeError, ValueError):
            when = None
        items.append({"title": title, "source": source, "when": when, "link": (item.findtext("link") or "").strip()})
    return items, ""


def main():
    parser = argparse.ArgumentParser(description="구글 뉴스에서 최근 기사 목록을 받아 보여 줍니다.")
    parser.add_argument("queries", nargs="+", help="검색어 (여러 개 가능)")
    parser.add_argument("--days", type=int, default=1, help="최근 며칠 안의 기사를 볼지 (기본 1)")
    parser.add_argument("--lang", choices=sorted(REGIONS), default="ko", help="ko: 한국어 기사(기본), en: 영어 기사")
    parser.add_argument("--max", type=int, default=15, help="검색어마다 보여 줄 기사 수 (기본 15)")
    args = parser.parse_args()

    now = datetime.now(KST)
    cutoff = now - timedelta(days=args.days)
    print(f"지금: {now:%Y-%m-%d %H:%M} (한국 시각) / {cutoff:%m-%d %H:%M} 이후 기사만 보여 줍니다.")
    total = 0
    for query in args.queries:
        items, reason = search(query, args.days, args.lang)
        print(f"\n===== {query}")
        if reason:
            print(reason)
            continue
        recent = sorted((i for i in items if i["when"] and i["when"] >= cutoff), key=lambda i: i["when"], reverse=True)
        if not recent:
            print("이 기간에 나온 기사가 없습니다. 검색어를 바꾸거나 --days 를 늘려 보세요.")
            continue
        for item in recent[: args.max]:
            print(f"- {item['when']:%m-%d %H:%M} | {item['source']} | {item['title']}")
        total += len(recent[: args.max])
        if len(recent) > args.max:
            print(f"  (이 밖에 {len(recent) - args.max}건 더 있음)")
    print(f"\n모두 {total}건입니다. 시각은 한국 시각입니다.")
    print("주소는 싣지 않았습니다. 쓸 기사는 제목으로 웹 검색해 언론사 원문 주소를 찾아 주세요.")
    return total > 0


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
