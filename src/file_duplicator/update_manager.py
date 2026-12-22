from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .github_update import (
    ReleaseInfo,
    download_release,
    get_latest_release,
    is_newer_version,
    verify_release,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAIN_EXE_NAME = "File-Duplicator.exe"
UPDATER_EXE_NAME = "updater.exe"


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def get_install_directory() -> Path:
    """
    Return the directory containing the running application.
    """

    return Path(sys.executable).resolve().parent


# ---------------------------------------------------------------------------
# ZIP extraction
# ---------------------------------------------------------------------------

def is_safe_zip_path(
    destination: Path,
    member_name: str,
) -> bool:
    """
    Prevent ZIP path traversal.
    """

    destination = destination.resolve()
    target = (destination / member_name).resolve()

    try:
        target.relative_to(destination)
        return True

    except ValueError:
        return False


def extract_zip(
    zip_path: Path,
    destination: Path,
) -> None:
    """
    Safely extract a ZIP archive.
    """

    destination.mkdir(
        parents=True,
        exist_ok=True,
    )

    with zipfile.ZipFile(
        zip_path,
        "r",
    ) as archive:

        for member in archive.infolist():

            if not is_safe_zip_path(
                destination,
                member.filename,
            ):
                raise RuntimeError(
                    f"Unsafe ZIP path detected:\n"
                    f"{member.filename}"
                )

        archive.extractall(destination)


# ---------------------------------------------------------------------------
# Update validation
# ---------------------------------------------------------------------------

def validate_update(
    update_directory: Path,
) -> None:
    """
    Verify that the extracted update has the expected
    PyInstaller onedir structure.
    """

    main_exe = (
        update_directory /
        MAIN_EXE_NAME
    )

    updater_exe = (
        update_directory /
        UPDATER_EXE_NAME
    )

    internal_directory = (
        update_directory /
        "_internal"
    )

    if not main_exe.is_file():
        raise RuntimeError(
            "Updated application executable was not found:\n"
            f"{main_exe}"
        )

    if not updater_exe.is_file():
        raise RuntimeError(
            "Updater executable was not found:\n"
            f"{updater_exe}"
        )

    if not internal_directory.is_dir():
        raise RuntimeError(
            "PyInstaller _internal directory was not found:\n"
            f"{internal_directory}"
        )


# ---------------------------------------------------------------------------
# Temporary updater
# ---------------------------------------------------------------------------

def prepare_temporary_updater(
    install_directory: Path,
    temp_directory: Path,
) -> Path:
    """
    Copy updater.exe outside the current installation directory.

    The copied updater performs the actual replacement.
    """

    source = (
        install_directory /
        UPDATER_EXE_NAME
    )

    destination = (
        temp_directory /
        UPDATER_EXE_NAME
    )

    if not source.is_file():
        raise RuntimeError(
            f"Updater executable was not found:\n"
            f"{source}"
        )

    shutil.copy2(
        source,
        destination,
    )

    return destination


# ---------------------------------------------------------------------------
# Updater launch
# ---------------------------------------------------------------------------

def launch_updater(
    updater_exe: Path,
    install_directory: Path,
    new_directory: Path,
) -> None:
    """
    Launch the temporary updater and terminate the main application.
    """

    pid = str(os.getpid())

    command = [
        str(updater_exe),
        "--pid",
        pid,
        "--install-dir",
        str(install_directory),
        "--new-dir",
        str(new_directory),
    ]

    subprocess.Popen(
        command,
        cwd=str(updater_exe.parent),
        close_fds=True,
    )


# ---------------------------------------------------------------------------
# Update preparation
# ---------------------------------------------------------------------------

def prepare_update(
    release: ReleaseInfo,
) -> Path:
    """
    Download and prepare a release.

    Returns:
        Path to the extracted new application directory.
    """

    temp_directory = Path(
        tempfile.mkdtemp(
            prefix="FileDuplicatorUpdate-"
        )
    )

    zip_path = (
        temp_directory /
        release.asset_name
    )

    new_directory = (
        temp_directory /
        "new"
    )

    print(
        f"Downloading {release.tag_name}..."
    )

    download_release(
        release,
        zip_path,
    )

    print("Verifying download...")

    verify_release(
        release,
        zip_path,
    )

    print("Extracting update...")

    extract_zip(
        zip_path,
        new_directory,
    )

    print("Validating update...")

    validate_update(
        new_directory,
    )

    return temp_directory


# ---------------------------------------------------------------------------
# Public update API
# ---------------------------------------------------------------------------

def check_for_update(
    current_version: str,
) -> ReleaseInfo | None:
    """
    Check GitHub for a newer version.

    Returns:
        ReleaseInfo if an update exists.
        None otherwise.
    """

    release = get_latest_release()

    if not is_newer_version(
        current_version,
        release.version,
    ):
        return None

    return release


def can_self_update() -> bool:
    """
    PyInstaller로 빌드된 실행 파일에서만 자동 업데이트가 가능하다.
    개발 환경(uv run main.py)에서는 sys.executable이 .venv의 python이므로
    설치 폴더 교체를 절대 수행하면 안 된다.
    """

    return bool(getattr(sys, "frozen", False))


def start_update(
    release: ReleaseInfo,
) -> None:
    """
    Download, prepare and start the updater.

    This function does NOT replace the application itself.
    It only prepares the update and launches updater.exe.
    The caller must quit the application right after this returns.
    """

    if not can_self_update():
        raise RuntimeError(
            "개발 환경에서는 자동 업데이트를 실행할 수 없습니다."
        )

    install_directory = (
        get_install_directory()
    )

    temp_directory = prepare_update(
        release,
    )

    new_directory = (
        temp_directory /
        "new"
    )

    updater_exe = (
        prepare_temporary_updater(
            install_directory,
            temp_directory,
        )
    )

    launch_updater(
        updater_exe,
        install_directory,
        new_directory,
    )