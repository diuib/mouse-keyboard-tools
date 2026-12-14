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
        # Keep dispatch and the real Windows message pump. Capture only the final
        # INPUT array, so the runner never sends a shortcut to another application.
        focus = [42]
        buttons.foreground = lambda: focus[0]
        buttons.modified = lambda: False
        buttons.position = lambda point: True
        buttons.window_at = lambda point: 42
        buttons.ancestor = lambda hwnd, mode: 42

        def capture(n, batch, size):
            assert n == len(batch) and size == ct.sizeof(mb.Input)
            if batch[0].kind == 1:
                fields = [(p.data.key.vk, p.data.key.flags) for p in batch]
                if n == 6:
                    assert [flags for _, flags in fields] == [1, 0, 1, 3, 2, 3]
                keys = tuple(vk for vk, _ in fields)
                actions.put(
                    {
                        (91, 17, 37, 37, 17, 91): "previous",
                        (91, 17, 39, 39, 17, 91): "next",
                        (17, 87, 87, 17): "close",
                        (91, 9, 9, 91): "overview",
                    }[keys]
                )
            else:
                assert n == 2
                actions.put({0: "middle", 1: "back", 2: "forward"}[batch[0].data.mouse.data])
            return n

        buttons.send = capture
        peek = buttons.peek

        def receive(ptr, *args):
            result = peek(ptr, *args)
            msg = ct.cast(ptr, ct.POINTER(mb.w.MSG)).contents
            if result and msg.message == test_msg:
                side, flags = divmod(msg.lParam, 2)
                event = mb.MouseHook(mb.Point(12, 12), side << 16, flags, msg.time, 0)
                assert buttons.callback(0, msg.wParam, ct.addressof(event)) == 1
            return result

        def button(msg, side=0, injected=False):
            assert post(buttons.thread.native_id, test_msg, msg, 2 * side + int(injected))

        def expect(action):
            actual = actions.get(timeout=3)
            print("Mouse action", actual, flush=True)
            assert actual == action, (actual, action)

        buttons.peek = receive
        buttons.thread.start()
        try:
            assert buttons.ready.wait(3) and buttons.thread.is_alive()
            # M590 default layout: front = XBUTTON2, rear = XBUTTON1.
            front, rear = 2, 1
            sides = [(front, "forward", "previous"), (rear, "back", "next")]
            for side, short, long in sides:
                button(0x20B, side)
                button(0x20C, side)
                expect(short)
                button(0x20B, side)
                expect(long)
                button(0x20C, side)
            for side, short, long in sides:
                print("Injected XBUTTON", side, flush=True)
                button(0x20B, side, injected=True)
                button(0x20C, side, injected=True)
                expect(short)
                button(0x20B, side, injected=True)
                expect(long)
                button(0x20C, side, injected=True)
            for i in range(3):
                # Switch right from a window, then back from an empty desktop.
                for side, foreground, action in [(rear, 42, "next"), (front, None, "previous")]:
                    focus[0] = foreground
                    button(0x20B, side)
                    expect(action)
                    if i != 0:  # omit the first release for each side
                        button(0x20C, side)
            focus[0] = 42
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
        assert "当前目录的键鼠联动脚本 1.7.7" in report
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
