import json
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[2] / ".claude" / "settings.json"


def handler(tool: str) -> dict:
    return {
        "type": "command",
        "if": f"{tool}(git *)",
        "command": "python",
        "args": ["${CLAUDE_PROJECT_DIR}/scripts/hooks/pre_push.py"],
        "onFailure": "block",
        "timeout": 60,
    }


def test_settings_keeps_plugins_and_has_push_hook():
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    assert settings["enabledPlugins"] == {"watch@claude-video": True}
    groups = settings["hooks"]["PreToolUse"]
    assert len(groups) == 1
    assert groups[0]["matcher"] == "Bash|PowerShell"
    # if 규칙 하나는 도구 하나만 가리키므로 도구마다 처리기를 둔다
    assert groups[0]["hooks"] == [handler("Bash"), handler("PowerShell")]
