"""앱 초기화 및 실행"""
import os
import sys
import signal
from pathlib import Path

# src/app.py를 직접 실행해도 패키지 import가 동작하도록 프로젝트 루트 추가
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from src.views.main_window import MainWindow
from src.views.styles import DARK_THEME

_LOCK_FILE = Path(__file__).resolve().parent.parent / "data" / ".tinycalendar.lock"


def _kill_previous():
    """이전 인스턴스가 있으면 종료."""
    if not _LOCK_FILE.exists():
        return
    try:
        old_pid = int(_LOCK_FILE.read_text().strip())
        if old_pid != os.getpid():
            os.kill(old_pid, signal.SIGTERM)
    except (ValueError, OSError):
        pass  # 이미 종료된 프로세스이거나 잘못된 PID

def _write_lock():
    """현재 PID를 lock 파일에 기록."""
    _LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    _LOCK_FILE.write_text(str(os.getpid()))

def _remove_lock():
    """종료 시 lock 파일 삭제."""
    try:
        _LOCK_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def run_app() -> int:
    _kill_previous()

    app = QApplication(sys.argv)

    # SIGTERM 수신 시 깔끔하게 종료
    signal.signal(signal.SIGTERM, lambda *_: app.quit())

    app.setStyle("Fusion")
    app.setStyleSheet(DARK_THEME)
    app.setFont(QFont("Malgun Gothic", 10))

    _write_lock()
    app.aboutToQuit.connect(_remove_lock)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_app())

