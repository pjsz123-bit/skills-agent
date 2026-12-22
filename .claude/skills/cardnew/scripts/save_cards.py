#!/usr/bin/env python3
"""카드뉴스 HTML(cards.html)을 카드 한 장씩 PNG 이미지로 저장한다.

쓰는 법:
    python3 save_cards.py output/2026-12-22-주제/cards.html
    python3 save_cards.py cards.html --out 다른폴더 --count 8

하는 일:
  1. cards.html 을 눈에 보이지 않는 크롬(Playwright)으로 연다.
  2. class="card" 인 상자를 차례로 찍어 01.png, 02.png … 로 저장한다.
  3. 저장하면서 기본 점검을 한다.
     - 카드 장수가 맞는가 (기본 8장)
     - 카드 크기가 1080x1080 인가
     - 한글이 네모(□)로 깨지지 않는가
     - 글자가 카드 밖으로 나가거나 잘리지 않는가
     - 글 상자끼리 겹치지 않는가

끝날 때 돌려주는 값:
  0 = 저장했고 점검에서 문제를 찾지 못함
  1 = 저장은 했지만 고칠 점이 있음 (화면에 적어 준다)
  2 = 저장하지 못함 (파일 없음, Playwright 미설치 등)

점검은 눈으로 보는 확인을 대신하지 못한다. 저장한 이미지는 꼭 직접 열어 본다.
"""

import argparse
import sys
from pathlib import Path

CARD_SIZE = 1080
SKILL_DIR = Path(__file__).resolve().parent.parent

INSTALL_HELP = f"""Playwright(크롬을 대신 움직여 주는 도구)가 준비되지 않았습니다.
아래 두 줄을 차례로 실행한 뒤 다시 시도하세요.

    python3 -m pip install -r {SKILL_DIR / 'requirements.txt'}
    python3 -m playwright install chromium

(.venv 를 쓰는 경우 python3 대신 .venv/bin/python 으로 실행합니다.
 GitHub Actions 등 리눅스에서는 두 번째 줄을
 python3 -m playwright install --with-deps chromium 으로 바꾸고,
 한글 글꼴이 없으면 sudo apt-get install -y fonts-noto-cjk 도 실행합니다.)"""

# 카드 한 장 안에서 문제를 찾는 코드. 브라우저 안에서 돈다.
CHECK_JS = r"""
(card) => {
  const problems = [];
  const cardBox = card.getBoundingClientRect();
  const TOL = 1.5;
  const short = (el) => {
    const t = (el.innerText || '').replace(/\s+/g, ' ').trim();
    return '"' + (t.length > 18 ? t.slice(0, 18) + '…' : t) + '"';
  };

  // 글자를 직접 담고 있는 상자만 고른다.
  const blocks = [...card.querySelectorAll('*')].filter((el) => {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
    return [...el.childNodes].some(
      (n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim() !== ''
    );
  });

  // 글자가 실제로 차지하는 자리(줄 단위)를 잰다.
  const textRects = (el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return [...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0);
  };

  const info = blocks.map((el) => {
    const rects = textRects(el);
    if (rects.length === 0) return null;
    const box = {
      left: Math.min(...rects.map((r) => r.left)),
      top: Math.min(...rects.map((r) => r.top)),
      right: Math.max(...rects.map((r) => r.right)),
      bottom: Math.max(...rects.map((r) => r.bottom)),
    };
    return { el, box };
  }).filter(Boolean);

  for (const { el, box } of info) {
    // 1) 카드 밖으로 나간 글자
    if (box.left < cardBox.left - TOL || box.right > cardBox.right + TOL ||
        box.top < cardBox.top - TOL || box.bottom > cardBox.bottom + TOL) {
      problems.push('글자가 카드 밖으로 나갑니다: ' + short(el));
      continue;
    }
    // 2) 가장자리에 너무 붙은 글자 (휴대폰 화면에서 잘려 보인다)
    const margin = Math.min(box.left - cardBox.left, cardBox.right - box.right,
                            box.top - cardBox.top, cardBox.bottom - box.bottom);
    if (margin < 40) {
      problems.push('글자가 카드 가장자리에 너무 붙었습니다(여백 ' +
                    Math.round(margin) + 'px): ' + short(el));
    }
    // 3) 넘쳐서 가려진 글자 (overflow: hidden 인 상자에 다 안 들어감)
    let p = el;
    while (p && p !== card.parentElement) {
      const s = getComputedStyle(p);
      const clips = s.overflowX !== 'visible' || s.overflowY !== 'visible';
      if (clips && (p.scrollHeight > p.clientHeight + 2 || p.scrollWidth > p.clientWidth + 2)) {
        problems.push('글이 상자에 다 들어가지 않아 잘립니다: ' + short(p));
        break;
      }
      p = p.parentElement;
    }
    // 4) 너무 작은 글자
    const size = parseFloat(getComputedStyle(el).fontSize);
    if (size < 28) {
      problems.push('글자가 작습니다(' + Math.round(size) + 'px, 28px 이상 권장): ' + short(el));
    }
  }

  // 5) 서로 겹치는 글 상자
  for (let i = 0; i < info.length; i++) {
    for (let j = i + 1; j < info.length; j++) {
      const a = info[i], b = info[j];
      if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
      const w = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
      const h = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
      if (w > 4 && h > 4) {
        problems.push('글자가 겹칩니다: ' + short(a.el) + ' 와 ' + short(b.el));
      }
    }
  }
  return [...new Set(problems)];
}
"""

# 한글이 네모로 깨지는지 본다. 글꼴에 한글이 없으면 어떤 글자든 똑같은 네모로 그려진다.
TOFU_JS = r"""
(card) => {
  const family = getComputedStyle(card).fontFamily;
  const draw = (ch) => {
    const c = document.createElement('canvas');
    c.width = 80; c.height = 80;
    const ctx = c.getContext('2d');
    ctx.font = '48px ' + family;
    ctx.textBaseline = 'top';
    ctx.fillText(ch, 8, 8);
    return c.toDataURL();
  };
  const shapes = new Set(['가', '뷁', '힣', '한'].map(draw));
  return { broken: shapes.size === 1, family };
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="cards.html 의 카드를 한 장씩 PNG로 저장합니다.")
    parser.add_argument("html", help="cards.html 파일 경로")
    parser.add_argument("--out", help="이미지를 저장할 폴더 (기본: cards.html 과 같은 폴더)")
    parser.add_argument("--count", type=int, default=8, help="있어야 할 카드 장수 (기본 8)")
    args = parser.parse_args()

    html = Path(args.html).expanduser().resolve()
    if not html.is_file():
        print(f"파일을 찾을 수 없습니다: {html}")
        return 2
    out_dir = Path(args.out).expanduser().resolve() if args.out else html.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(INSTALL_HELP)
        return 2

    problems: list[str] = []
    saved: list[Path] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            # device_scale_factor=1 이어야 1080px 상자가 1080px 이미지로 저장된다.
            page = browser.new_page(
                viewport={"width": 1200, "height": 1200}, device_scale_factor=1
            )
            try:
                page.goto(html.as_uri(), wait_until="networkidle", timeout=30000)
            except PlaywrightError:
                # 웹 글꼴 서버가 느리면 여기로 온다. 받은 데까지로 계속한다.
                problems.append("페이지를 다 불러오기 전에 시간이 지났습니다. 웹 글꼴이 빠졌을 수 있습니다.")
            # 글꼴을 다 받은 뒤에 찍어야 글자 모양과 줄바꿈이 바뀌지 않는다.
            try:
                page.evaluate("() => document.fonts.ready.then(() => true)")
            except PlaywrightError:
                pass
            page.wait_for_timeout(300)

            failed_fonts = page.evaluate(
                "() => [...document.fonts].filter(f => f.status === 'error').map(f => f.family)"
            )
            if failed_fonts:
                names = ", ".join(sorted(set(failed_fonts)))
                problems.append(
                    f"웹 글꼴을 받지 못했습니다({names}). 컴퓨터에 있는 글꼴로 대신 그렸으니 모양을 확인하세요."
                )

            cards = page.locator(".card")
            found = cards.count()
            if found == 0:
                print('카드를 찾지 못했습니다. 카드 한 장마다 class="card" 를 붙여야 합니다.')
                browser.close()
                return 2
            if found != args.count:
                problems.append(f"카드가 {found}장입니다. {args.count}장이어야 합니다.")

            tofu = cards.first.evaluate(TOFU_JS)
            if tofu["broken"]:
                problems.append(
                    "한글이 네모(□)로 깨집니다. 한글 글꼴이 없습니다. "
                    "리눅스라면 sudo apt-get install -y fonts-noto-cjk 를 실행한 뒤 다시 저장하세요."
                )

            for i in range(found):
                card = cards.nth(i)
                number = f"{i + 1:02d}"
                box = card.bounding_box()
                if box is None:
                    problems.append(f"{number}장: 화면에 보이지 않아 저장하지 못했습니다.")
                    continue
                width, height = round(box["width"]), round(box["height"])
                if (width, height) != (CARD_SIZE, CARD_SIZE):
                    problems.append(
                        f"{number}장: 크기가 {width}x{height} 입니다. {CARD_SIZE}x{CARD_SIZE} 이어야 합니다."
                    )
                target = out_dir / f"{number}.png"
                card.screenshot(path=str(target))
                saved.append(target)
                for message in card.evaluate(CHECK_JS):
                    problems.append(f"{number}장: {message}")

            browser.close()
    except PlaywrightError as error:
        text = str(error)
        if "Executable doesn't exist" in text or "playwright install" in text:
            print(INSTALL_HELP)
        else:
            print(f"크롬을 움직이다가 오류가 났습니다:\n{text}")
        return 2

    print(f"이미지 {len(saved)}장을 저장했습니다: {out_dir}")
    for path in saved:
        print(f"  - {path.name}")

    if problems:
        print(f"\n고칠 점 {len(problems)}개:")
        for message in problems:
            print(f"  - {message}")
        print("\ncards.html 을 고친 뒤 이 스크립트를 다시 실행하세요.")
        return 1

    print("\n기본 점검에서 문제를 찾지 못했습니다. 이미지를 직접 열어 눈으로도 확인하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
