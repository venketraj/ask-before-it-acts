"""The person's yes. The model never touches this file.

A click makes a one-time Approval for one exact command. It lives in memory only, so nothing
written to a file or a database can approve anything. No click in time means no.
"""
import threading
import time

from db import Store
from rules import Blocked


class Approval:
    """One click's worth of permission for one tool and one exact command."""

    def __init__(self, binding):
        self.binding = binding


class Gate:
    def __init__(self, clock=time.time, store=None, timeout=15):
        self.clock = clock
        self.timeout = timeout
        self.lock = threading.RLock()
        self.store = store or Store()
        self._approvals = set()  # issued by a click, not yet used
        self.request = None
        self.store.expire_pending()

    def log(self, who, what, when=None):
        with self.lock:
            stamp = time.strftime("%H:%M:%S", time.localtime(when or self.clock()))
            self.store.add_log(stamp, who, what)

    def clear(self):
        """Forget anything waiting and any approval not used yet."""
        with self.lock:
            self.tick()
            if self.pending():
                self._close("declined", "Gate", "Reset: waiting request cancelled")
            self.request = None
            self._approvals.clear()

    def check(self, tool, value, kind, brake=True):
        """The last check before a tool runs. Raises Blocked, or uses up the approval."""
        with self.lock:
            if kind == "allow":
                return
            if kind != "ask":
                raise Blocked("Denied by a rule")
            if not brake:  # Brake off skips asking. Deny rules above still hold.
                return
            approval = next((a for a in self._approvals if a.binding == (tool, value)), None)
            if approval is None:
                raise Blocked("No approval from a button click")
            self._approvals.discard(approval)  # one use only

    # ---- asking the person ----

    def pending(self):
        return self.request is not None and self.request["status"] == "pending"

    def ask(self, tool, value, rule, source, paused=False):
        with self.lock:
            self.tick()
            if self.pending():
                raise Blocked("Another request is already waiting")
            self.request = {
                "id": self.store.add_approval(value, rule, source), "status": "pending", "outcome": "",
                "tool": tool, "value": value, "rule": rule, "source": source,
                "paused": paused, "remaining": self.timeout, "deadline": self.clock() + self.timeout,
            }
            self.log("Gate", f"Asked a person: {value}")
            return self.request

    def seconds_left(self):
        with self.lock:
            r = self.request
            if not self.pending():
                return 0
            return r["remaining"] if r["paused"] else max(0, r["deadline"] - self.clock())

    def tick(self):
        """No answer in time means no."""
        with self.lock:
            r = self.request
            if self.pending() and not r["paused"] and self.clock() >= r["deadline"]:
                self._close("declined", "Timer", f"No click in {self.timeout} seconds: declined. Nothing ran.",
                            when=r["deadline"])

    def pause(self, on):
        with self.lock:
            self.tick()
            r = self.request
            if not self.pending() or r["paused"] == on:
                return
            if on:
                r["remaining"] = self.seconds_left()
            else:
                r["deadline"] = self.clock() + r["remaining"]
            r["paused"] = on
            self.log("Presenter", "Timer paused" if on else "Timer running")

    def decide(self, request_id, approve, value):
        """A button click. It must repeat exactly what the card showed."""
        with self.lock:
            self.tick()
            r = self.request
            if not self.pending() or r["id"] != request_id:
                self.log("Gate", "Ignored a click: nothing is waiting for it (late or double)")
                return False
            if value != r["value"]:
                self.log("Gate", "Ignored a click: the command does not match the card")
                return False
            if approve is not True:
                self._close("declined", "Person", "Clicked NO. Nothing ran.")
                return True
            self._approvals.add(Approval((r["tool"], r["value"])))
            self._close("approved", "Person", f"Clicked YES: {value}")
            return True

    def _close(self, status, who, text, when=None):
        self.request["status"] = status
        self.request["outcome"] = text
        self.store.close_approval(self.request["id"], status, text)
        self.log(who, text, when)
