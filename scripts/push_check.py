"""push 전 점검 (CLAUDE.md "브랜치 전략" push 전 점검을 그대로 센다).

센다: 더하거나 바뀐 .env 파일(.env.example 제외), 키 접두어 4종 바로 뒤 영문·숫자, uuid 모양,
메일 모양(example.com 계열·mail.pyeobom.help·공개 연락처 전체 주소 제외), 노션·설문·시트·드라이브 주소.
diff는 덩이 안의 더한 줄만, 앞 "+" 하나를 떼고 센다. 출력은 개수만(값·줄 내용·경로를 내지 않음).

종료 코드: 0 통과 · 1 걸림 · 2 오류.

걸렸을 때 승인 순서:
  걸림 → 멈추고 개수를 사용자에게 보고 → 사용자 승인(가짜 값일 때만)
  → 승인받은 가짜 값을 하나씩 직접 해시로 구해(python -c 로 hashlib.sha256)
    `python scripts/push_check.py --diff origin/main --print-hashes` 출력에 있는지 맞춰 본 뒤
    같은 브랜치에서 scripts/push_check_allow.tsv에 더하는 커밋 → push
    (출력된 해시를 한꺼번에 모두 더하지 않는다: 진짜 값이 섞여 있으면 함께 승인된다)
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
ALLOW_FILE = ROOT / "scripts" / "push_check_allow.tsv"
CATEGORIES = ("env_files", "keys", "uuids", "mails", "urls")

KEY_RE = re.compile(r"(?<![A-Za-z0-9])(sb_secret_|sb_publishable_|eyJ|re_)[A-Za-z0-9]")
KEY_RUN_RE = re.compile(r"[A-Za-z0-9_-]+")
# re.ASCII: 유니코드 \b는 한글도 낱말 글자로 봐 "아이디<uuid>가" 같은 모양을 놓친다
UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b", re.ASCII)
MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
URL_RE = re.compile(
    r"notion\.(so|site|com)|docs\.google\.com/(forms|spreadsheets|document)|forms\.gle|drive\.google\.com",
    re.IGNORECASE,
)
URL_EDGE = "()[]<>{}\"'`,.;:"
ALLOW_LINE_RE = re.compile(r"[0-9a-f]{64}\t[^\t]+\t\d{4}-\d{2}-\d{2}\t[^\t]+")


class Hit(NamedTuple):
    category: str
    value: str


class CheckError(Exception):
    """메시지에는 종류와 줄 번호만 담는다(값·경로 없음)."""


def _mail_allowed(address: str, domain: str) -> bool:
    domain = domain.lower()
    return (
        address.lower() == "pyeobom@gmail.com"
        or domain == "example.com"
        or domain.endswith(".example.com")
        or domain == "mail.pyeobom.help"
    )


def _line_hits(line: str) -> list[Hit]:
    hits = []
    for m in KEY_RE.finditer(line):
        hits.append(Hit("keys", KEY_RUN_RE.match(line, m.start()).group(0)))
    for m in UUID_RE.finditer(line):
        hits.append(Hit("uuids", m.group(0)))
    for m in MAIL_RE.finditer(line):
        if not _mail_allowed(m.group(0), m.group(1)):
            hits.append(Hit("mails", m.group(0)))
    for token in re.finditer(r"\S+", line):
        for _ in URL_RE.finditer(token.group(0)):
            hits.append(Hit("urls", token.group(0).strip(URL_EDGE)))
    return hits


def find_hits_in_text(text: str) -> list[Hit]:
    return [hit for line in text.splitlines() for hit in _line_hits(line)]


def find_hits_in_diff(diff_text: str) -> list[Hit]:
    hits, in_hunk = [], False
    # splitlines()는   같은 글자에서도 끊어 더한 줄 뒷부분을 놓치므로 줄바꿈으로만 나눈다
    for raw in diff_text.split("\n"):
        line = raw.removesuffix("\r")
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            hits.extend(_line_hits(line[1:]))
    return hits


def env_file_hits(paths: list[str]) -> list[Hit]:
    hits = []
    for path in paths:
        name = path.replace("\\", "/").rsplit("/", 1)[-1]
        if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
            hits.append(Hit("env_files", path))
    return hits


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_allow(path: Path) -> set[str]:
    if not path.exists():
        return set()
    allowed = set()
    try:
        text = path.read_bytes().decode("utf-8", errors="replace")
    except OSError as exc:
        raise CheckError("승인 목록 읽기 실패") from exc
    for n, raw in enumerate(text.split("\n"), start=1):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith("#"):
            continue
        if not ALLOW_LINE_RE.fullmatch(line):
            raise CheckError(f"승인 목록 {n}번째 줄 형식 오류")
        allowed.add(line.split("\t", 1)[0])
    return allowed


def summarize(hits: list[Hit], allow: set[str]) -> dict[str, int]:
    counts = {category: 0 for category in CATEGORIES}
    counts["allowed"] = 0
    for hit in hits:
        if sha256_hex(hit.value) in allow:
            counts["allowed"] += 1
        else:
            counts[hit.category] += 1
    return counts


def format_summary(counts: dict[str, int]) -> str:
    verdict = "걸림" if any(counts[c] for c in CATEGORIES) else "통과"
    return (
        f"push 전 점검: .env 파일 {counts['env_files']} · 키 {counts['keys']} · uuid {counts['uuids']}"
        f" · 메일 {counts['mails']} · 노션·구글 주소 {counts['urls']}"
        f" · 승인 목록으로 뺌 {counts['allowed']} → {verdict}"
    )


def _git(args: list[str], repo: Path | None) -> str:
    try:
        result = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=repo, capture_output=True)
    except OSError as exc:
        raise CheckError("git 명령 실패") from exc
    if result.returncode != 0:
        raise CheckError("git 명령 실패")
    return result.stdout.decode("utf-8", errors="replace")


def diff_hits(base: str, head: str = "HEAD", repo: Path | None = None) -> list[Hit]:
    merge_base = _git(["merge-base", base, head], repo).strip()
    content = _git(
        ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", merge_base, head], repo
    )
    names = _git(["diff", "--no-renames", "--name-only", "-z", "--diff-filter=AM", merge_base, head], repo)
    return env_file_hits([p for p in names.split("\0") if p]) + find_hits_in_diff(content)


def _decode_text(data: bytes) -> str:
    # UTF-8로 풀면 UTF-16·바이너리 글은 값이 깨져 아무 표시 없이 통과하므로 오류로 막는다
    if data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in data:
        raise CheckError("UTF-16이나 바이너리 글은 셀 수 없음")
    return data.decode("utf-8", errors="replace")


def _github_pr_body() -> str:
    # 본문을 env로 넘기면 Actions가 실행 기록에 찍으므로 러너의 이벤트 파일에서 직접 읽는다
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes().decode("utf-8"))
        return event["pull_request"]["body"] or ""
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise CheckError("GitHub 이벤트 파일 읽기 실패") from exc


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="push 전 점검(개수만 출력)")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--diff", metavar="BASE", help="BASE와 HEAD의 합류점부터 HEAD까지 더한 줄")
    source.add_argument("--file", metavar="PATH", help="글 파일(계획·지시·PR 본문)")
    source.add_argument("--stdin", action="store_true", help="표준 입력의 글")
    source.add_argument(
        "--github-pr-body", action="store_true", help="GitHub Actions 이벤트 파일(GITHUB_EVENT_PATH)의 PR 본문"
    )
    parser.add_argument("--head", default="HEAD", help="--diff의 끝(기본 HEAD)")
    parser.add_argument("--allow", default=str(ALLOW_FILE), help="승인 목록 파일")
    parser.add_argument("--print-hashes", action="store_true", help="승인 목록에 없는 걸림의 종류와 SHA-256")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parse(argv)
    try:
        return _run(args)
    except CheckError as exc:
        print(f"push 전 점검 오류: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # 예상 밖 오류도 2(걸림 1과 섞이지 않게), 메시지·경로는 내지 않음
        print(f"push 전 점검 오류: 예상하지 못한 오류({type(exc).__name__})", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    allow = load_allow(Path(args.allow))
    if args.diff is not None:
        hits = diff_hits(args.diff, args.head)
    elif args.file is not None:
        try:
            data = Path(args.file).read_bytes()
        except OSError as exc:
            raise CheckError("파일 읽기 실패") from exc
        hits = find_hits_in_text(_decode_text(data))
    elif args.github_pr_body:
        hits = find_hits_in_text(_github_pr_body())
    else:
        hits = find_hits_in_text(_decode_text(sys.stdin.buffer.read()))
    counts = summarize(hits, allow)
    print(format_summary(counts))
    print(json.dumps({key: counts[key] for key in (*CATEGORIES, "allowed")}, ensure_ascii=False))
    if args.print_hashes:
        for hit in hits:
            digest = sha256_hex(hit.value)
            if digest not in allow:
                print(f"{hit.category}\t{digest}")
    return 1 if any(counts[c] for c in CATEGORIES) else 0


if __name__ == "__main__":
    sys.exit(main())
