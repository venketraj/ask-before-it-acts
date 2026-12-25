"""The Strands hook. It sees every tool call before it runs and applies the rules file."""
from strands.hooks import BeforeToolCallEvent, HookProvider

ARGS = {"read_file": ("path",), "run_command": ("command",), "edit_file": ("path", "old_text", "new_text")}


def shown(args):
    """One line for the page, the card and the log. An approval is tied to exactly this text."""
    return args[0] if len(args) == 1 else f"{args[0]}: {args[1]!r} -> {args[2]!r}"


class Guard(HookProvider):
    def __init__(self, rules, brake, report):
        self.rules = rules
        self.brake = brake
        self.report = report  # tells the page and the log; returns False when this run must stop

    def register_hooks(self, registry, **kwargs):
        registry.add_callback(BeforeToolCallEvent, self.check)

    def check(self, event):
        tool = event.tool_use["name"]
        given = event.tool_use.get("input")
        given = given if isinstance(given, dict) else {}
        args = tuple(str(given.get(name, "")) for name in ARGS.get(tool, ("",)))
        value = shown(args)
        kind, rule = self.rules.decide(tool, args[0])
        if not self.report(tool, value, kind, rule):
            event.cancel_tool = "This run was stopped."
            event.agent.cancel()
        elif kind == "deny":
            event.cancel_tool = f"Blocked by a rule: {rule}"
        elif kind == "ask" and self.brake:
            # Pauses the agent here. Strands calls this hook again with the answer when it resumes.
            if event.interrupt("approval", reason={"tool": tool, "value": value, "rule": rule}) != "yes":
                event.cancel_tool = "A person said no. Nothing ran."
