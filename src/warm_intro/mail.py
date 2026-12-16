"""Open a draft in Apple Mail. This never sends; the student presses Send."""

import subprocess

# Values are passed as arguments, never pasted into the script text.
SCRIPT = """
on run argv
  tell application "Mail"
    set m to make new outgoing message with properties {subject:item 2 of argv, content:item 3 of argv, visible:true}
    tell m to make new to recipient with properties {address:item 1 of argv}
    activate
  end tell
end run
"""


def open_draft(address: str, subject: str, body: str) -> None:
    subprocess.run(
        ["osascript", "-e", SCRIPT, address, subject, body],
        check=True, capture_output=True, text=True, timeout=60,
    )
