"""Starting, stopping and asking the local Ollama server. Never downloads a model."""
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request


def smallest_qwen(installed):
    """The smallest installed Qwen chat model, or None."""
    qwen = [name for name in installed if name.startswith("qwen")]
    return min(qwen, key=installed.get, default=None)


# No proxy: Ollama is on this laptop.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _tie_to_this_process(process):
    """Windows: put the child in a job that is killed when we die, even if the window is just closed.

    Its own children (the model runners) join the same job. The handle is never closed on purpose:
    Windows closes it when this process ends.
    """
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            and kernel.AssignProcessToJobObject(job, int(process._handle))):
        print("Note: Ollama may keep running if this window is closed. Stop with Ctrl+C instead.")


class Ollama:
    def __init__(self, base="http://127.0.0.1:11434"):
        self.base = base
        self._started_process = None

    def stop(self):
        """Stop Ollama only when this process started it."""
        process = self._started_process
        self._started_process = None
        if not process or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    def ensure_running(self, timeout=15):
        """Start the local Ollama server if it is not already reachable."""
        try:
            self.installed()
            return True
        except Exception:
            pass

        executable = shutil.which("ollama")
        if not executable:
            candidates = (
                os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
                r"C:\Program Files\Ollama\ollama.exe",
            )
            executable = next((path for path in candidates if os.path.isfile(path)), None)
        if not executable:
            raise RuntimeError("Ollama executable not found.")

        kwargs = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        self._started_process = subprocess.Popen([executable, "serve"], **kwargs)
        if os.name == "nt":
            _tie_to_this_process(self._started_process)

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                self.installed()
                return True
            except Exception:
                time.sleep(0.5)
        self.stop()
        raise RuntimeError("Ollama started but did not become reachable.")

    def _call(self, path, payload=None, timeout=30):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"})
        try:
            with _opener.open(req, timeout=timeout) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            raise RuntimeError(e.read().decode("utf-8", "replace")[:300] or str(e)) from e

    def installed(self):
        """Chat models as {name: size}. Embedding and cloud models are left out."""
        found = {}
        for m in self._call("/api/tags", timeout=5).get("models", []):
            name = m.get("name", "")
            family = (m.get("details") or {}).get("family", "")
            if name and "embed" not in name and "bert" not in family and not name.endswith("cloud"):
                found[name] = m.get("size", 0)
        return found

    def preload(self, model):
        self._call("/api/chat", {"model": model, "messages": [], "keep_alive": "3h"}, timeout=300)
