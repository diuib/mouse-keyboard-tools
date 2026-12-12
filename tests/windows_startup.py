"""Run on a disposable Windows CI runner with no Logitech hardware."""

import ctypes as ct
import os
import queue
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


def check_actions():
    """Exercise the actual Windows wait loop with private, synthetic thread messages."""
    sys.path.insert(0, str(Path.cwd()))
    import mouse_buttons as mb
    import native

    post = mb.bind(
        ct.WinDLL("user32"),
        "PostThreadMessageW",
        mb.w.BOOL,
        mb.DWORD,
        mb.DWORD,
        mb.PTR,
        ct.c_ssize_t,
    )
    actions = queue.Queue()
    test_msg = 0x8001

    with native.windows_control() as stop:
        buttons = mb.Buttons(print, stop)
        # No key presses go to the runner desktop. Keep the real Win32 waits and timer.
        buttons.foreground = lambda: 42
        buttons.modified = lambda: False
        buttons.dispatch = lambda action, hwnd: (
            actions.put(action) if action != "release_drag" else None
        )
        peek = buttons.peek

        def receive(ptr, *args):
            result = peek(ptr, *args)
            msg = ct.cast(ptr, ct.POINTER(mb.w.MSG)).contents
            if result and msg.message == test_msg:
                event = mb.MouseHook(mb.Point(12, 12), msg.lParam << 16, 0, msg.time, 0)
                assert buttons.callback(0, msg.wParam, ct.addressof(event)) == 1
            return result

        def button(msg, side=0):
            assert post(buttons.thread.native_id, test_msg, msg, side)

        def expect(action):
            actual = actions.get(timeout=3)
            print("Mouse action", actual, flush=True)
            assert actual == action, (actual, action)

        buttons.peek = receive
        buttons.thread.start()
        try:
            assert buttons.ready.wait(3) and buttons.thread.is_alive()
            for side, short, long in [(1, "back", "previous"), (2, "forward", "next")]:
                button(0x20B, side)
                button(0x20C, side)
                expect(short)
                button(0x20B, side)
                expect(long)
                button(0x20C, side)
            for _ in range(2):
                button(0x207)
                button(0x208)
                time.sleep(0.05)
            expect("close")
            button(0x207)
            expect("overview")
            button(0x208)
            button(0x207)
            button(0x208)
            expect("middle")
            time.sleep(0.5)
            assert actions.empty()
        finally:
            buttons.close()


if __name__ == "__main__":
    assert os.environ.get("GITHUB_ACTIONS") == "true" and sys.platform == "win32"
    os.chdir(Path(__file__).resolve().parents[1])
    assert "未运行" in command("status")
    check_actions()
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
