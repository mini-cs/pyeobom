"""세기 명령 모음 (CLAUDE.md 작업 규칙: 수를 적을 때는 명령이나 이 스크립트로 센다).

출력은 수만(값·경로를 내지 않음). 오류는 종료 코드 2와 종류만.

  files <폴더…> [--glob 패턴]      파일 수(.git 안 제외, 한글 경로 그대로)
  sum <숫자…>                       합계(Decimal)
  rows <csv> [--col 이름 --eq 값 | --empty 이름 | --nonempty 이름]   행 수(BOM·CRLF 처리)
  commits <기준> <머리>             기준..머리 커밋 수
  mean <csv> <칸>                   빈 칸을 뺀 평균, 값이 없으면 NA
  tests <파일…>                     테스트 수(.py def test_ / .js·.mjs·.ts test( 줄, 매개변수로 늘어나는 수는 안 셈)
  ai-mistakes [경로]                AI-실수-기록 한 줄 기록의 주체별 수(" · "로 나눈 둘째 칸)
"""

import argparse
import csv
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_TEST_RE = re.compile(r"^\s*(async\s+)?def test_\w*\s*\(")
JS_TEST_RE = re.compile(r"^\s*test\(")
JS_SUFFIXES = {".js", ".mjs", ".ts"}
HEADING = "## 한 줄 기록"


class CountError(Exception):
    """메시지에는 종류만 담는다(값·경로 없음)."""


def count_files(paths: list[str], glob: str | None = None) -> int:
    n = 0
    for folder in paths:
        base = Path(folder)
        if not base.is_dir():
            raise CountError("폴더가 아님")
        for p in base.rglob(glob or "*"):
            if p.is_file() and ".git" not in p.relative_to(base).parts:
                n += 1
    return n


def total(nums: list[str]) -> Decimal:
    return sum((Decimal(x) for x in nums), Decimal(0))


def _read_rows(path: str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def count_rows(
    path: str, col: str | None = None, eq: str = "", empty: str | None = None, nonempty: str | None = None
) -> int:
    rows = _read_rows(path)
    if col is not None:
        return sum(1 for r in rows if r[col] == eq)
    if empty is not None:
        return sum(1 for r in rows if not (r[empty] or "").strip())
    if nonempty is not None:
        return sum(1 for r in rows if (r[nonempty] or "").strip())
    return len(rows)


def count_commits(base: str, head: str, repo: Path | None = None) -> int:
    result = subprocess.run(["git", "rev-list", "--count", f"{base}..{head}"], cwd=repo, capture_output=True)
    if result.returncode != 0:
        raise CountError("git 명령 실패")
    return int(result.stdout.decode("utf-8").strip())


def mean(path: str, col: str) -> Decimal | None:
    values = [Decimal(r[col].strip()) for r in _read_rows(path) if (r[col] or "").strip()]
    return sum(values, Decimal(0)) / len(values) if values else None


def count_tests(paths: list[str]) -> int:
    n = 0
    for path in paths:
        suffix = Path(path).suffix
        if suffix == ".py":
            pattern = PY_TEST_RE
        elif suffix in JS_SUFFIXES:
            pattern = JS_TEST_RE
        else:
            raise CountError("테스트 파일 종류가 아님")
        text = Path(path).read_bytes().decode("utf-8-sig")
        n += sum(1 for line in text.splitlines() if pattern.match(line))
    return n


def count_ai_mistakes(path: Path = ROOT / "docs" / "AI-실수-기록.md") -> dict[str, int]:
    counts: dict[str, int] = {}
    inside = False
    for line in Path(path).read_bytes().decode("utf-8-sig").splitlines():
        if line.startswith("## "):
            inside = line.startswith(HEADING)
            continue
        if inside and line.startswith("- ") and " · " in line:
            subject = line.split(" · ")[1].strip()
            counts[subject] = counts.get(subject, 0) + 1
    return counts


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="세기 명령 모음(수만 출력)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("files")
    p.add_argument("paths", nargs="+")
    p.add_argument("--glob")
    p = sub.add_parser("sum")
    p.add_argument("nums", nargs="+")
    p = sub.add_parser("rows")
    p.add_argument("path")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--col")
    group.add_argument("--empty")
    group.add_argument("--nonempty")
    p.add_argument("--eq")
    p = sub.add_parser("commits")
    p.add_argument("base")
    p.add_argument("head")
    p = sub.add_parser("mean")
    p.add_argument("path")
    p.add_argument("col")
    p = sub.add_parser("tests")
    p.add_argument("paths", nargs="+")
    p = sub.add_parser("ai-mistakes")
    p.add_argument("path", nargs="?", default=str(ROOT / "docs" / "AI-실수-기록.md"))
    return parser.parse_args(argv)


def _run(args: argparse.Namespace) -> list[str]:
    if args.cmd == "files":
        return [str(count_files(args.paths, args.glob))]
    if args.cmd == "sum":
        return [str(total(args.nums))]
    if args.cmd == "rows":
        if (args.col is None) != (args.eq is None):  # 하나만 오면 필터를 무시하거나 빈 칸을 세어 틀린 수가 나온다
            raise CountError("--col과 --eq는 함께 써야 함")
        eq = args.eq if args.eq is not None else ""
        return [str(count_rows(args.path, col=args.col, eq=eq, empty=args.empty, nonempty=args.nonempty))]
    if args.cmd == "commits":
        return [str(count_commits(args.base, args.head))]
    if args.cmd == "mean":
        value = mean(args.path, args.col)
        return ["NA" if value is None else str(value)]
    if args.cmd == "tests":
        return [str(count_tests(args.paths))]
    counts = count_ai_mistakes(Path(args.path))
    lines = [f"{k}\t{v}" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return lines + [f"합계\t{sum(counts.values())}"]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parse(argv)
    try:
        lines = _run(args)
    except CountError as exc:
        print(f"세기 오류: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # 값·경로가 든 메시지는 내지 않음
        print(f"세기 오류: 예상하지 못한 오류({type(exc).__name__})", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
