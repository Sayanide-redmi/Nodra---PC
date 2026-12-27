"""Launch BlockConsole and report startup failures when no terminal is attached."""
import os
from pathlib import Path
import sys
import traceback


def report_startup_error():
    detail = traceback.format_exc()
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BlockConsole"
    try:
        base.mkdir(parents=True, exist_ok=True)
        log = base / "startup-error.log"
        log.write_text(detail, encoding="utf-8")
        message = f"Nodra could not start. Details were saved to {log}"
    except OSError:
        message = detail
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Nodra startup error", 0x10)
    else:
        print(message)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--nodra-elevated-move":
        from blockconsole.elevated_file_ops import run_elevated_move_child
        raise SystemExit(run_elevated_move_child(sys.argv[2], sys.argv[3]))
    try:
        # Show the Qt splash before importing the full UI graph. In a packaged
        # one-file build, PyInstaller's boot splash covers executable extraction;
        # this animated handoff covers application initialization.
        from PySide6.QtWidgets import QApplication
        from blockconsole.startup_splash import StartupSplash

        app = QApplication(sys.argv)
        app.setApplicationName("Nodra")
        app.setQuitOnLastWindowClosed(False)
        splash = StartupSplash()
        splash.show()
        app.processEvents()

        try:
            import pyi_splash
            pyi_splash.close()
        except ImportError:
            pass

        from blockconsole.ui import main
        main(app=app, startup_splash=splash)
    except Exception:
        splash = locals().get("splash")
        if splash is not None:
            splash.close()
        report_startup_error()
        raise SystemExit(1)
