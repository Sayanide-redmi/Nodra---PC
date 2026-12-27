"""Manage child processes and deliver console events to the UI thread."""
import queue
import subprocess
import threading


class ServerProcess:
    def __init__(self, server_id: str, events: queue.Queue):
        self.server_id = server_id
        self.events = events
        self.process: subprocess.Popen | None = None
        self.stopping = False
        self.ready = False

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self, command: list[str], folder: str) -> None:
        if self.running:
            raise RuntimeError("Server is already running.")
        process = subprocess.Popen(command, cwd=folder, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace", bufsize=1)
        self.process = process
        self.stopping = False
        self.ready = False
        threading.Thread(target=self._read, args=(process,), daemon=True).start()

    def _read(self, process: subprocess.Popen) -> None:
        try:
            if process.stdout:
                with process.stdout:
                    for line in process.stdout:
                        self.events.put((self.server_id, "line", line))
        finally:
            code = process.wait()
            if process.stdin:
                process.stdin.close()
            self.events.put((self.server_id, "exit", code))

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

    def terminate(self) -> None:
        if self.running and self.process:
            self.process.terminate()
            self.stopping = True

