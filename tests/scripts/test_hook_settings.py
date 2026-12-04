import json
from pathlib import Path

SETTINGS = Path(__file__).resolve().parents[2] / ".claude" / "settings.json"

EXPECTED_HANDLER = {
    "type": "command",
    "if": "Bash(git *)",
    "command": "python",
    "args": ["${CLAUDE_PROJECT_DIR}/scripts/hooks/pre_push.py"],
    "onFailure": "block",
    "timeout": 60,
}


def test_settings_keeps_plugins_and_has_push_hook():
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    assert settings["enabledPlugins"] == {"watch@claude-video": True}
    groups = [g for g in settings["hooks"]["PreToolUse"] if g.get("matcher") == "Bash"]
    assert len(groups) == 1
    assert groups[0]["hooks"] == [EXPECTED_HANDLER]
