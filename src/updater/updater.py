from __future__ import annotations

import argparse
import ctypes
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path


MAIN_EXE_NAME = "File-Duplicator.exe"

WAIT_TIMEOUT_MS = 30_000
RETRY_INTERVAL = 0.5
MAX_REPLACE_RETRIES = 60


# ---------------------------------------------------------------------------
# Windows process handling
# ---------------------------------------------------------------------------

def wait_for_process_exit(
    pid: int,
    timeout_ms: int = WAIT_TIMEOUT_MS,
) -> bool:
    """
    Wait until a Windows process exits.
    """

    kernel32 = ctypes.WinDLL(
        "kernel32",
        use_last_error=True,
    )

    SYNCHRONIZE = 0x00100000
    WAIT_OBJECT_0 = 0x00000000

    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.WaitForSingleObject.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD

    kernel32.CloseHandle.argtypes = [
        wintypes.HANDLE,
    ]
    kernel32.CloseHandle.restype = wintypes.BOOL

    process_handle = kernel32.OpenProcess(
        SYNCHRONIZE,
        False,
        pid,
    )

    # Process has already exited.
    if not process_handle:
        return True

    try:
        result = kernel32.WaitForSingleObject(
            process_handle,
            timeout_ms,
        )

        return result == WAIT_OBJECT_0

    finally:
        kernel32.CloseHandle(
            process_handle
        )


# ---------------------------------------------------------------------------
# File operations
# ---------------------------------------------------------------------------

def remove_directory(
    path: Path,
) -> None:

    if path.exists():
        shutil.rmtree(path)


def replace_installation(
    current_dir: Path,
    new_dir: Path,
) -> Path:
    """
    Replace current installation with the new directory.

    Returns:
        Backup directory.
    """

    backup_dir = current_dir.with_name(
        f"{current_dir.name}.old"
    )

    if backup_dir.exists():
        remove_directory(
            backup_dir
        )

    # Move current installation to backup.
    for _ in range(MAX_REPLACE_RETRIES):

        try:
            current_dir.rename(
                backup_dir
            )
            break

        except PermissionError:
            time.sleep(
                RETRY_INTERVAL
            )

    else:
        raise RuntimeError(
            "Could not move the existing installation."
        )

    try:

        # Move the new installation into
        # the original installation path.
        # new_dir은 %TEMP%(보통 C:)에 있으므로 설치 드라이브가 다르면
        # rename이 실패한다. shutil.move는 이 경우 복사로 대체한다.
        shutil.move(
            str(new_dir),
            str(current_dir),
        )

    except Exception:

        # Roll back immediately.
        if current_dir.exists():
            remove_directory(
                current_dir
            )

        if backup_dir.exists():
            backup_dir.rename(
                current_dir
            )

        raise

    return backup_dir


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_new_installation(
    new_dir: Path,
) -> None:

    main_exe = (
        new_dir /
        MAIN_EXE_NAME
    )

    internal_dir = (
        new_dir /
        "_internal"
    )

    if not main_exe.is_file():
        raise RuntimeError(
            f"Missing application executable:\n"
            f"{main_exe}"
        )

    if not internal_dir.is_dir():
        raise RuntimeError(
            f"Missing _internal directory:\n"
            f"{internal_dir}"
        )


# ---------------------------------------------------------------------------
# Application launch
# ---------------------------------------------------------------------------

def launch_application(
    install_dir: Path,
) -> None:

    executable = (
        install_dir /
        MAIN_EXE_NAME
    )

    if not executable.is_file():
        raise RuntimeError(
            f"Application executable not found:\n"
            f"{executable}"
        )

    subprocess.Popen(
        [str(executable)],
        cwd=str(install_dir),
        close_fds=True,
    )


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

def perform_update(
    pid: int,
    install_dir: Path,
    new_dir: Path,
) -> None:

    install_dir = install_dir.resolve()
    new_dir = new_dir.resolve()

    print(
        f"Waiting for process {pid}..."
    )

    if not wait_for_process_exit(pid):
        raise RuntimeError(
            "The main application did not exit "
            "within the timeout."
        )

    print(
        "Main application exited."
    )

    if not new_dir.is_dir():
        raise RuntimeError(
            f"New installation directory does not exist:\n"
            f"{new_dir}"
        )

    validate_new_installation(
        new_dir
    )

    print(
        "Replacing installation..."
    )

    backup_dir = replace_installation(
        install_dir,
        new_dir,
    )

    try:

        print(
            "Launching updated application..."
        )

        launch_application(
            install_dir
        )

    except Exception:

        print(
            "Failed to launch updated application."
        )

        print(
            "Restoring previous installation..."
        )

        if install_dir.exists():
            remove_directory(
                install_dir
            )

        if backup_dir.exists():
            backup_dir.rename(
                install_dir
            )

        raise

    # Give the newly launched application
    # enough time to start before removing
    # the backup.
    time.sleep(1.0)

    try:

        remove_directory(
            backup_dir
        )

        print(
            "Old installation removed."
        )

    except Exception as exc:

        # The update itself has succeeded.
        # The backup can simply remain and be
        # cleaned up on a future update.
        print(
            f"Warning: could not remove backup:\n"
            f"{exc}"
        )

    print(
        "Update completed successfully."
    )


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def parse_arguments() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description="File Duplicator updater"
    )

    parser.add_argument(
        "--pid",
        type=int,
        required=True,
    )

    parser.add_argument(
        "--install-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--new-dir",
        type=Path,
        required=True,
    )

    return parser.parse_args()


def show_error(
    message: str,
) -> None:

    MB_ICONERROR = 0x10

    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            message,
            "File Duplicator Updater",
            MB_ICONERROR,
        )

    except Exception:
        pass


def main() -> int:

    args = parse_arguments()

    try:

        perform_update(
            pid=args.pid,
            install_dir=args.install_dir,
            new_dir=args.new_dir,
        )

        return 0

    except Exception as exc:

        print(
            "Update failed:",
            file=sys.stderr,
        )

        print(
            str(exc),
            file=sys.stderr,
        )

        # --noconsole 빌드에서는 print가 보이지 않으므로 메시지 박스로 알린다.
        show_error(
            "업데이트에 실패했습니다.\n\n"
            f"{exc}"
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(
        main()
    )