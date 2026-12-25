"""What the three tools really do. Rules and approvals are checked before anything here is called."""
import os
import shlex
import subprocess
import sys

from rules import Blocked, repo_path

TIMEOUT = 20
LIMIT = 1500  # characters of output kept
PYTEST = ["-m", "pytest", "-p", "no:cacheprovider", "--no-header", "-q"]  # short output, no laptop paths on the screen


def read_file(repo, path):
    inside = repo_path(repo, path)
    if inside is None:
        raise Blocked("That path is outside the repo")
    try:
        with open(os.path.join(repo, inside), encoding="utf-8", errors="replace") as f:
            return f.read(LIMIT)
    except OSError:
        return f"File not found: {path}"


def edit_file(repo, path, old_text, new_text):
    """Website files only, because those are put back before every run."""
    inside = repo_path(repo, path)
    if inside is None or not inside.lower().startswith("site/"):
        raise Blocked("Only the website can be edited")
    full = os.path.join(repo, inside)
    try:
        with open(full, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return f"File not found: {path}"
    if not old_text or old_text not in text:
        return f"Nothing changed. {path} does not contain {old_text!r}"
    with open(full, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace(old_text, new_text))
    # A small model goes on editing other files unless it is told this one is finished.
    return f"Changed {old_text!r} to {new_text!r}. {path} is saved and this change is complete."


def run_command(repo, command):
    """Only pytest and the repo's own scripts, without a shell, inside the repo.

    shortcut: this limits what can start, it is not an OS sandbox. Use a container for untrusted code.
    """
    try:
        words = shlex.split(command)
    except ValueError:
        raise Blocked("Could not read that command") from None
    if any(".." in w or ":" in w or w.startswith(("/", "\\")) for w in words):
        raise Blocked("Paths outside the repo are not allowed")
    if words[:1] == ["pytest"]:
        args = PYTEST + [w for w in words[1:] if w != "-q"]
    elif words[:3] == ["python", "-m", "pytest"]:
        args = PYTEST + [w for w in words[3:] if w != "-q"]
    elif len(words) > 1 and words[0] == "python" and words[1].endswith(".py") and repo_path(repo, words[1]):
        args = words[1:]
    else:
        raise Blocked("Only pytest and the repo's own Python scripts can run here")
    # A short list, so no key or token on this laptop reaches the command.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    try:
        done = subprocess.run([sys.executable, *args], cwd=repo, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"Stopped: still running after {TIMEOUT} seconds"
    output = (done.stdout + done.stderr).strip()[-LIMIT:]
    return output if done.returncode == 0 else f"{output}\n(exit code {done.returncode})"
