"""
실행법

uv 설치 후
uv run main.py
"""

import os
import sys
import ctypes

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from utils.constants import (APP_ICON, APP_ID)
from file_duplicator.file_duplicator import FileDuplicator
import qdarktheme


# cp949 콘솔에서 이모지 등을 print하면 UnicodeEncodeError로 앱이 죽는 것을 방지.
# (--noconsole 빌드에서는 stdout/stderr가 None)
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")

print("현재 파이썬 실행 경로:", sys.executable)

#?: https://www.pythonguis.com/faq/always-the-default-icon/
# Set the app user model ID before creating QApplication (Windows only)
if sys.platform == "win32":
    myappid = APP_ID
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        # 개발 환경: CWD가 아니라 main.py가 있는 프로젝트 루트 기준
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, os.path.normpath(relative_path))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    qdarktheme.setup_theme("auto")
    print("아이콘 지정", resource_path(APP_ICON))
    # Set app-wide icon for taskbar clustering
    app.setWindowIcon(QIcon(resource_path(APP_ICON))) 
    
    window = FileDuplicator()
    window.set_icon(QIcon(resource_path(APP_ICON)))
    window.show()

    # 시작 시 백그라운드에서 조용히 업데이트 확인 (새 버전이 있을 때만 알림)
    window.check_for_update(silent=True)

    sys.exit(app.exec())
