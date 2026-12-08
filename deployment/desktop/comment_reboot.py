"""Comment @reboot desktop launcher lines. Every other crontab line stays."""

from __future__ import annotations

import re
import sys

LAUNCHERS = (
    "live-collector.sh",
    "analytics.sh",
    "strategies.sh",
    "paper.sh",
    "research.sh",
)
_WORKER = re.compile(r"(^|[\s/])app\.workers\.(live|analytics|strategies|paper)(\s|$)")
_RESEARCH = re.compile(r"(^|[\s/])app\.api\.research(\s|:|$)")
_NOTE = "# btis-desktop: disabled so systemd is the only copy\n"


def is_reboot_launcher(line: str) -> bool:
    """True for an @reboot line that starts one of the five desktop workers."""
    body = line.strip()
    if not body or body.startswith("#") or not body.startswith("@reboot"):
        return False
    command = body[len("@reboot") :].strip()
    if "partitions.sh" in command:
        return False
    if any(re.search(rf"(^|[\s/]){re.escape(name)}(\s|$)", command) for name in LAUNCHERS):
        return True
    if _WORKER.search(command) or _RESEARCH.search(command):
        return True
    return False


def comment_launchers(lines: list[str]) -> tuple[list[str], int]:
    changed = 0
    out: list[str] = []
    for line in lines:
        if is_reboot_launcher(line):
            payload = line if line.endswith("\n") else line + "\n"
            out.append(_NOTE + "# " + payload)
            changed += 1
        else:
            out.append(line if line.endswith("\n") else line + "\n")
    return out, changed


def main(argv: list[str]) -> int:
    source, dest = argv[1], argv[2]
    with open(source) as handle:
        lines = handle.readlines()
    rewritten, changed = comment_launchers(lines)
    with open(dest, "w") as handle:
        handle.writelines(rewritten)
    print(changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
