import re
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, QObject, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QMainWindow,
    QProgressDialog,
    QInputDialog,
    QStyle,
)
from PySide6.QtGui import (
    QAction, 
    QKeySequence, 
    QDesktopServices, 
    QTextOption,
    QActionGroup,
)
import qdarktheme

from utils.constants import (
    HELP_TEXT, HELP_URL
)
from utils.cache_manager import get_cache, update_cache
from version import Version

from .update_manager import (
    can_self_update,
    check_for_update,
    start_update,
)


class BackgroundTask(QObject):
    """
    함수 하나를 daemon 스레드에서 실행하고 결과/에러를 시그널로 돌려준다.
    (QThread와 달리 창이 닫히거나 앱이 종료돼도 실행 중인 스레드 때문에 크래시가 나지 않는다.)
    """

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def is_running(self):
        return self._thread.is_alive()

    def _run(self):
        try:
            result = self._fn()
        except Exception as e:
            self._emit(self.failed, str(e))
            return
        self._emit(self.succeeded, result)

    @staticmethod
    def _emit(signal, value):
        try:
            signal.emit(value)
        except RuntimeError:
            pass  # 결과를 받을 창이 이미 닫혀 객체가 삭제됨


class FileDuplicator(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("File Duplicator " + Version.current_formatted())
        self.resize(720, 280)
        self.setAcceptDrops(True)
        
        self.create_menu_bar()
        self.create_status_bar()
        
        self.central_widget = QWidget(self)
        self.setCentralWidget(self.central_widget)
        
        ## variables
        self.before_raw_path = ""
        self.update_thread = None

        self.init_ui()
        
    
    def set_icon(self, icon):
        self.setWindowIcon(icon)
    
    
    def create_menu_bar(self):
        menu_bar = self.menuBar()
        
        file_menu = menu_bar.addMenu("윈도우(&W)")
        
        restart_action = QAction("초기화(&N)", self)
        restart_action.setShortcut(QKeySequence.StandardKey.New)
        restart_action.setStatusTip("애플리케이션을 재시작합니다.")
        restart_action.triggered.connect(self.restart_window) 
        restart_action.setIcon(self.icon(QStyle.StandardPixmap.SP_BrowserReload))
        
        exit_action = QAction("종료(&X)", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit) # Ctrl+Q 등의 표준 종료 단축키 자동 지정
        exit_action.setStatusTip("애플리케이션을 종료합니다")
        exit_action.triggered.connect(self.close) # 창 닫기 기능 연결
        exit_action.setIcon(self.icon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        
        file_menu.addAction(restart_action)
        file_menu.addAction(exit_action)
        
        ###
        
        view_menu = menu_bar.addMenu("표시(&V)")
        
        self.theme_group = QActionGroup(self)
        self.theme_group.setExclusive(True)

        last_theme_cache = get_cache('theme') or "auto"
        for theme in list(qdarktheme.get_themes()):
            action = QAction(theme.capitalize(), self, checkable=True)
            self.theme_group.addAction(action)
            view_menu.addAction(action)
            if theme == last_theme_cache:
                action.setChecked(True)
                qdarktheme.setup_theme(theme)

        self.theme_group.triggered.connect(self.on_theme_radio_triggered)
        
        ###
        
        help_menu = menu_bar.addMenu("도움말(&H)")
        
        update_action = QAction("업데이트 확인", self)
        update_action.setShortcut(QKeySequence.StandardKey.Refresh)
        update_action.triggered.connect(lambda _=False: self.check_for_update(silent=False))
        update_action.setStatusTip("새 버전이 있는지 확인하고 업데이트를 진행합니다.")
        update_action.setIcon(self.icon(QStyle.StandardPixmap.SP_BrowserReload))
        
        help_menu.addAction(update_action)
        
        about_action = QAction("프로그램 정보(&A)", self)
        about_action.triggered.connect(self.show_about_dialog)
        about_action.setStatusTip("정보 확인하기 - " + Version.current_formatted())
        about_action.setIcon(self.icon(QStyle.StandardPixmap.SP_FileDialogInfoView))
        
        help_menu.addAction(about_action)
        
        repo_action = QAction("소스 코드 보기", self)
        repo_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        repo_action.triggered.connect(lambda _=False: self.open_website(HELP_URL))
        repo_action.setStatusTip(HELP_URL)
        repo_action.setIcon(self.icon(QStyle.StandardPixmap.SP_DialogOpenButton))
        
        help_menu.addAction(repo_action)
        
    
    def on_theme_radio_triggered(self, action):
        print(f"Selected theme: {action.text()}")
        qdarktheme.setup_theme(action.text().lower())
        update_cache('theme', action.text().lower())
    
    
    def icon(self, pixmap):
        return self.style().standardIcon(pixmap)
    
    
    def create_status_bar(self):
        status_bar = self.statusBar()
        
        status_bar.showMessage(Version.current_formatted())
    
        
    def restart_window(self):
        # 1. 새 창 인스턴스 생성 (전역 참조 유지 필요)
        self.new_window = FileDuplicator()
        self.new_window.show()
        
        # 2. 현재 창 닫기 및 메모리 해제
        self.close()
        self.deleteLater() 
        
        
    def show_about_dialog(self):
        """도움말 -> 정보 클릭 시 띄울 팝업 메시지 박스"""
        QMessageBox.about(
            self, 
            "프로그램 정보", 
            HELP_TEXT + Version.current_formatted()
        )
    
    
    # ------------------------------------------------------------------
    # 자동 업데이트
    # ------------------------------------------------------------------

    def check_for_update(self, silent=True):
        """
        GitHub 최신 릴리스를 백그라운드에서 확인한다.
        silent=True(시작 시 자동 확인)면 새 버전이 있을 때만 알리고,
        '최신 버전' 안내나 네트워크 오류는 표시하지 않는다.
        """
        if self.update_thread is not None and self.update_thread.is_running():
            return

        self.statusBar().showMessage("업데이트 확인 중...")

        thread = BackgroundTask(lambda: check_for_update(Version.CURRENT), self)
        thread.succeeded.connect(lambda release: self.on_update_checked(release, silent))
        thread.failed.connect(lambda error: self.on_update_check_failed(error, silent))
        self.update_thread = thread
        thread.start()


    def on_update_checked(self, release, silent):
        self.statusBar().showMessage(Version.current_formatted())

        if release is None:
            if not silent:
                QMessageBox.information(
                    self, "업데이트 확인",
                    f"최신 버전을 사용 중입니다. ({Version.current_formatted()})"
                )
            return

        latest = Version.format(release.version)
        current = Version.current_formatted()

        if not can_self_update():
            # 개발 환경: 설치 폴더 교체 대신 릴리스 페이지를 안내한다.
            answer = QMessageBox.question(
                self, "업데이트 확인",
                f"새 버전 {latest}이(가) 있습니다. (현재 {current})\n\n"
                "개발 환경에서는 자동 업데이트를 할 수 없습니다.\n릴리스 페이지를 열까요?"
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.open_website(f"{HELP_URL}/releases/latest")
            return

        answer = QMessageBox.question(
            self, "업데이트",
            f"새 버전 {latest}이(가) 있습니다. (현재 {current})\n\n"
            "지금 업데이트할까요?\n업데이트가 끝나면 프로그램이 자동으로 다시 실행됩니다."
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.install_update(release)


    def on_update_check_failed(self, error, silent):
        self.statusBar().showMessage(Version.current_formatted())
        print("업데이트 확인 실패:", error)
        if not silent:
            QMessageBox.warning(self, "업데이트 확인", f"업데이트를 확인하지 못했습니다.\n\n{error}")


    def install_update(self, release):
        progress = QProgressDialog(
            f"{Version.format(release.version)} 다운로드 중...", None, 0, 0, self
        )
        progress.setWindowTitle("업데이트")
        progress.setWindowModality(Qt.WindowModality.ApplicationModal)
        progress.setMinimumDuration(0)
        progress.show()

        def on_success(_):
            progress.close()
            # updater.exe가 이 프로세스의 종료를 기다렸다가 설치 폴더를 교체한다.
            QApplication.quit()

        def on_failed(error):
            progress.close()
            QMessageBox.critical(self, "업데이트", f"업데이트에 실패했습니다.\n\n{error}")

        thread = BackgroundTask(lambda: start_update(release), self)
        thread.succeeded.connect(on_success)
        thread.failed.connect(on_failed)
        self.update_thread = thread
        thread.start()


    def init_ui(self):
        self.file_path = QLineEdit()
        self.file_path.setPlaceholderText("복제할 파일을 드래그 앤 드랍하거나 선택하세요.")
        self.file_path.setReadOnly(True)

        browse_button = QPushButton("파일 선택")
        browse_button.clicked.connect(self.select_file)
        browse_button.setIcon(self.icon(QStyle.StandardPixmap.SP_FileIcon))

        browse_reset_button = QPushButton("초기화")
        browse_reset_button.clicked.connect(self.reset_file)
        browse_reset_button.setIcon(self.icon(QStyle.StandardPixmap.SP_BrowserReload))

        file_row = QHBoxLayout()
        file_row.addWidget(self.file_path)
        file_row.addWidget(browse_button)
        file_row.addWidget(browse_reset_button)

        self.prefix = QLineEdit("")
        self.prefix.setPlaceholderText("이름 앞 글자")
        self.prefix.setMaxLength(30)

        self.new_name = QLineEdit("")
        self.new_name.setPlaceholderText("새로운 이름(공란 시 원본 이름)")
        self.new_name.setMaxLength(50)

        self.suffix = QLineEdit(".")
        self.suffix.setPlaceholderText("이름 뒷 글자")
        self.suffix.setMaxLength(30)
        
        self.filesuffix = QPushButton("_")
        self.filesuffix.pressed.connect(self.open_change_suffix_modal)
        self.filesuffix.setStyleSheet("color: white; background: black;")

        name_row = QHBoxLayout()
        name_row.addWidget(self.prefix)
        name_row.addWidget(self.new_name)
        name_row.addWidget(self.suffix)
        name_row.addWidget(self.filesuffix)

        self.start_count = QSpinBox()
        self.start_count.setRange(1, 999999)
        self.start_count.setValue(1)

        self.end_count = QSpinBox()
        self.end_count.setRange(1, 999999)
        self.end_count.setValue(50)

        self.zero_index = QSpinBox()
        self.zero_index.setRange(1, 10)
        self.zero_index.setValue(4)

        count_row = QHBoxLayout()
        count_row.addWidget(self.start_count)
        count_row.addWidget(self.end_count)
        count_row.addWidget(self.zero_index)

        self.dup_folder_path = QLineEdit()
        self.dup_folder_path.setPlaceholderText("공란일 시 원본 폴더에 복제. 폴더 드래그 앤 드랍 가능")
        self.dup_folder_path.setReadOnly(True)

        dup_browse_button = QPushButton("폴더 선택")
        dup_browse_button.clicked.connect(self.select_folder)
        dup_browse_button.setIcon(self.icon(QStyle.StandardPixmap.SP_DirOpenIcon))

        dup_reset_button = QPushButton("초기화")
        dup_reset_button.clicked.connect(self.reset_folder)
        dup_reset_button.setIcon(self.icon(QStyle.StandardPixmap.SP_BrowserReload))

        dup_file_row = QHBoxLayout()
        dup_file_row.addWidget(self.dup_folder_path)
        dup_file_row.addWidget(dup_browse_button)
        dup_file_row.addWidget(dup_reset_button)
        
        self.preview_label = QLabel()
        self.preview_label.setStyleSheet("font-style: italic;")
        
        self.preview = QPlainTextEdit()
        self.preview.setPlaceholderText("-")
        self.preview.setReadOnly(True)
        self.preview.setWordWrapMode(QTextOption.WrapMode.WordWrap)

        form = QFormLayout()
        form.addRow("복제할 파일:", file_row)
        form.addRow("이름:", name_row)
        form.addRow("번호 시작 / 종료 / 자릿수:", count_row)
        form.addRow("복제할 파일 위치:", dup_file_row)
        form.addRow("복제 파일명 미리보기:", self.preview_label)

        duplicate_button = QPushButton("복제 시작")
        duplicate_button.setMinimumHeight(36)
        duplicate_button.clicked.connect(self.duplicate_files)
        duplicate_button.setIcon(self.icon(QStyle.StandardPixmap.SP_MediaSeekForward))

        layout = QVBoxLayout(self.central_widget)
        layout.addLayout(form)
        layout.addWidget(self.preview)
        layout.addWidget(duplicate_button)
        
        
        self.file_path.textChanged.connect(self.update_preview)
        self.prefix.textChanged.connect(self.update_preview)
        self.new_name.textChanged.connect(self.update_preview)
        self.suffix.textChanged.connect(self.update_preview)
        self.start_count.valueChanged.connect(self.update_preview)
        self.end_count.valueChanged.connect(self.update_preview)
        self.zero_index.valueChanged.connect(self.update_preview)
        self.dup_folder_path.textChanged.connect(self.update_preview)
        
        self.file_path.textChanged.connect(self.update_filesuffix)
        

    def dragEnterEvent(self, event):
        # 드래그한 데이터가 URL(파일/폴더)을 포함하고 있는지 확인
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        # 드롭된 파일 경로 가져오기
        urls = event.mimeData().urls()
        if urls:
            file_path = urls[0].toLocalFile()
            path = Path(file_path)
            if path.is_file():
                # 파일일 때
                print(f"File Path: {file_path}")
                self.file_path.setText(file_path)
            elif path.is_dir():
                # 폴더일 때
                print(f"Folder Path: {file_path}")
                self.dup_folder_path.setText(file_path)
            else:
                print("경로가 존재하지 않음.")


    def reset_file(self):
        self.file_path.setText("")
    
    
    def update_filesuffix(self):
        raw_path = self.file_path.text().strip()
        
        if not raw_path:
            self.filesuffix.setText("_")
            self.before_raw_path = ""
            return
        
        source = Path(raw_path)
        if self.before_raw_path != raw_path:
            self.filesuffix.setText(source.suffix)
            self.update_preview()
        self.before_raw_path = raw_path
    
    
    def open_change_suffix_modal(self):
        raw_path = self.file_path.text().strip()
        if not raw_path:
            return
        
        dialog = QInputDialog(self)
        dialog.setWindowTitle("확장자 변경")
        dialog.setLabelText("변경할 확장자를 입력하세요.\n\n주의: 복제된 파일이 정상작동하지 않을 수도 있습니다.")
        dialog.setStyleSheet("QLabel { color: red; font-weight: bold; }")
        dialog.setTextValue(self.filesuffix.text())
        
        ok = dialog.exec_()
        if ok:
            text = dialog.textValue()
            print(f"입력된 텍스트: {text}")
            self.filesuffix.setText(text)
            self.update_preview()
    
    
    def select_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "복제할 파일 선택",
            "",
            "All Files (*.*)",
        )
        if path:
            self.file_path.setText(path)


    def reset_folder(self):
        self.dup_folder_path.setText("")


    def select_folder(self):
        orig_path = self.file_path.text().strip()
        base_path = "" if orig_path == "" else Path(self.file_path.text().strip()).parent
        path = QFileDialog.getExistingDirectory(
            self,
            "복제할 파일이 위치할 경로 선택",
            base_path,
        )
        if path:
            self.dup_folder_path.setText(path)

    def make_name(self, source: Path, index: int) -> str:
        filename = source.stem if self.new_name.text() == "" else self.new_name.text()
        indexname = f"{index:0{self.zero_index.value()}d}"
        result = f"{self.prefix.text()}{filename}{self.suffix.text()}{indexname}{self.filesuffix.text()}"
        return self.clean_filename(result)

    def update_preview(self):
        raw_path = self.file_path.text().strip()
        if not raw_path:
            self.preview.setPlainText("")
            self.preview_label.setText("")
            return

        source = Path(raw_path)
        if not source.exists():
            self.preview.setPlainText("")
            self.preview_label.setText("")
            return

        first_idx = self.start_count.value()
        last_idx = self.end_count.value()
        print_last_idx = min(1000 - 1, last_idx - first_idx) + first_idx
        text = ""
        for i in range(first_idx, print_last_idx+1):
            text += f"{self.make_name(source, i)}"
            text += "\n"
        if print_last_idx != last_idx:
            text += f"... and more {last_idx - print_last_idx} files . . ."
            text += "\n"
        text += "= = = = = END = = = = ="
        
        bar = self.preview.verticalScrollBar()
        last_scroll = bar.value()
        self.preview.setPlainText(text)
        bar.setValue(min(bar.maximum(), last_scroll))
        
        filecount = last_idx - first_idx + 1
        file_size = source.stat().st_size
        file_label_text = "ERROR"
        if filecount > 0:
            file_label_text = f"총 {filecount}개, 약 {self.format_file_size(file_size*filecount)}"
        file_label_text += f" (원본 {self.format_file_size(file_size)})"
        self.preview_label.setText(file_label_text)


    def format_file_size(self, st_size):
        """Gets the file size and formats it automatically into human-readable units."""
        try:
            # Get raw size in bytes
            size_bytes = st_size #source.stat().st_size
        except FileNotFoundError:
            return "File not found"

        # Define units
        for unit in ['Bytes', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
            
        return f"{size_bytes:.2f} PB"


    def check_number_order(self):
        """
        시작값과 끝값의 앞뒤 자리를 비교하고 
        끝 값을 무조건 시작값보다 크게 만듦.
        """
        first_idx = self.start_count.value()
        last_idx = self.end_count.value()
        
        if last_idx < first_idx:
            self.end_count.setValue(first_idx)
        

    def duplicate_files(self):
        raw_path = self.file_path.text().strip()
        if not raw_path:
            QMessageBox.warning(self, "파일 미선택", "복제할 파일을 먼저 선택하세요.")
            return

        source = Path(raw_path)
        if not source.is_file():
            QMessageBox.warning(self, "파일 오류", "선택한 파일을 찾을 수 없습니다.")
            return

        start_count = self.start_count.value()
        end_count = self.end_count.value()
        count = end_count+1 - start_count
        
        if count < 1 :
            QMessageBox.about(
                self,
                "오류",
                "입력 값에 오류가 있습니다."
            )
            self.check_number_order()
            return

        # 복제 파일 경로 지정
        destination_dir = source.parent
        if self.dup_folder_path.text() != "":
            try:
                raw_dup_path = self.dup_folder_path.text().strip()
                dup_path = Path(raw_dup_path)
                if dup_path.is_dir():
                    destination_dir = dup_path
                else:
                    destination_dir = dup_path.parent
            except:
                pass
        dest_check_text = "원본 경로와 동일" if destination_dir == source.parent else "원본과 다른 경로"
        
        result = QMessageBox.question(
            self,
            "복제 확인",
            f"""
정말로 이 파일을 아래 경로에 {count}번 복제할까요?

{source.name}
▶ {self.make_name(source, start_count)}

({dest_check_text})
{destination_dir}
""",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if result != QMessageBox.Yes:
            return

        self.duplicate_file_with_dialog(
            start_count, 
            end_count, 
            destination_dir, 
            source
            )
        
        
    def duplicate_file_with_dialog(self, start_count, end_count, destination_dir, source):
        total_steps = end_count+1 - start_count

        # 2. Initialize the Progress Dialog
        progress = QProgressDialog("복제중...", "Cancel", 0, total_steps, self)
        progress.setWindowTitle("Task Progress")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        
        # Force the dialog to appear immediately (removes default 4-second delay)
        progress.setMinimumDuration(0)
        created = 0
        skipped = 0

        try:
            for i in range(start_count, end_count + 1):
                progress.setValue(i - start_count + 1)
                # Check if the user clicked the 'Cancel' button
                if progress.wasCanceled():
                    print("Task canceled by user.")
                    break
                
                filename = self.make_name(source, i)
                destination = destination_dir / filename
                
                progress.setLabelText(filename)

                # 기존 파일을 덮어쓰지 않고 건너뜁니다.
                if destination.exists():
                    skipped += 1
                    continue

                shutil.copy2(source, destination)
                created += 1
                
                # Crucial: Process UI events so the dialog stays responsive and updates
                QApplication.processEvents()
            # The dialog closes automatically when it hits 'maximum' value or gets canceled

        except Exception as exc:
            QMessageBox.critical(
                self,
                "복제 오류",
                f"복제 중 오류가 발생했습니다.\n\n"
                f"생성: {created}개\n"
                f"건너뜀: {skipped}개\n\n"
                f"{exc}",
            )
            return

        result_text = "완료"
        if progress.wasCanceled():
            result_text = "취소"
        
        QMessageBox.information(
            self,
            f"복제 {result_text}",
            f"복제가 {result_text}되었습니다.\n\n"
            f"생성: {created}개\n"
            f"이미 존재하여 건너뜀: {skipped}개",
        )
        
    def open_website(self, url):
        # Pass a QUrl object to QDesktopServices
        QDesktopServices.openUrl(QUrl(url))
    
    def clean_filename(self, filename, replacement="_"):
        # Windows/Linux/macOS 파일 이름 금지 문자: \ / : * ? " < > |
        # 제어 문자 및 공백 등을 안전하게 변환
        cleaned = re.sub(r'[\/:*?"<>|\\\[\]]', replacement, filename)
        # 연속된 공백이나 치환 문자가 여러 개 생기는 경우 정리
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned

