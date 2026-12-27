"""Manage child processes and deliver console events to the UI thread."""
import queue
import subprocess
import threading
import time
import psutil

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STOP_TIMEOUT_SECONDS = 60.0


class ServerProcess:
    def __init__(self, server_id: str, events: queue.Queue):
        self.server_id = server_id
        self.events = events
        self.process: subprocess.Popen | None = None
        self.stopping = False
        self.ready = False
        self.started_at = None
        self.stop_requested_at = None
        self.force_requested = False
        self._tree = {}
        self._finished = threading.Event()
        self._finish_lock = threading.Lock()
        self._force_lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self.process is not None and not self._finished.is_set()

    def start(self, command: list[str], folder: str) -> None:
        if self.running:
            raise RuntimeError("Server is already running.")
        process = subprocess.Popen(command, cwd=folder, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace", bufsize=1,
                                   creationflags=NO_WINDOW)
        self.process = process
        self.started_at = time.monotonic()
        self.stopping = False
        self.ready = False
        self.stop_requested_at = None
        self.force_requested = False
        self._finished.clear()
        self._force_lock = threading.Lock()
        try:
            root = psutil.Process(process.pid)
            self._tree[root.pid] = root
        except psutil.Error:
            pass
        threading.Thread(target=self._read, args=(process,), daemon=True).start()
        threading.Thread(target=self._watch, args=(process,), daemon=True).start()

    def _read(self, process: subprocess.Popen) -> None:
        if process.stdout:
            with process.stdout:
                for line in process.stdout:
                    self.events.put((self.server_id, "line", line))

    def _watch(self, process):
        root = self._tree.get(process.pid)
        while True:
            if root:
                try:
                    for child in root.children(recursive=True):
                        self._tree[child.pid] = child
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            live = []
            for child in tuple(self._tree.values()):
                try:
                    if child.is_running() and child.status() != psutil.STATUS_ZOMBIE:
                        live.append(child)
                except psutil.Error:
                    continue
            if process.poll() is not None and not live:
                break
            if self.stop_timed_out() and self.terminate():
                self.events.put((self.server_id, "stop_timeout", STOP_TIMEOUT_SECONDS))
            time.sleep(0.35)
        code = process.poll()
        with self._finish_lock:
            if self._finished.is_set(): return
            self._finished.set()
        if process.stdin:
            try: process.stdin.close()
            except (OSError, ValueError): pass
        self.events.put((self.server_id, "exit", code if code is not None else 0))

    def send(self, command: str) -> None:
        if not self.running or not self.process or not self.process.stdin:
            raise RuntimeError("Server is not running.")
        if "\n" in command or "\r" in command:
            raise ValueError("Send one command at a time.")
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def stop(self) -> None:
        self.send("stop")
        self.stopping = True
        self.stop_requested_at = time.monotonic()

    def stop_timed_out(self, now: float | None = None) -> bool:
        """Return true once a graceful stop has exceeded its deadline."""
        return (self.stopping and not self.force_requested and not self._finished.is_set()
                and self.stop_requested_at is not None
                and (time.monotonic() if now is None else now) - self.stop_requested_at >= STOP_TIMEOUT_SECONDS)

    def terminate(self) -> bool:
        with self._force_lock:
            if not self.running or not self.process or self.force_requested:
                return False
            self.stopping = True
            self.force_requested = True
        targets = dict(self._tree)
        try:
            root = psutil.Process(self.process.pid)
            for child in root.children(recursive=True): targets[child.pid] = child
        except psutil.Error:
            pass
        targets.pop(self.process.pid, None)
        for process in reversed(tuple(targets.values())):
            try: process.terminate()
            except psutil.Error: pass
        try: self.process.terminate()
        except OSError: pass
        _, alive = psutil.wait_procs(list(targets.values()), timeout=3)
        for process in alive:
            try: process.kill()
            except psutil.Error: pass
        if self.process.poll() is None:
            try: self.process.kill()
            except OSError: pass
        return True

