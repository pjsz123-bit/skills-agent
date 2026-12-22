"""보고서(.md) 파일을 PDF로 바꿔 같은 폴더에 저장한다.

실행 (day6 폴더에서):
  python3 .claude/skills/it-news/scripts/make_pdf.py reports/IT뉴스_2026-12-22.md
  → reports/IT뉴스_2026-12-22.pdf 가 만들어진다.

- 보고서를 먼저 LibreOffice 문서(.fodt)로 바꾼 뒤, 맥에 설치된 LibreOffice로 PDF를 만든다.
- 보고서에서 쓰는 꾸밈(제목 #, 굵게 **, 목록 -, 링크)만 알아듣는다.
- 기사 한 건이 쪽 사이에서 갈라지지 않게 하고, 맨 뒤에 '출처 주소' 목록을 붙인다(종이로 뽑아도 주소가 보이게).
- 같은 이름의 PDF가 이미 있으면 새로 만든 것으로 바꾼다.
- 추가로 설치할 것이 없다(파이썬 기본 기능 + LibreOffice).
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

SOFFICE = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
FONT = "Apple SD Gothic Neo"  # 맥에 기본으로 들어 있는 한글 글꼴
TIMEOUT = 120  # LibreOffice가 이 시간(초) 안에 끝나지 않으면 멈춘다
# LibreOffice가 한글 글꼴을 찾도록 알려 줄 글꼴 폴더 (알려 주지 않으면 한글이 빈칸으로 나온다)
FONT_DIRS = [
    Path("/System/Library/Fonts"),
    Path("/Library/Fonts"),
    Path.home() / "Library/Fonts",
    SOFFICE.parent.parent / "Resources" / "fonts" / "truetype",
]
LINK_PATTERN = re.compile(r"\[([^\]]+)\]\((https?://[^\s)\"]+)\)")

# 문서 틀. 글꼴은 영문·한글 모두 같은 것으로 지정한다(한글 쪽을 빼면 한글이 빈칸으로 나온다).
TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<office:document
  xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
  xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
  xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
  xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"
  xmlns:xlink="http://www.w3.org/1999/xlink"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.text">
<office:meta><dc:title>{title}</dc:title></office:meta>
<office:font-face-decls>
  <style:font-face style:name="본문글꼴" svg:font-family="'{font}'"/>
</office:font-face-decls>
<office:styles>
  <style:default-style style:family="paragraph">
    <style:paragraph-properties fo:line-height="150%" fo:margin-top="0cm" fo:margin-bottom="0.12cm"/>
    <style:text-properties style:font-name="본문글꼴" style:font-name-asian="본문글꼴" style:font-name-complex="본문글꼴"
      fo:font-size="11pt" style:font-size-asian="11pt" style:font-size-complex="11pt"
      fo:language="ko" fo:country="KR" style:language-asian="ko" style:country-asian="KR"/>
  </style:default-style>
  <style:style style:name="본문" style:family="paragraph"/>
  <style:style style:name="큰제목" style:family="paragraph">
    <style:paragraph-properties fo:margin-bottom="0.5cm" fo:keep-with-next="always"/>
    <style:text-properties fo:font-size="20pt" style:font-size-asian="20pt" fo:font-weight="bold" style:font-weight-asian="bold"/>
  </style:style>
  <style:style style:name="작은제목" style:family="paragraph">
    <style:paragraph-properties fo:margin-top="0.55cm" fo:margin-bottom="0.15cm" fo:keep-with-next="always"/>
    <style:text-properties fo:font-size="14pt" style:font-size-asian="14pt" fo:font-weight="bold" style:font-weight-asian="bold"/>
  </style:style>
  <style:style style:name="목록" style:family="paragraph">
    <style:paragraph-properties fo:margin-left="0.5cm" fo:text-indent="-0.4cm" fo:keep-together="always"/>
  </style:style>
  <style:style style:name="목록이음" style:family="paragraph">
    <style:paragraph-properties fo:margin-left="0.5cm" fo:text-indent="-0.4cm" fo:keep-together="always" fo:keep-with-next="always"/>
  </style:style>
  <style:style style:name="주소" style:family="paragraph">
    <style:paragraph-properties fo:line-height="130%" fo:margin-bottom="0.08cm"/>
    <style:text-properties fo:font-size="8.5pt" style:font-size-asian="8.5pt" fo:color="#555555"/>
  </style:style>
  <style:style style:name="굵게" style:family="text">
    <style:text-properties fo:font-weight="bold" style:font-weight-asian="bold"/>
  </style:style>
  <style:style style:name="링크" style:family="text">
    <style:text-properties fo:color="#1a56b0" style:text-underline-style="solid" style:text-underline-color="font-color"/>
  </style:style>
</office:styles>
<office:automatic-styles>
  <style:page-layout style:name="쪽">
    <style:page-layout-properties fo:page-width="21cm" fo:page-height="29.7cm" fo:margin="2cm"/>
  </style:page-layout>
</office:automatic-styles>
<office:master-styles>
  <style:master-page style:name="Standard" style:page-layout-name="쪽"/>
</office:master-styles>
<office:body><office:text>
{body}
</office:text></office:body>
</office:document>
"""


def bold(text):
    """굵게(**)를 문서 꾸밈으로 바꾼다. 나머지 글자는 안전하게 바꿔 둔다."""
    parts = re.split(r"\*\*(.+?)\*\*", text)
    out = []
    for index, part in enumerate(parts):
        if index % 2:
            out.append(f'<text:span text:style-name="굵게">{escape(part)}</text:span>')
        else:
            out.append(escape(part))
    return "".join(out)


def inline(text):
    """한 줄 안의 링크와 굵게(**)를 문서 꾸밈으로 바꾼다."""
    out, last = [], 0
    for match in LINK_PATTERN.finditer(text):
        out.append(bold(text[last:match.start()]))
        out.append(
            f'<text:a xlink:type="simple" xlink:href={quoteattr(match.group(2))}>'
            f'<text:span text:style-name="링크">{escape(match.group(1))}</text:span></text:a>'
        )
        last = match.end()
    out.append(bold(text[last:]))
    return "".join(out)


def to_document(markdown, title):
    """보고서 글 전체를 LibreOffice 문서(.fodt) 글로 바꾼다."""
    lines = [line for line in markdown.splitlines() if line.strip()]
    is_item = [bool(re.match(r"^\s*[-*]\s+", line)) for line in lines]
    body, sources = [], []
    for index, line in enumerate(lines):
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        item = re.match(r"^\s*[-*]\s+(.*)$", line)
        for name, url in LINK_PATTERN.findall(line):
            if (name, url) not in sources:
                sources.append((name, url))
        if heading:
            style = "큰제목" if len(heading.group(1)) == 1 else "작은제목"
            body.append(f'<text:p text:style-name="{style}">{escape(heading.group(2).replace("**", ""))}</text:p>')
        elif item:
            # 기사 한 건(무슨 일·왜 중요한가·출처)이 쪽 사이에서 갈라지지 않게, 마지막 줄만 빼고 다음 줄과 붙여 둔다
            more = index + 1 < len(lines) and is_item[index + 1]
            style = "목록이음" if more else "목록"
            body.append(f'<text:p text:style-name="{style}">• {inline(item.group(1))}</text:p>')
        else:
            body.append(f'<text:p text:style-name="본문">{inline(line.strip())}</text:p>')
    if sources:
        # 종이로 뽑으면 링크를 누를 수 없으므로, 맨 뒤에 주소를 글자로 적어 둔다
        body.append('<text:p text:style-name="작은제목">출처 주소</text:p>')
        for name, url in sources:
            body.append(f'<text:p text:style-name="주소">{escape(name)}: {escape(url)}</text:p>')
    return TEMPLATE.format(title=escape(title), font=FONT, body="\n".join(body))


def make_pdf(source):
    """PDF를 만든다. 성공하면 PDF 파일 위치를, 실패하면 None을 돌려준다."""
    if not source.is_file():
        print(f"보고서 파일을 찾지 못했습니다. 파일 이름과 위치를 확인해 주세요.\n  {source.resolve()}")
        return None
    if not SOFFICE.exists():
        print("PDF를 만들지 못했습니다. LibreOffice가 설치돼 있지 않습니다.")
        print("https://ko.libreoffice.org 에서 내려받아 '응용 프로그램' 폴더에 설치한 뒤 다시 해 주세요.")
        return None

    target = source.with_suffix(".pdf")
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        document = work / f"{source.stem}.fodt"
        document.write_text(to_document(source.read_text(encoding="utf-8-sig"), source.stem), encoding="utf-8")
        (work / "cache").mkdir()
        (work / "fonts.conf").write_text(
            '<?xml version="1.0"?>\n<fontconfig>\n'
            + "".join(f"  <dir>{folder}</dir>\n" for folder in FONT_DIRS if folder.exists())
            + f"  <cachedir>{work / 'cache'}</cachedir>\n</fontconfig>\n",
            encoding="utf-8",
        )
        env = dict(os.environ, FONTCONFIG_FILE=str(work / "fonts.conf"))
        command = [
            str(SOFFICE),
            # LibreOffice가 이미 열려 있어도 부딪히지 않게 임시 설정 폴더를 따로 쓴다
            f"-env:UserInstallation={(work / 'profile').as_uri()}",
            "--headless",
            "--convert-to", "pdf:writer_pdf_Export",
            "--outdir", str(work),
            str(document),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT, env=env)
        except subprocess.TimeoutExpired:
            print(f"PDF를 만들지 못했습니다. LibreOffice가 {TIMEOUT}초 안에 끝나지 않았습니다. 잠시 뒤 다시 해 주세요.")
            return None
        made = work / f"{source.stem}.pdf"
        if not made.is_file() or made.stat().st_size == 0:
            print("PDF를 만들지 못했습니다. LibreOffice가 알려 준 내용은 아래와 같습니다.")
            print((result.stderr or result.stdout).strip() or "(알려 준 내용 없음)")
            return None
        try:
            shutil.copyfile(made, target)
        except OSError as error:
            print(f"PDF를 저장하지 못했습니다. 같은 이름의 PDF가 다른 프로그램에 열려 있는지 확인해 주세요. ({error})")
            return None
    return target


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print("사용법: python3 make_pdf.py 보고서파일.md")
        return False
    target = make_pdf(Path(sys.argv[1]))
    if not target:
        return False
    print(f"PDF로 저장했습니다. ({target.stat().st_size // 1024}KB)\n  {target.resolve()}")
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
