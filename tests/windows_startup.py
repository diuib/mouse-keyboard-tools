"""Run on a disposable Windows CI runner with no Logitech hardware."""

import os
import subprocess
import sys
import time
from pathlib import Path


def command(*args):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "native.py", *args],
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=25,
    )
    print(args, result.returncode, result.stdout, result.stderr, flush=True)
    result.check_returncode()
    return result.stdout


if __name__ == "__main__":
    assert os.environ.get("GITHUB_ACTIONS") == "true" and sys.platform == "win32"
    os.chdir(Path(__file__).resolve().parents[1])
    assert "未运行" in command("status")
    try:
        command()
        time.sleep(2)
        report = command("status")
        assert "运行中" in report
        assert "鼠标增强已启用" in report
        assert "等待 K855" in report
        assert "运行中" in command()
        assert "已停止" in command("stop")
        assert "未运行" in command("status")
        # A partial installation must still allow keyboard follow, with explicit status.
        path = Path("mouse_buttons.py")
        backup = Path("mouse_buttons.disabled")
        path.rename(backup)
        try:
            command()
            time.sleep(1)
            report = command("status")
            assert "运行中" in report and "未检测到鼠标增强" in report
        finally:
            backup.rename(path)
            command("stop")
        command()
        time.sleep(1)
        assert "鼠标增强已启用" in command("status")
    finally:
        command("stop")
