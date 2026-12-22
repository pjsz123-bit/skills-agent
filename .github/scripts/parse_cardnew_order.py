#!/usr/bin/env python3
"""카드뉴스 주문서(이슈 본문)에서 주제·대상 독자·강조할 내용을 꺼낸다.

쓰는 곳: .github/workflows/cardnew.yml

이슈 본문은 누가 무엇을 적었을지 모르는 글이다. 그래서 그대로 넘기지 않고
  - 주문서의 세 칸에 적힌 글만 꺼내고
  - 줄바꿈과 특수 기호를 지우고
  - 길이를 자른 뒤
"/cardnew" 뒤에 붙일 한 줄로 만든다.

입력: 환경 변수 ISSUE_BODY (이슈 본문)
출력: $GITHUB_OUTPUT 에 topic, args (없으면 화면에만 보여 준다)
끝날 때 돌려주는 값: 0 = 성공, 1 = 주제가 비어 있음
"""

import os
import re
import sys

# 주문서 칸 이름(.github/ISSUE_TEMPLATE/cardnew.yml 의 label) → (꺼낼 이름, 최대 글자 수)
FIELDS = {
    "주제": ("topic", 60),
    "대상 독자": ("audience", 100),
    "강조할 내용": ("emphasis", 200),
}


def clean(text: str, limit: int) -> str:
    """한 줄짜리 안전한 글로 다듬는다."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)  # 숨은 주석
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)  # 줄바꿈·탭 등
    text = re.sub(r"[|`$<>{}\\\[\]#*]", " ", text)  # 명령·서식으로 읽힐 수 있는 기호
    text = re.sub(r"\s+", " ", text).strip()
    text = text.lstrip("/-— ")  # "/다른명령", "--옵션" 처럼 시작하지 못하게
    if text in ("_No response_", "No response", "None"):  # 빈칸일 때 GitHub가 넣는 말
        return ""
    return text[:limit].strip()


def parse(body: str) -> dict[str, str]:
    """'### 칸 이름' 아래의 글을 칸별로 모은다. 주문서에 없는 칸은 버린다."""
    found: dict[str, list[str]] = {}
    current = None
    for line in body.replace("\r\n", "\n").split("\n"):
        heading = re.match(r"^###\s+(.+?)\s*$", line)
        if heading:
            label = heading.group(1)
            # 같은 칸이 두 번 나오면 처음 것만 쓴다 (본문에 가짜 칸을 덧붙이지 못하게)
            current = label if label in FIELDS and label not in found else None
            if current:
                found[current] = []
            continue
        if current:
            found[current].append(line)

    result = {}
    for label, (name, limit) in FIELDS.items():
        result[name] = clean("\n".join(found.get(label, [])), limit)
    return result


def main() -> int:
    order = parse(os.environ.get("ISSUE_BODY", ""))
    if not order["topic"]:
        print("주문서에서 주제를 찾지 못했습니다. '카드뉴스 주문' 양식으로 이슈를 만들어 주세요.")
        return 1

    args = order["topic"]
    if order["audience"]:
        args += f" | 대상 독자: {order['audience']}"
    if order["emphasis"]:
        args += f" | 강조할 내용: {order['emphasis']}"

    print(f"주제: {order['topic']}")
    print(f"대상 독자: {order['audience'] or '(없음)'}")
    print(f"강조할 내용: {order['emphasis'] or '(없음)'}")

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"topic={order['topic']}\n")
            f.write(f"args={args}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
