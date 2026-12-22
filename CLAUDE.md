# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

File Duplicator: 파일 하나를 시작 번호~종료 번호만큼 복제하는 Windows용 PySide6 GUI 앱 (렌더링이 필요 없는 프레임을 채우는 용도). 코드 주석·UI 문자열·커밋 메시지는 한국어이며, 커밋은 `[feat]`, `[fix]` 접두사를 쓴다.

## 명령어

패키지·실행 환경은 `uv`로 관리한다 (Python ≥ 3.12). 테스트·린터 설정은 없다.

```bash
uv sync                              # 의존성 설치 + 프로젝트 editable 설치 (_version.py 생성)
uv run main.py                       # 앱 실행
uv run hatch build --hooks-only      # src/version/_version.py만 다시 생성
build.bat                            # 로컬 PyInstaller 빌드: dist/File-Duplicator/ (onedir) + dist/updater.exe (onefile)
uv run python src/updater/updater.py --pid <PID> --install-dir <dir> --new-dir <dir>   # updater 단독 실행
```

## 아키텍처

### import 경로 (src 레이아웃)
`src/`는 editable 설치의 `.pth`로 `sys.path`에 추가된다. 그래서 `src/` 아래 패키지는 최상위 이름으로 import한다: `from version import Version`, `from utils.constants import ...`, `from file_duplicator.file_duplicator import FileDuplicator`. `src.` 접두사를 붙이지 말 것. `uv sync` 없이 실행하면 import가 깨진다.

### 버전 관리
- 버전은 git 태그에서 나온다 (hatch-vcs). `src/version/_version.py`는 자동 생성 파일이며 gitignore 대상이다. 직접 수정하지 않는다.
- 버전은 항상 `version.Version`을 통해 읽는다 (`Version.CURRENT`, `Version.parse()`는 앞 3자리를 정수 리스트로 반환, `Version.format()`은 `v` 접두사를 붙임).

### 패키지 구성
- `main.py`: 진입점. Windows AppUserModelID 설정, `resource_path()`(PyInstaller `_MEIPASS` 또는 `main.py` 위치 기준)로 아이콘 로드, `qdarktheme` 적용 후 `FileDuplicator` 창을 띄우고 `check_for_update(silent=True)`로 백그라운드 업데이트 확인을 시작한다. 모듈 최상위에서 네트워크 호출을 하지 않는다.
- `src/file_duplicator/file_duplicator.py`: `FileDuplicator(QMainWindow)`. UI와 복제 로직이 모두 여기에 있다 (드래그 앤 드롭, 이름 접두/접미, 미리보기, `shutil` 복사, 테마 메뉴, 업데이트 UI). 네트워크 작업은 `BackgroundTask`(daemon 스레드와 Qt 시그널)로 실행한다. QThread를 쓰면 창을 닫거나 '초기화'할 때 실행 중인 스레드 때문에 크래시가 나므로 쓰지 않는다.
- `src/utils/`: `constants.py`(앱 ID, 아이콘, 도움말 텍스트, `CACHE_FILE`), `cache_manager.py`(JSON 설정 캐시 `get_cache`/`update_cache`. 테마 선택 저장에 사용). 캐시는 `%LOCALAPPDATA%\File-Duplicator\cache_data.json`에 저장한다. 설치 폴더는 업데이트 때 교체되므로 그 안에 저장하면 안 된다.

### 자동 업데이트 흐름
1. `file_duplicator/github_update.py`: GitHub Releases API(`d-dlzndi/file_duplicator`)에서 최신 릴리스를 가져오고, `File-Duplicator-*.zip` asset을 찾아 다운로드한 뒤 GitHub asset digest로 SHA-256을 검증한다. `parse_version()`은 앞의 `X.Y.Z`만 비교하므로 hatch-vcs 개발 버전 문자열도 처리한다.
2. `file_duplicator/update_manager.py`의 `check_for_update()`와 `start_update(release)`: 임시 폴더에 압축을 풀고(zip 경로 탈출 검사 포함), 압축 해제 폴더 바로 아래에 `File-Duplicator.exe`, `updater.exe`, `_internal/`이 모두 있는지 검사한다. 그다음 `updater.exe`를 설치 폴더 밖으로 복사해 `--pid/--install-dir/--new-dir` 인자로 실행한다. 호출한 쪽은 그 직후 `QApplication.quit()`해야 한다. `can_self_update()`(PyInstaller frozen 여부)가 False인 개발 환경에서는 설치를 거부하고 UI가 릴리스 페이지를 대신 안내한다. 개발 환경에서는 `sys.executable`이 `.venv`의 python이므로 이 검사를 제거하면 안 된다.
3. `src/updater/updater.py`(별도 onefile exe): 메인 프로세스가 종료되기를 기다린 뒤 기존 설치 폴더를 `<name>.old`로 옮기고 새 폴더를 `shutil.move`로 옮겨 넣는다(임시 폴더와 설치 폴더의 드라이브가 다를 수 있음). 그다음 앱을 다시 실행한다. 실패하면 롤백하고 MessageBox로 알린다.

## 릴리스

`v*` 태그를 push하면 `.github/workflows/release.yml`이 실행된다 (windows-latest). 순서는 다음과 같다.
1. `uv sync`
2. 태그와 `Version.CURRENT`가 일치하는지 확인 (불일치하면 실패)
3. `scripts/create_version_info.py`로 `build/version_info.txt` 생성 (`VERSION` 환경변수는 반드시 `X.Y.Z` 형식)
4. PyInstaller onedir 빌드
5. `updater.exe`(onefile)를 빌드해 `dist/File-Duplicator/`에 복사하고, 필수 파일이 모두 있는지 검사
6. 폴더 **내용물**(`dist/File-Duplicator/*`)을 `dist/File-Duplicator-<version>.zip`으로 압축해 GitHub Release로 업로드

PyInstaller 이름 `File-Duplicator`, zip 이름 형식, zip 최상위에 exe를 두는 구조는 업데이트 코드가 의존하므로 바꾸지 않는다. `build.bat`도 같은 구성(`updater.exe` 복사 포함)을 유지한다.
