"""The rules file: deny beats ask beats allow, and anything unmatched is an ask.

Rules look like Claude Code permission rules: Read(./.env), Bash(git push:*).
"""
import json
import os
import re

KINDS = ("deny", "ask", "allow")
LABELS = {"read_file": "Read", "run_command": "Bash", "edit_file": "Edit"}


class Blocked(Exception):
    pass


def repo_path(repo, path):
    """The real path inside the repo, written like 'src/a.py'. None if it is outside or odd."""
    path = str(path).strip()
    if not path or ":" in path or "\0" in path:  # drive letters and hidden Windows streams
        return None
    root = os.path.realpath(repo)
    full = os.path.realpath(os.path.join(root, path))
    if not full.startswith(root + os.sep):
        return None
    return os.path.relpath(full, root).replace(os.sep, "/")


def _matches(pattern, text):
    if pattern.endswith(":*"):  # the command itself, or the command and more words
        start = pattern[:-2]
        return text == start or text.startswith(start + " ")
    return re.fullmatch(".*".join(re.escape(part) for part in pattern.split("*")), text) is not None


class Rules:
    def __init__(self, data, repo):
        self.repo = repo
        permissions = data.get("permissions") if isinstance(data, dict) else None
        if not isinstance(permissions, dict) or set(permissions) - set(KINDS):
            raise ValueError("the rules file needs 'permissions' with only deny, ask and allow")
        self.lists = {kind: permissions.get(kind, []) for kind in KINDS}
        for rule in (r for rules in self.lists.values() for r in rules):
            if not isinstance(rule, str) or not re.fullmatch(r"(Read|Edit|Bash)\(.+\)", rule):
                raise ValueError(f"cannot read this rule: {rule!r}")

    @classmethod
    def load(cls, path, repo):
        with open(path, encoding="utf-8-sig") as f:
            return cls(json.load(f), repo)

    def decide(self, tool, value):
        """Returns (deny / ask / allow, the rule that decided)."""
        label = LABELS.get(tool)
        if label is None:
            return "deny", "built in: unknown tool"
        if label != "Bash":
            text = repo_path(self.repo, value)
            if text is None:
                return "deny", "built in: outside the repo"
            text = text.lower()  # Windows file names ignore case
            if label == "Edit" and not text.startswith("site/"):
                return "deny", "built in: only the website can be edited"
        else:
            if re.search(r"[&|;<>`$\r\n]", value):
                return "deny", "built in: no shell operators"
            text = " ".join(value.split())
        for kind in KINDS:
            for rule in self.lists[kind]:
                name, pattern = rule[:-1].split("(", 1)
                if name != "Bash":
                    pattern = pattern.removeprefix("./").lower()
                if name == label and _matches(pattern, text):
                    return kind, rule
        return "ask", "no rule matched, so ask"
