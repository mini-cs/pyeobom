# YAML 라이브러리 없이 글로 확인한다
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "push-check.yml"
CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1"
RULE_PREFIX = "- push 전 점검: 더할 줄과 PR 본문에서"
NEW_RULE = (
    "- 이 점검은 `scripts/push_check.py`가 센다. Claude Code가 push할 때는 훅이 자동으로 돌리고,"
    " PR에서는 CI가 다시 센다. 결과가 0이 아니면 위 규칙대로 멈추고 묻는다."
)


def text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_triggers_pull_request_only():
    t = text()
    assert "pull_request:" in t
    assert "types: [opened, synchronize, reopened, edited]" in t
    assert "pull_request_target" not in t


def test_permissions_read_only_and_no_secrets():
    t = text()
    assert "contents: read" in t
    assert "write" not in t
    assert "secrets." not in t


def test_single_pinned_checkout():
    t = text()
    uses = [line.strip() for line in t.splitlines() if line.strip().startswith(("uses:", "- uses:"))]
    assert [u.split("uses:", 1)[1].strip() for u in uses] == [CHECKOUT]
    assert "fetch-depth: 0" in t
    assert "persist-credentials: false" in t


def test_no_expressions_or_env_in_workflow():
    # Actions는 단계 env 값을 실행 기록에 찍으므로 본문을 env로 넘기지 않는다(12/4 CI 시험 ②)
    t = text()
    assert t.count("${{") == 0
    assert t.count("env:") == 0
    assert t.count("PR_BODY") == 0


def test_runs_diff_and_body_checks():
    t = text()
    assert 'scripts/push_check.py --diff "origin/$GITHUB_BASE_REF"' in t
    assert "scripts/push_check.py --github-pr-body" in t
    assert "runs-on: ubuntu-24.04" in t


def test_claude_md_has_push_check_line():
    lines = (ROOT / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    idx = [i for i, line in enumerate(lines) if line.startswith(RULE_PREFIX)]
    assert len(idx) == 1
    assert lines[idx[0] + 1] == NEW_RULE
