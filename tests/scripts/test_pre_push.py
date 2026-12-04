# 가짜 값은 이어 붙여 만든다(이 파일이 push 전 점검에 걸리지 않게)
import json
import subprocess
import sys

import pytest

from scripts.hooks.pre_push import ROOT, append_log, decide, is_git_push, run_push_check
from tests.scripts.conftest import GitRepo

HOOK = ROOT / "scripts" / "hooks" / "pre_push.py"
MAIL = "someone" + "@" + "fake.test"


def payload(command: str, tool: str = "Bash", cwd=ROOT) -> str:
    data = {"tool_name": tool, "tool_input": {"command": command}}
    if cwd is not None:
        data["cwd"] = str(cwd)
    return json.dumps(data, ensure_ascii=False)


class Recorder:
    def __init__(self, result=(0, "")):
        self.result = result
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


# --- push 골라내기 ---


@pytest.mark.parametrize(
    "command, expected",
    [
        ("git push", True),
        ("git push -u origin feat/x", True),
        ("cd /d/repo && git push origin HEAD", True),
        ("GIT_TRACE=1 git push", True),
        ("git -C ../pyeobom push", True),
        ("git -c http.extraHeader=x push --dry-run", True),
        ('"/c/Program Files/Git/cmd/git.exe" push', True),
        ("git status", False),
        ('git commit -m "push 전 점검"', False),
        ('echo "git push"', False),
    ],
)
def test_is_git_push_shapes(command, expected):
    assert is_git_push(command) is expected


def test_is_git_push_more():
    assert is_git_push("git add .\ngit push") is True
    assert is_git_push("git --git-dir=.git push") is True
    assert is_git_push('git push "끝 따옴표 없음') is True  # 읽을 수 없으면 점검
    assert is_git_push("git log --grep=push") is False
    assert is_git_push('bash -c "git push"') is False  # 못 잡는 모양(설계 12절) — CI·GitHub push 보호가 받침


MULTILINE_COMMIT = 'git commit -m "첫 줄\n둘째 줄"'
HEREDOC_COMMIT = "git commit -m \"$(cat <<'EOF'\n제목; 고침\n\ngit push 막힘 시험 | 결과\nEOF\n)\""


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "승인 목록 해시 추가; 가짜 메일 1"',
        'git commit -m "a | b"',
        'grep "a\\|b" f && git status',
        "echo 'x; y' && git log",
        MULTILINE_COMMIT,
        HEREDOC_COMMIT,
    ],
)
def test_quoted_separators_are_not_push(command):
    assert is_git_push(command) is False


@pytest.mark.parametrize(
    "command",
    [
        "git status; git push",
        "git status|git push",
        "git status&git push",
        "(git push)",
        "echo $(git push)",
        'git push "a|b"',
        "ls > out.txt && git push",
    ],
)
def test_separators_outside_quotes_still_split(command):
    assert is_git_push(command) is True


def test_commit_not_blocked_when_branch_has_hits():
    check = Recorder((1, "push 전 점검: … → 걸림"))
    assert decide(payload(HEREDOC_COMMIT), check) == (0, "")
    assert check.calls == []


# --- 판단 ---


def test_decide_non_bash_tool_passes():
    check = Recorder()
    assert decide(payload("git push", tool="Read"), check) == (0, "")
    assert check.calls == []


def test_decide_non_push_git_passes_without_check():
    check, log = Recorder(), Recorder()
    assert decide(payload("git status"), check, log) == (0, "")
    assert check.calls == [] and log.calls == []


def test_decide_push_clean_passes():
    summary = "push 전 점검: … → 통과"
    check, log = Recorder((0, summary)), Recorder()
    assert decide(payload("git push"), check, log) == (0, "")
    assert len(check.calls) == 1
    assert log.calls == [(0, summary)]


def test_decide_push_hits_blocks():
    summary = "push 전 점검: .env 파일 0 · 키 0 · uuid 0 · 메일 1 · 노션·구글 주소 0 · 승인 목록으로 뺌 0 → 걸림"
    check, log = Recorder((1, summary)), Recorder()
    code, message = decide(payload("git push"), check, log)
    assert code == 2
    assert message.startswith(summary)
    assert "push_check_allow.tsv" in message and "--print-hashes" in message
    assert log.calls == [(1, summary)]


def test_decide_check_error_blocks():
    assert decide(payload("git push"), Recorder((2, "")))[0] == 2
    assert decide(payload("git push"), Recorder(RuntimeError("x")))[0] == 2
    assert decide("{깨진 json", Recorder())[0] == 2
    assert decide("", Recorder())[0] == 2


# --- 로그 ---


def test_log_and_message_have_counts_only(git_repo, tmp_path):
    git_repo.git("switch", "-q", "-c", "feat/x")
    git_repo.commit_file("a.md", MAIL + "\n")
    log_file = tmp_path / "log" / "pre_push.tsv"
    code, message = decide(
        payload("git push", cwd=git_repo.path),
        run_push_check,
        lambda c, s: append_log(log_file, c, s),
    )
    assert code == 2
    text = log_file.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) == 1
    assert len(lines[0].split("\t")) == 3
    assert MAIL not in text and MAIL not in message
    assert "메일 1" in lines[0]


def test_append_log_failure_does_not_change_decision(tmp_path):
    blocker = tmp_path / "f"
    blocker.write_text("파일", encoding="utf-8")
    log_file = blocker / "pre_push.tsv"  # 부모가 파일이라 폴더를 만들 수 없음
    summary = "push 전 점검: … → 걸림"
    expected = decide(payload("git push"), Recorder((1, summary)))
    got = decide(payload("git push"), Recorder((1, summary)), lambda c, s: append_log(log_file, c, s))
    assert got == expected


def test_run_push_check_in_temp_repo(git_repo):
    git_repo.git("switch", "-q", "-c", "feat/x")
    code, summary = run_push_check(git_repo.path)
    assert code == 0 and summary.endswith("→ 통과")
    git_repo.commit_file("a.md", MAIL + "\n")
    code, summary = run_push_check(git_repo.path)
    assert code == 1 and "메일 1" in summary


def test_run_push_check_returns_error_line(git_repo):
    git_repo.git("update-ref", "-d", "refs/remotes/origin/main")
    assert run_push_check(git_repo.path) == (2, "push 전 점검 오류: git 명령 실패")


def test_check_error_reason_in_message_and_log():
    reason = "push 전 점검 오류: git 명령 실패"
    log = Recorder()
    code, message = decide(payload("git push"), Recorder((2, reason)), log)
    assert code == 2 and message.endswith(reason)
    assert log.calls == [(2, reason)]
    code, message = decide(payload("git push"), Recorder((2, "")))
    assert code == 2 and "push 전 점검 오류:" not in message


# --- PowerShell 도구 · 작업 폴더(worktree) ---


@pytest.mark.parametrize(
    "command",
    ["git push", "cd D:\\repo; git push", '& "C:\\Program Files\\Git\\cmd\\git.exe" push'],
)
def test_powershell_push_runs_check(command):
    check = Recorder((0, "push 전 점검: … → 통과"))
    assert decide(payload(command, tool="PowerShell"), check) == (0, "")
    assert len(check.calls) == 1


@pytest.mark.parametrize("command", ['git commit -m "a; b"', "Get-ChildItem"])
def test_powershell_non_push_skips_check(command):
    check = Recorder()
    assert decide(payload(command, tool="PowerShell"), check) == (0, "")
    assert check.calls == []


def test_worktree_push_checks_worktree(git_repo, tmp_path):
    wt_path = tmp_path / "wt"
    git_repo.git("worktree", "add", "-q", "-b", "feat/x", str(wt_path))
    GitRepo(wt_path).commit_file("a.md", MAIL + "\n")
    assert decide(payload("git push -u origin feat/x", cwd=wt_path), run_push_check)[0] == 2
    assert decide(payload("git push", cwd=git_repo.path), run_push_check) == (0, "")


def test_push_without_cwd_blocks():
    check = Recorder()
    assert decide(payload("git push", cwd=None), check)[0] == 2
    assert check.calls == []


def test_push_cwd_outside_git_blocks(tmp_path):
    check = Recorder()
    assert decide(payload("git push", cwd=tmp_path), check)[0] == 2
    assert check.calls == []


# --- 주석 · 줄 이음 · 전역 옵션 ---


@pytest.mark.parametrize(
    "command",
    ["git add . # stage\ngit push", "git commit -m wip#2 && git push", "echo a#b; git push"],
)
def test_hash_is_not_comment(command):
    assert is_git_push(command) is True


@pytest.mark.parametrize("command", ["git add . && \\\ngit push", "git add . && `\ngit push", "git \\\r\n  push origin x"])
def test_line_continuation_joined(command):
    assert is_git_push(command) is True


def test_config_env_option_takes_value():
    assert is_git_push("git --config-env x=Y push") is True


# --- 실제 스크립트 실행 ---


def run_hook(data: bytes):
    return subprocess.run([sys.executable, str(HOOK)], input=data, capture_output=True, timeout=60)


def test_main_subprocess_git_status_exit0():
    assert run_hook(payload("git status").encode("utf-8")).returncode == 0


def test_main_subprocess_broken_json_exit2():
    assert run_hook("{깨진 json".encode("utf-8")).returncode == 2


def test_main_reads_utf8_stdin_bytes():
    data = json.dumps(
        {"tool_name": "Bash", "tool_input": {"command": 'git commit -m "한글 메시지"'}}, ensure_ascii=False
    ).encode("utf-8")
    assert run_hook(data).returncode == 0
