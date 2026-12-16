import importlib.util
import json
from pathlib import Path

SKILL = Path(__file__).parent.parent / "skills" / "reddys-internship-aid"
spec = importlib.util.spec_from_file_location("my_history", SKILL / "scripts" / "my_history.py")
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)


def test_history_is_recent_and_redacted(tmp_path):
    (tmp_path / ".claude").mkdir()
    rows = [
        {"display": "help me build a robot arm, mail a@b.com or 919-555-0100", "timestamp": 10_000_000_000},
        {"display": "my password is hunter2 for the robot server", "timestamp": 10_000_000_000},
        {"display": "something from long ago about boats", "timestamp": 1},
        {"display": "/model and some long argument here", "timestamp": 10_000_000_000},
    ]
    (tmp_path / ".claude" / "history.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\nbroken\n")
    out = "\n".join(history.prompts(tmp_path, days=30, now=10_000_000))
    assert "robot arm" in out and "[email]" in out and "[phone]" in out
    for gone in ("a@b.com", "555-0100", "hunter2", "boats", "/model"):
        assert gone not in out


def test_skill_names_only_real_tools():
    server = (SKILL.parent.parent / "src" / "warm_intro" / "server.py").read_text()
    text = (SKILL / "SKILL.md").read_text()
    for tool in ("save_profile", "how_to_find_alumni", "add_contact", "rank_contacts",
                 "save_draft", "open_draft_in_mail", "record_outcome",
                 "save_opening", "list_openings", "follow_ups_due"):
        assert tool in text and f"def {tool}(" in server


def test_skill_references_exist():
    import re
    for name in re.findall(r"references/\w+\.md", (SKILL / "SKILL.md").read_text()):
        assert (SKILL / name).is_file(), name
