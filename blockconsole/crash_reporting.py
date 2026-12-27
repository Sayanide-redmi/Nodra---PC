"""Persistent Python and Qt diagnostics for unexpected Nodra failures."""
from datetime import datetime, timezone
import faulthandler
import os
from pathlib import Path
import sys
import threading
import traceback

_stream = None
_lock = threading.RLock()
_previous_qt_handler = None


def _write(kind, detail):
    if _stream is None:
        return
    stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")
    try:
        with _lock:
            _stream.write(f"[{stamp}] {kind}: {detail}\n")
            _stream.flush()
    except (OSError, ValueError):
        pass


def record_event(kind, detail=""):
    """Write a small breadcrumb so native crash dumps have nearby app context."""
    _write(kind, detail)


def _exception_hook(exc_type, exc_value, exc_tb):
    _write("UNHANDLED PYTHON EXCEPTION", "".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def _thread_exception_hook(args):
    _write("UNHANDLED THREAD EXCEPTION", "".join(traceback.format_exception(
        args.exc_type, args.exc_value, args.exc_traceback)))
    threading.__excepthook__(args)


def _unraisable_hook(args):
    detail = f"{args.err_msg or 'Unraisable exception'}\n" + "".join(traceback.format_exception(
        args.exc_type, args.exc_value, args.exc_traceback))
    _write("UNRAISABLE PYTHON EXCEPTION", detail)
    sys.__unraisablehook__(args)


def install():
    """Enable faulthandler and append-only Qt/Python diagnostics."""
    global _stream, _previous_qt_handler
    if _stream is not None:
        return _stream

    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BlockConsole"
    base.mkdir(parents=True, exist_ok=True)
    path = base / "crash.log"
    _stream = path.open("a", encoding="utf-8", buffering=1)
    _write("SESSION START", f"pid={os.getpid()} executable={sys.executable} log={path}")
    faulthandler.enable(file=_stream, all_threads=True)
    sys.excepthook = _exception_hook
    threading.excepthook = _thread_exception_hook
    sys.unraisablehook = _unraisable_hook

    try:
        from PySide6.QtCore import qInstallMessageHandler

        def qt_message_handler(message_type, context, message):
            source = ""
            if context is not None:
                source = f" [{context.file}:{context.line} {context.function}]"
            _write(f"QT {message_type.name}{source}", message)
            if _previous_qt_handler is not None:
                _previous_qt_handler(message_type, context, message)

        _previous_qt_handler = qInstallMessageHandler(qt_message_handler)
    except Exception as exc:
        _write("QT HANDLER INSTALL FAILED", repr(exc))
    return _stream
