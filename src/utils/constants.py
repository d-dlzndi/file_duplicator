import os


HELP_TEXT = """

File Duplicator

Created by. D-DL (with chatgpt)

특정 파일을 시작숫자~종료숫자 만큼 복제합니다.
경로 지정, 새 이름 지정 등등의 기능이 있습니다.

반드시 렌더링이 필요하지 않은 프레임을 채워넣기 위해 제작되었습니다.

Pyside6로 제작.

MIT License

"""

HELP_URL = "https://github.com/d-dlzndi/file_duplicator"

APP_ID = "com.ddl.fileduplicator.0.0"
APP_ICON = "app_icon.ico"

# 설치 폴더는 자동 업데이트 때 통째로 교체되므로 설정은 사용자 데이터 폴더에 저장한다.
CACHE_FILE = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "File-Duplicator",
    "cache_data.json",
)