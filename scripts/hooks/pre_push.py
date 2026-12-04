"""Claude Code PreToolUse 훅 입구: Bash·PowerShell 도구의 git 명령 중 push만 골라 push 전 점검을 돌린다.

점검은 훅 입력의 작업 폴더(cwd)가 속한 저장소 뿌리(worktree면 그 worktree)에서 돈다.
한계: timeout·env·nohup·{ }·if·! 같은 감싸는 모양과 bash -c 는 훅의 if가 부르지 않아 CI·GitHub push 보호가 받친다.

stdin: 훅 입력 JSON(바이트를 UTF-8로 푼다). 종료 코드: 0 통과 · 2 막음(걸림이든 오류든 2).
stderr: 막을 때 Claude에게 보이는 안내(개수만, 값 없음).
로그: measure/out/hook-log/pre_push.tsv (git 밖, 시각·점검 종료 코드·요약 한 줄. 효과 보기 설계 8절 ①)
"""

import json
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG_FILE = ROOT / "measure" / "out" / "hook-log" / "pre_push.tsv"

TOOLS = {"Bash", "PowerShell"}
SEPARATORS = ";&|()\n"
CONTINUATION_RE = re.compile(r"[\\`]\r?\n")  # 줄 이음(bash 백슬래시, PowerShell 백틱)
ASSIGN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
ERROR_PREFIX = "push 전 점검 오류:"
HIT_GUIDE = (
    " — 값은 출력하지 않습니다. push하지 말고 사용자에게 이 개수를 보고하세요."
    " 사용자가 가짜 값으로 승인하면 scripts/push_check_allow.tsv에 해시를 더하는 커밋을 한 뒤 push합니다(해시: --print-hashes)."
)


def _is_push_words(words: list[str]) -> bool:
    while words and ASSIGN_RE.fullmatch(words[0]):
        words.pop(0)
    if not words:
        return False
    name = re.split(r"[/\\]", words[0])[-1]
    if name.lower().endswith(".exe"):
        name = name[:-4]
    if name != "git":
        return False
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GLOBAL_WITH_VALUE else 1
    return i < len(words) and words[i] == "push"


def is_git_push(command: str) -> bool:
    """따옴표를 아는 낱말 나누기로 ;·&·|·괄호·줄바꿈(따옴표 밖) 마다 끊어 git push가 있는지 본다."""
    lex = shlex.shlex(CONTINUATION_RE.sub("", command), posix=True, punctuation_chars=SEPARATORS)
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""  # 주석으로 보면 줄바꿈까지 먹어 뒤의 push를 놓친다(낱말 속 # 도 주석으로 봄)
    try:
        tokens = list(lex)
    except ValueError:
        return True  # 읽을 수 없으면(따옴표가 안 닫힘 등) 점검
    words: list[str] = []
    for token in tokens:
        if token and all(ch in SEPARATORS for ch in token):
            if _is_push_words(words):
                return True
            words = []
        else:
            words.append(token)
    return _is_push_words(words)


def repo_root(cwd: str) -> Path | None:
    """훅 입력의 작업 폴더가 속한 저장소 뿌리(worktree면 그 worktree). 못 찾으면 None."""
    try:
        result = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError):
        return None
    top = result.stdout.decode("utf-8", errors="replace").strip()
    return Path(top) if result.returncode == 0 and top else None


def run_push_check(root: Path = ROOT) -> tuple[int, str]:
    """root(push하는 저장소 뿌리)에서 이 저장소의 push_check.py를 돌린다. 승인 목록은 root의 것."""
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "push_check.py"),
            "--diff",
            "origin/main",
            "--allow",
            str(root / "scripts" / "push_check_allow.tsv"),
        ],
        cwd=root,
        capture_output=True,
        timeout=50,
    )
    if result.returncode == 2:
        err = result.stderr.decode("utf-8", errors="replace").splitlines()
        first = err[0] if err else ""
        return 2, (first if first.startswith(ERROR_PREFIX) else "")  # 고정 글만(값·경로 없음)
    lines = result.stdout.decode("utf-8", errors="replace").splitlines()
    return result.returncode, (lines[0] if lines else "")


def decide(
    payload: str,
    run_check: Callable[[Path], tuple[int, str]],
    log: Callable[[int, str], None] | None = None,
) -> tuple[int, str]:
    try:
        data = json.loads(payload)
        if data.get("tool_name") not in TOOLS or not is_git_push(data["tool_input"]["command"]):
            return 0, ""
        cwd = data.get("cwd")
        if not cwd:
            return 2, "push 전 점검 훅: 작업 폴더(cwd)를 알 수 없어 push를 막았습니다."
        root = repo_root(cwd)
        if root is None:
            return 2, "push 전 점검 훅: 작업 폴더의 git 저장소를 찾지 못해 push를 막았습니다."
        code, summary = run_check(root)
        if code == 0:
            result = (0, "")
        elif code == 1:
            result = (2, summary + HIT_GUIDE)
        else:
            reason = f" {summary}" if summary.startswith(ERROR_PREFIX) else ""
            result = (2, f"push 전 점검 스크립트 오류(종료 코드 {code})로 push를 막았습니다.{reason}")
        if log is not None:
            log(code, summary)
        return result
    except Exception as exc:
        return 2, f"push 전 점검 훅 오류로 막았습니다: {type(exc).__name__}"


def append_log(log_file: Path, code: int, summary: str) -> None:
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with log_file.open("a", encoding="utf-8", newline="\n") as f:
            f.write(f"{stamp}\t{code}\t{summary}\n")
    except OSError:
        pass  # 로그 실패는 판단을 바꾸지 않음


def main() -> int:
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        payload = sys.stdin.buffer.read().decode("utf-8")
    except Exception as exc:
        print(f"push 전 점검 훅 오류로 막았습니다: {type(exc).__name__}", file=sys.stderr)
        return 2
    code, message = decide(payload, run_push_check, lambda c, s: append_log(LOG_FILE, c, s))
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
