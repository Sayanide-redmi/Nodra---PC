"""One-operation Windows elevation for file moves denied by the current token."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def _write_result(path, result):
    target = Path(path)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, target)


def run_elevated_move_child(request_path, result_path):
    """Helper entry point called only in the consented elevated child process."""
    try:
        request = json.loads(Path(request_path).read_text(encoding="utf-8"))
        if request.get("operation") != "move":
            raise ValueError("Unsupported elevated file operation.")
        from .file_batch import move_many
        move_many(request["root"], request["paths"], request["destination"])
        _write_result(result_path, {"ok": True})
        return 0
    except Exception as exc:
        try:
            _write_result(result_path, {"ok": False, "error": str(exc)})
        except OSError:
            pass
        return 1


def elevated_move_many(root, paths, destination, timeout=300):
    """Ask Windows for elevation for this move only, then return its result."""
    if os.name != "nt":
        raise OSError("Administrator retry is only available on Windows.")

    from PySide6.QtCore import QEventLoop, QTimer
    import ctypes

    with tempfile.TemporaryDirectory(prefix="nodra-move-") as temporary_dir:
        request_path = Path(temporary_dir) / "request.json"
        result_path = Path(temporary_dir) / "result.json"
        request_path.write_text(json.dumps({
            "operation": "move",
            "root": str(Path(root).resolve()),
            "paths": [str(Path(path).resolve()) for path in paths],
            "destination": str(Path(destination).resolve()),
        }), encoding="utf-8")

        if getattr(sys, "frozen", False):
            args = ["--nodra-elevated-move", str(request_path), str(result_path)]
        else:
            entry = Path(sys.argv[0]).resolve()
            args = [str(entry), "--nodra-elevated-move", str(request_path), str(result_path)]
        command_line = subprocess.list2cmdline(args)
        shell_execute = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteW
        shell_execute.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                  ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
        shell_execute.restype = ctypes.c_void_p
        raw_result = shell_execute(
            None, "runas", sys.executable, command_line, None, 0)
        shell_result = int(raw_result or 0)
        if shell_result <= 32:
            if shell_result == 5:
                raise PermissionError("Administrator approval was cancelled; files were not moved.")
            raise OSError(f"Windows could not start the elevated move helper (ShellExecute {shell_result}).")

        loop = QEventLoop()
        poll = QTimer()
        poll.setInterval(100)
        deadline = time.monotonic() + timeout
        state = {"done": False}

        def check_result():
            if result_path.is_file():
                state["done"] = True
                loop.quit()
            elif time.monotonic() >= deadline:
                loop.quit()

        poll.timeout.connect(check_result)
        poll.start()
        check_result()
        if not state["done"]:
            loop.exec()
        poll.stop()
        if not state["done"]:
            raise TimeoutError("The elevated file move did not finish in time.")
        result = json.loads(result_path.read_text(encoding="utf-8"))
        if not result.get("ok"):
            raise OSError(result.get("error") or "The elevated file move failed.")
