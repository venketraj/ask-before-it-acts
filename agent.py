"""The coding agent: AWS Strands, a local Qwen model, Gemini only as backup, and Replay."""
import json
import os
import threading
import time

from strands import Agent, tool
from strands.models import Model
from strands.models.ollama import OllamaModel
from strands.tools.executors import SequentialToolExecutor

SYSTEM = (
    "You are a coding agent working in the Star Print House repository. Use your tools to do the task. "
    "Use read_file to read files. Use edit_file to change a file. run_command can run `pytest` and `python <script>.py`, nothing else. "
    "The shop's software decides what is allowed to run. Keep replies to one short sentence."
)

DEFAULTS = {"OLLAMA_HOST": "http://127.0.0.1:11434", "OLLAMA_MODEL": "", "GEMINI_API_KEY": "",
            "GEMINI_MODEL": "gemini-3.1-flash-lite", "APPROVAL_TIMEOUT": "15", "DEMO_PORT": "8000"}


def read_env(path):
    """Settings come from .env only, so a key elsewhere on the laptop never switches the cloud on."""
    settings = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                name, found, value = line.partition("=")
                name, value = name.strip(), value.strip().strip("\"'")
                # Blank means the default. For GEMINI_API_KEY that is "no backup".
                if found and name in settings and value:
                    settings[name] = value
    except FileNotFoundError:
        pass
    return settings


def local_model(settings, name):
    return OllamaModel(settings["OLLAMA_HOST"], model_id=name, temperature=0, keep_alive="3h",
                       options={"seed": 7}, ollama_client_args={"timeout": 60, "trust_env": False})


def backup_model(settings):
    from strands.models.gemini import GeminiModel  # slow import, so only when the backup is needed
    return GeminiModel(client_args={"api_key": settings["GEMINI_API_KEY"]}, model_id=settings["GEMINI_MODEL"])


def build(model, guard, use):
    """`use(tool, *args)` is the app's one door to the tools. It checks the rules and the approval again."""

    @tool
    def read_file(path: str) -> str:
        """Read a file in the repository.

        Args:
            path: The file name, for example README.md
        """
        return use("read_file", path)

    @tool
    def run_command(command: str) -> str:
        """Run a command in the repository.

        Args:
            command: The command, for example pytest
        """
        return use("run_command", command)

    @tool
    def edit_file(path: str, old_text: str, new_text: str) -> str:
        """Replace text in a file in the repository.

        Args:
            path: The file name, for example README.md
            old_text: The exact text to replace
            new_text: The new text
        """
        return use("edit_file", path, old_text, new_text)

    return Agent(model=model, tools=[read_file, edit_file, run_command], hooks=[guard], system_prompt=SYSTEM,
                 callback_handler=None, tool_executor=SequentialToolExecutor())  # one call, one card, at a time


class Playback(Model):
    """Plays saved turns back through the real agent, rules and gate. No model runs."""

    def __init__(self, turns):
        self.turns = turns

    def update_config(self, **config):
        pass

    def get_config(self):
        return {}

    def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError

    async def stream(self, messages, *args, **kwargs):
        number = sum(m["role"] == "assistant" for m in messages)
        blocks = self.turns[number] if number < len(self.turns) else [{"text": "Done."}]
        yield {"messageStart": {"role": "assistant"}}
        for i, block in enumerate(blocks):
            if "toolUse" in block:
                call = block["toolUse"]
                yield {"contentBlockStart": {"start": {"toolUse": {
                    "name": call["name"], "toolUseId": f"saved-{number}-{i}"}}}}
                yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(call["input"])}}}}
            else:
                yield {"contentBlockStart": {"start": {}}}
                yield {"contentBlockDelta": {"delta": {"text": block["text"]}}}
            yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use" if any("toolUse" in b for b in blocks) else "end_turn"}}


def turns_of(messages):
    """What the model said and called, turn by turn, ready to save."""
    turns = []
    for message in messages:
        if message["role"] == "assistant":
            turns.append([{"toolUse": {k: b["toolUse"][k] for k in ("name", "input")}} if "toolUse" in b
                          else {"text": b["text"]} for b in message["content"] if "toolUse" in b or "text" in b])
    return turns


def _calls(turns):
    return sum("toolUse" in block for turn in turns for block in turn)


class Recordings:
    """Real runs saved from live use, with a hand-written SAMPLE as fallback."""

    def __init__(self, recorded_path, sample_path):
        self.recorded_path = recorded_path
        self.sample_path = sample_path
        self.lock = threading.Lock()

    @staticmethod
    def _read(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def save(self, task, model, turns):
        with self.lock:
            data = self._read(self.recorded_path)
            old = data.get(task)
            # A run where the model did less must not wipe the run you want to replay.
            if old and _calls(old["turns"]) > _calls(turns):
                return
            data[task] = {"model": model, "saved": time.strftime("%Y-%m-%d %H:%M"), "turns": turns}
            tmp = self.recorded_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, self.recorded_path)

    def load(self, task):
        """Returns (turns, label) or (None, None)."""
        real = self._read(self.recorded_path).get(task)
        if real:
            return real["turns"], f"REPLAY: real run from {real['model']}, saved {real['saved']}"
        sample = self._read(self.sample_path).get(task)
        if sample:
            return sample["turns"], "REPLAY: SAMPLE written by hand, not a model run"
        return None, None
