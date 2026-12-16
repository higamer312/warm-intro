#!/usr/bin/env python3
"""Print the student's own recent AI prompts. Run only after they agree. Writes no files."""

import argparse
import json
import re
import time
from pathlib import Path

REDACT = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"\b(?:sk|gh[pousr]|xox[bap]|AKIA)[-_A-Za-z0-9]{12,}"), "[secret]"),
    (re.compile(r"(?i)\b(password|passwd|token|api[_ -]?key|secret)\b(\s*(?:is|=|:)\s*)\S+"), r"\1\2[secret]"),
    (re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"), "[secret]"),
    (re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)"), "[phone]"),
]


def clean(text: str) -> str:
    for pattern, replacement in REDACT:
        text = pattern.sub(replacement, text)
    return " ".join(text.split())[:300]


def prompts(home: Path, days: int, now: float | None = None) -> list[str]:
    """Newest first, without repeats or slash commands. Pasted content is not read."""
    since = (now or time.time()) - days * 86400
    found = []
    # (file, text key, time key, time divisor)
    for name, text_key, time_key, scale in (
        (".claude/history.jsonl", "display", "timestamp", 1000),
        (".codex/history.jsonl", "text", "ts", 1),
    ):
        path = home / name
        if not path.is_file():
            continue
        for line in path.read_text(errors="ignore").splitlines():
            try:
                row = json.loads(line)
                when, text = float(row[time_key]) / scale, row[text_key].strip()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if when >= since and len(text) > 15 and not text.startswith(("/", "!")):
                found.append((when, clean(text)))
    return list(dict.fromkeys(text for _, text in sorted(found, reverse=True)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--max-chars", type=int, default=20000)
    args = parser.parse_args()
    used = 0
    for text in prompts(Path.home(), args.days):
        used += len(text)
        if used > args.max_chars:
            break
        print("-", text)
    if not used:
        print("No recent history found.")


if __name__ == "__main__":
    main()
