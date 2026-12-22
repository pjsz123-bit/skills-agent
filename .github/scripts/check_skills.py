#!/usr/bin/env python3
"""스킬과 서브에이전트 파일의 기본 점검.

GitHub Actions에서 main에 푸시될 때 실행된다. 내 컴퓨터에서도 똑같이 돌릴 수 있다.

    python3 .github/scripts/check_skills.py

보는 것
  1. 스킬: SKILL.md 머리말(name, description), 폴더 이름과 name 일치,
     본문에 적힌 scripts/·references/ 파일이 실제로 있는지, 시험 폴더 구성
  2. 서브에이전트: 머리말(name, description), 파일 이름과 name 일치
  3. 파이썬 스크립트: 문법 오류
  4. 비밀값: 토큰처럼 보이는 글자, 저장소에 들어온 .env 파일

문제가 하나라도 있으면 종료 코드 1로 끝나서 Actions 화면에 빨간 표시가 뜬다.
파이썬 기본 기능만 쓰므로 따로 설치할 것이 없다.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # 저장소 맨 위 폴더
SKILLS_DIR = ROOT / ".claude" / "skills"
AGENTS_DIR = ROOT / ".claude" / "agents"

MAX_DESCRIPTION = 1024  # 설명이 이보다 길면 스킬 목록에서 잘릴 수 있다
MAX_SKILL_LINES = 500   # 본문이 이보다 길면 참고 문서로 나누는 편이 좋다

# 토큰처럼 보이는 글자 모양 (이름, 정규식)
SECRET_PATTERNS = [
    ("텔레그램 봇 토큰", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}")),
    ("Anthropic API 키", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("GitHub 토큰", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("AWS 키", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

errors = []    # 꼭 고쳐야 하는 것 (있으면 실패)
warnings = []  # 고치면 좋은 것 (실패로 치지 않음)
passed = []    # 통과한 항목


def rel(path):
    """저장소 기준 경로로 바꿔 읽기 쉽게 한다."""
    return str(Path(path).relative_to(ROOT))


def read_frontmatter(path):
    """파일 맨 위 --- 사이의 '이름: 값' 줄을 읽는다. 없으면 None."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None, lines
    fields = {}
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return fields, lines[i + 1:]
        match = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip().strip("\"'")
    return None, lines  # 닫는 --- 가 없음


def check_name_and_description(path, fields, expected_name, kind):
    """스킬과 에이전트가 함께 쓰는 머리말 점검."""
    name = fields.get("name", "")
    description = fields.get("description", "")
    if not name:
        errors.append(f"{rel(path)}: 머리말에 name이 없습니다.")
    elif name != expected_name:
        errors.append(
            f"{rel(path)}: name이 '{name}'인데 {kind} 이름은 '{expected_name}'입니다. 둘을 같게 맞춰 주세요."
        )
    elif not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        errors.append(f"{rel(path)}: name '{name}'은 영어 소문자·숫자·하이픈(-)만 쓸 수 있습니다.")
    if not description:
        errors.append(f"{rel(path)}: 머리말에 description이 없습니다. 언제 쓰는지 적어 주세요.")
    elif len(description) > MAX_DESCRIPTION:
        errors.append(
            f"{rel(path)}: description이 {len(description)}자입니다. {MAX_DESCRIPTION}자 안으로 줄여 주세요."
        )
    elif len(description) < 30:
        warnings.append(f"{rel(path)}: description이 너무 짧습니다. 언제 불러야 하는지 알 수 있게 적어 주세요.")


def check_skill(folder):
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        errors.append(f"{rel(folder)}: SKILL.md 파일이 없습니다.")
        return
    fields, body = read_frontmatter(skill_md)
    if fields is None:
        errors.append(f"{rel(skill_md)}: 맨 위에 ---로 감싼 머리말이 없거나 닫히지 않았습니다.")
        return
    check_name_and_description(skill_md, fields, folder.name, "폴더")

    if len(body) > MAX_SKILL_LINES:
        warnings.append(
            f"{rel(skill_md)}: 본문이 {len(body)}줄입니다. {MAX_SKILL_LINES}줄이 넘으면 references/로 나누는 편이 좋습니다."
        )

    # 본문에 적힌 딸린 파일이 실제로 있는지
    text = "\n".join(body)
    mentioned = sorted(set(re.findall(r"\b((?:scripts|references|assets)/[A-Za-z0-9_./-]+\.[A-Za-z0-9]+)", text)))
    for item in mentioned:
        if not (folder / item).is_file():
            errors.append(f"{rel(skill_md)}: 본문에 적힌 '{item}' 파일이 스킬 폴더에 없습니다.")

    # 반대로, 있는데 본문 어디에도 안 적힌 스크립트
    referenced_text = text
    for ref in (folder / "references").glob("*.md") if (folder / "references").is_dir() else []:
        referenced_text += ref.read_text(encoding="utf-8")
    for script in sorted((folder / "scripts").glob("*.py")) if (folder / "scripts").is_dir() else []:
        if script.name not in referenced_text:
            warnings.append(f"{rel(script)}: SKILL.md나 참고 문서 어디에도 언급되지 않은 스크립트입니다.")

    # 시험 폴더 구성
    evals = folder / "evals"
    if evals.is_dir():
        for case in sorted(p for p in evals.iterdir() if p.is_dir()):
            for needed in ("prompt.md", "case.yaml"):
                if not (case / needed).is_file():
                    errors.append(f"{rel(case)}: 시험 폴더에 {needed}가 없습니다.")
            graders = case / "graders"
            if not graders.is_dir() or not any(graders.glob("*.md")):
                errors.append(f"{rel(case)}: graders/ 폴더에 채점 문장이 하나도 없습니다.")
    else:
        warnings.append(f"{rel(folder)}: 시험(evals/)이 없습니다.")

    passed.append(f"스킬 `{folder.name}` 점검함 (딸린 파일 {len(mentioned)}개 확인)")


def check_agent(path):
    fields, body = read_frontmatter(path)
    if fields is None:
        errors.append(f"{rel(path)}: 맨 위에 ---로 감싼 머리말이 없거나 닫히지 않았습니다.")
        return
    check_name_and_description(path, fields, path.stem, "파일")
    if "tools" in fields and not fields["tools"]:
        errors.append(f"{rel(path)}: tools가 비어 있습니다. 쓸 도구를 적거나 줄을 지워 주세요.")
    if not "\n".join(body).strip():
        errors.append(f"{rel(path)}: 머리말 아래에 지시문이 없습니다.")
    passed.append(f"서브에이전트 `{path.stem}` 점검함 (도구: {fields.get('tools') or '전체'})")


def check_python():
    """파이썬 파일의 문법만 본다. 실행하지는 않는다."""
    files = sorted(
        p for p in ROOT.rglob("*.py")
        if ".git" not in p.parts and ".venv" not in p.parts and "__pycache__" not in p.parts
    )
    bad = 0
    for path in files:
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as error:
            bad += 1
            errors.append(f"{rel(path)}: {error.lineno}번째 줄에 파이썬 문법 오류가 있습니다. ({error.msg})")
    passed.append(f"파이썬 파일 {len(files)}개 문법 확인 (오류 {bad}개)")


def tracked_files():
    """git이 관리하는 파일 목록. git을 못 쓰면 폴더를 직접 훑는다."""
    try:
        output = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8")
        return [ROOT / name for name in output.split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]


def check_secrets():
    files = tracked_files()
    found = 0
    for path in files:
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            found += 1
            errors.append(f"{rel(path)}: 비밀값 파일(.env)이 저장소에 들어 있습니다. .gitignore에 넣고 빼 주세요.")
            continue
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # PDF 같은 글자 파일이 아닌 것은 건너뛴다
        for number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    found += 1
                    # 값 자체는 기록에 남기지 않고 위치만 알린다
                    errors.append(
                        f"{rel(path)}: {number}번째 줄에 {label}처럼 보이는 글자가 있습니다. 지우고, 이미 올렸다면 새로 발급받으세요."
                    )
    passed.append(f"파일 {len(files)}개에서 비밀값 흔적 확인 (발견 {found}건)")


def main():
    skills = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()) if SKILLS_DIR.is_dir() else []
    agents = sorted(AGENTS_DIR.glob("*.md")) if AGENTS_DIR.is_dir() else []
    if not skills and not agents:
        errors.append(".claude/skills 와 .claude/agents 에서 점검할 것을 찾지 못했습니다.")
    for folder in skills:
        check_skill(folder)
    for path in agents:
        check_agent(path)
    check_python()
    check_secrets()

    print("## 기본 점검 결과\n")
    if errors:
        print(f"**꼭 고칠 것이 {len(errors)}건 있습니다.**\n")
    else:
        print("**모두 통과했습니다.**\n")
    for title, items, mark in (("꼭 고칠 것", errors, "❌"), ("고치면 좋은 것", warnings, "⚠️"), ("확인한 것", passed, "✅")):
        if items:
            print(f"### {title}\n")
            for item in items:
                print(f"- {mark} {item}")
            print()
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
