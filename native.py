"""K855/M590 Bluetooth. Only a known target can move the mouse.
No disconnect-based switching. Requires mxswitch.py in this directory."""

import ctypes as ct
import math
import signal
import sys
import time
from contextlib import ExitStack, contextmanager

try:
    import mxswitch as mx
except ImportError:
    raise SystemExit("缺少 mxswitch.py，请完整解压到同一目录。")

MAC = sys.platform == "darwin"
LOCAL = 2 if MAC else 1
K855, M590 = 0xB372, 0xB01B
ACTIVE_PERIOD = 5.0
IDLE_SECONDS = 8
VERSION = "1.7.8"


def say(text):
    if sys.stdout is not None:
        print(text, flush=True)


def prepare():
    if MAC:
        import hid

        # Avoid taking exclusive control away from macOS.
        lib = ct.CDLL(hid.__file__)
        lib.hid_darwin_set_open_exclusive.argtypes = [ct.c_int]
        lib.hid_darwin_set_open_exclusive.restype = None
        lib.hid_darwin_set_open_exclusive(0)
    elif sys.platform != "win32":
        raise SystemExit("Windows or macOS only.")


class MouseCache:
    """Keep only descriptors between switches. Never retain a handle or channel."""

    def __init__(self):
        self.generation = None  # No snapshots without Windows HID notifications.
        self.snapshot = None
        self.route = None

    def changed(self):
        self.generation = object()

    def recent(self):
        if self.snapshot and self.snapshot[0] is self.generation:
            return self.snapshot[1]
        return None


mouse_cache = MouseCache()


def interfaces(pid):
    generation = mouse_cache.generation
    devices = list(mx.enumerate_interfaces())
    if pid == K855 and generation is not None:
        # An arrival during enumeration invalidates even this in-flight scan.
        mouse_cache.snapshot = (generation, [e for e in devices if e["product_id"] == M590])
    return [info for info in devices if info["product_id"] == pid]


def check_unique(entries):
    if len({mx.interface_identity(e) for e in entries}) > 1:
        raise OSError("检测到多台同型号设备，请只保留一台连接。")


@contextmanager
def mouse_connection():
    # A K855 scan may already have found this mouse. Consume it only once.
    entries = mouse_cache.recent() or interfaces(M590)
    mouse_cache.snapshot = None
    route = mouse_cache.route
    mouse_cache.route = None
    if route:
        info, report, idx = route
        check_unique(entries)
        if info in entries:
            with ExitStack() as stack:
                try:
                    dev = mx.Device(info)
                    stack.callback(dev.close)
                    hosts = mx.host_info(dev, 255, report, idx)
                except OSError:
                    hosts = None
                if hosts in ((2, 0), (2, 1)):
                    # Keep the write outside the retry handler.
                    mouse_cache.route = route
                    yield (dev, 255, report, idx), hosts, True
                    return
            entries = None  # Stale descriptor or feature. Discover again.
    with connected(M590, entries) as (mouse, hosts):
        yield mouse, hosts, False


@contextmanager
def connected(pid, entries=None):
    if entries is None:
        entries = interfaces(pid)
    check_unique(entries)
    for info in entries * 2:
        try:
            raw = mx.Device(info)
            dev = KeyboardSetup(raw) if pid == K855 else raw
        except OSError:
            continue
        try:
            idx = 0
            for report in (mx.LONG, mx.SHORT):
                if info["out_len"] and mx.FRAME_LEN[report] > info["out_len"]:
                    continue
                try:
                    idx = mx.resolve_feature(dev, report, 255, mx.FEAT_CHANGE_HOST)
                    if idx:
                        hosts = mx.host_info(dev, 255, report, idx)
                        if hosts:
                            break
                        idx = 0
                except OSError:
                    idx = 0
            if idx:
                if pid == M590 and not MAC and hosts == (2, LOCAL - 1):
                    mouse_cache.route = (info, report, idx)
                yield (dev, 255, report, idx), hosts
                return
        finally:
            raw.close()
    yield None, None


def reporting(dev, idx, cid, enabled=None):
    # Write only the valid bit and value for analytics. No diversion or remapping.
    key = bytes((0, cid))
    payload = key if enabled is None else key + bytes((0, 0, 0, 2 + int(enabled)))
    r = mx.request(dev, mx.LONG, 255, idx, 2 if enabled is None else 3, payload)
    if not r or len(r) < 10 or r[4:6] != key:
        raise OSError("K855 未确认切换键上报设置。")
    return bool(r[9] & 1)


class EarlySwitch(Exception):
    """A validated channel notification interrupted a setup request."""


class KeyboardSetup:
    """Observe unsolicited K855 frames before mx.request filters its replies."""

    def __init__(self, raw):
        self.raw = raw
        self.write = raw.write
        self.change = self.keys = None
        self.pending = []

    def read(self, timeout_ms):
        frame = self.raw.read(timeout_ms)
        if len(frame) >= 7 and frame[3] in (0, 0x20):
            # Feature indices are per device. Validate early frames only once
            # the channel and the corresponding feature have been confirmed.
            if (frame[3] == 0 and not self.change) or (frame[3] == 0x20 and not self.keys):
                self.pending.append(frame)
            else:
                self.check(frame)
        return frame

    def check(self, frame):
        dest = target(frame, self.keys, self.change, LOCAL)
        if dest is not None and dest != LOCAL:
            raise EarlySwitch(dest)

    def arm(self, change, cleanup):
        self.change = change
        for frame in self.pending:
            if frame[3] == 0:
                self.check(frame)
        self.keys = mx.resolve_feature(self, mx.LONG, 255, 0x1B04)
        if not self.keys:
            raise OSError("无法读取 K855 的按键功能。")
        for frame in self.pending:
            if frame[3] == 0x20:
                self.check(frame)
        self.pending.clear()

        # On Windows only channel 2 moves the mouse. Never remap the keys.
        self.cid = 0xD0 + (3 - LOCAL)
        if not reporting(self, self.keys, self.cid):
            cleanup.callback(self.restore)
            reporting(self, self.keys, self.cid, True)
            if not reporting(self, self.keys, self.cid):
                raise OSError("K855 未启用切换键上报。")
        return self.keys

    def restore(self):
        try:
            self.raw.next_sw_id = self.next_sw_id
            reporting(self.raw, self.keys, self.cid, False)
        except OSError:
            pass  # The keyboard has usually disconnected already.


def target(frame, keys, change, here):
    # On the K855, event 2 reports the two-byte CID and the press flag.
    if len(frame) < 7 or frame[0] not in (0x10, 0x11) or frame[1] not in (0, 255):
        return None
    if (
        frame[2] == keys
        and frame[3] == 0x20
        and frame[4] == 0
        and frame[6] == 1
        and 0xD1 <= frame[5] <= 0xD3
    ):
        return frame[5] - 0xD0
    if frame[2] == change and frame[3] == 0 and frame[4] == here - 1 and frame[5] < 3:
        return frame[5] + 1
    return None


def move_mouse(dest, preview=False):
    if dest != 3 - LOCAL:
        return False
    started = time.monotonic()
    for delay in (0, 0.18):
        if delay:
            pause(delay)
        with mouse_connection() as (mouse, hosts, reused):
            if not mouse:
                continue
            if hosts != (2, LOCAL - 1):
                say("M590 频道与本机不一致，已跳过。")
                return False
            if preview:
                say(f"预览：鼠标会切到 {dest}。")
                return False
            # The only host change command in this application goes to the mouse.
            pause()
            mx.set_host(*mouse, dest - 1)
            elapsed = round((time.monotonic() - started) * 1000)
            mode = "复用接口" if reused else "完整查询"
            say(f"已发送 M590 → {dest}。{mode}，本机用时 {elapsed} 毫秒。")
            return True
    say("未读到 M590，未发送切换指令。请唤醒鼠标，必要时用鼠标实体键同步。")
    return False


def idle_meter():
    """Seconds since any local input; obtain only elapsed time, never the input."""
    if MAC:
        cg = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        seconds = cg.CGEventSourceSecondsSinceLastEventType
        seconds.argtypes = [ct.c_int32, ct.c_uint32]
        seconds.restype = ct.c_double
        return lambda: seconds(1, 0xFFFFFFFF)
    ui = ct.WinDLL("user32")
    tick = ct.WinDLL("kernel32").GetTickCount
    tick.restype = ct.c_uint32
    buf = (ct.c_uint32 * 2)(8, 0)

    def idle():
        if ui.GetLastInputInfo(ct.byref(buf)):
            return ((tick() - buf[1]) & 0xFFFFFFFF) * 0.001
        return float("inf")

    return idle


@contextmanager
def windows_arrival(buttons=None):
    # HID arrival only. No message window and no keyboard hooks.
    from ctypes import wintypes as w

    kernel = mx.kernel32
    kernel.SetEvent.argtypes = [w.HANDLE]
    kernel.SetEvent.restype = w.BOOL
    kernel.WaitForMultipleObjects.argtypes = [
        w.DWORD,
        ct.POINTER(w.HANDLE),
        w.BOOL,
        w.DWORD,
    ]
    kernel.WaitForMultipleObjects.restype = w.DWORD
    api = ct.WinDLL("cfgmgr32")
    handler_type = ct.WINFUNCTYPE(
        w.DWORD, ct.c_void_p, ct.c_void_p, w.DWORD, ct.c_void_p, w.DWORD
    )

    @handler_type
    def on_device(handle, context, action, data, length):
        mouse_cache.changed()
        if action == 0:
            kernel.SetEvent(changed)
        elif action == 1 and buttons:  # HID removal, including a manual switch
            buttons.reset()
        return 0

    # CM_NOTIFY_FILTER holds a union large enough for WCHAR[MAX_DEVICE_ID_LEN].
    class Interface(ct.Union):
        _fields_ = [
            ("guid", mx.GUID),
            ("handle", ct.c_void_p),
            ("instance", w.WCHAR * 200),
        ]

    class Filter(ct.Structure):
        _fields_ = [
            ("size", w.DWORD),
            ("flags", w.DWORD),
            ("kind", w.DWORD),
            ("reserved", w.DWORD),
            ("u", Interface),
        ]

    spec = Filter()
    spec.size = ct.sizeof(spec)
    mx.hid_dll.HidD_GetHidGuid(ct.byref(spec.u.guid))
    handle = ct.c_void_p()
    changed = kernel.CreateEventW(None, False, False, None)
    if not changed:
        raise ct.WinError(ct.get_last_error())
    handles = (w.HANDLE * 2)(_stop_handle, changed)
    if (
        api.CM_Register_Notification(ct.byref(spec), None, on_device, ct.byref(handle))
        != 0
    ):
        kernel.CloseHandle(changed)
        raise OSError("无法订阅 Windows 设备连接通知")

    mouse_cache.changed()
    # Try immediately on arrival, with one short fallback if the HID collection
    # is not enumerable yet. The normal disconnected wait stays at 12 seconds.
    timeout = 12000

    def wait():
        nonlocal timeout
        result = kernel.WaitForMultipleObjects(2, handles, False, timeout)
        if result == 0:
            raise StopRequested
        if result not in (1, 258):
            raise ct.WinError(ct.get_last_error())
        timeout = 120 if result == 1 else 12000

    try:
        yield wait
    finally:
        api.CM_Unregister_Notification(handle)
        mouse_cache.generation = None
        kernel.CloseHandle(changed)


@contextmanager
def mac_arrival():
    # Wait for IOHIDDevice publication in IOKit. No open or seize of input devices.
    io = ct.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ptr, u32 = ct.c_void_p, ct.c_uint32

    def typed(func, ret, *arg):
        func.restype, func.argtypes = ret, list(arg)
        return func

    port = typed(io.IONotificationPortCreate, ptr, u32)(0)
    if not port:
        raise OSError("没有 IOKit 通知端口")
    mode = ptr.in_dll(cf, "kCFRunLoopDefaultMode")
    loop = typed(cf.CFRunLoopGetCurrent, ptr)()
    src = typed(io.IONotificationPortGetRunLoopSource, ptr, ptr)(port)
    nxt = typed(io.IOIteratorNext, u32, u32)
    drop = typed(io.IOObjectRelease, u32, u32)
    run = typed(cf.CFRunLoopRunInMode, ct.c_int, ptr, ct.c_double, ct.c_bool)
    iterator = u32()
    callback = ct.CFUNCTYPE(None, ptr, u32)

    @callback
    def drain(_, it):
        while True:
            obj = nxt(it)
            if not obj:
                return
            drop(obj)

    try:
        matcher = typed(io.IOServiceMatching, ptr, ct.c_char_p)(b"IOHIDDevice")
        register = typed(
            io.IOServiceAddMatchingNotification,
            u32,
            ptr,
            ct.c_char_p,
            ptr,
            callback,
            ptr,
            ct.POINTER(u32),
        )
        if register(
            port, b"IOServiceFirstMatch", matcher, drain, None, ct.byref(iterator)
        ):
            raise OSError("无法订阅 Mac 设备连接通知")
        typed(cf.CFRunLoopAddSource, None, ptr, ptr, ptr)(loop, src, mode)
        drain(None, iterator.value)

        def wait():
            if run(mode, 8.0, True) == 4:
                time.sleep(0.12)

        yield wait
    finally:
        if src:
            typed(cf.CFRunLoopRemoveSource, None, ptr, ptr, ptr)(loop, src, mode)
        if iterator.value:
            drop(iterator)
        typed(io.IONotificationPortDestroy, None, ptr)(port)


def watch(dev, change, keys, preview, idle, period, stats, buttons=None):
    """Read unsolicited switch notifications even when idle. No catch-up bursts."""
    due = time.monotonic() + period
    errors = 0
    token = 8
    while True:
        now = time.monotonic()
        if now >= due:
            if idle() >= IDLE_SECONDS:
                # A local timeout only. No writes to the keyboard while idle.
                due = now + 1.0
            else:
                dev.write(mx.build_frame(mx.LONG, 255, change, 0, b"", token))
                token = 8 + ((token + 1) % 8)
                stats[0] += 1
                due = now + period
        # Block in the OS. Only inspect HID++ events, no general keyboard hooks.
        timeout = max(1, math.ceil((due - time.monotonic()) * 1000))
        before = time.monotonic()
        frame = dev.read(timeout)
        pause()
        if not frame:
            # mxswitch's Windows driver returns empty bytes for both device
            # removal and timeouts. A disconnected handle returns immediately.
            if not MAC and timeout >= 50 and time.monotonic() - before < 0.025:
                errors += 1
                if errors >= 2:
                    raise OSError("K855 已离线")
                pause(0.08)
            else:
                errors = 0
            continue
        errors = 0
        channel = target(frame, keys, change, LOCAL)
        if channel is None or channel == LOCAL:
            continue
        return follow(channel, preview, buttons)


def follow(channel, preview, buttons):
    if buttons:
        buttons.reset()
    say(f"原生按键 {channel}")
    if channel == 3:
        say("手机频道，鼠标留在原处。")
    else:
        move_mouse(channel, preview)
    return channel


def session(preview, idle, period, buttons=None):
    with connected(K855) as (args, h):
        if not args or h != (3, LOCAL - 1):
            raise OSError(f"等待 K855 连接频道 {LOCAL}")
        dev, _, report, change = args
        if report != mx.LONG:
            raise OSError("K855 缺少长报文接口")
        with ExitStack() as cleanup:
            try:
                keys = dev.arm(change, cleanup)
            except EarlySwitch as switch:
                pause()  # Respect stop even if it arrived during a setup read.
                say("初始化期间收到切换通知。")
                return follow(switch.args[0], preview, buttons)
            if sys.platform == "win32":
                cleanup.enter_context(windows_keyboard_ready())
            say(f"READY  K855 在 {LOCAL}。原生键① Windows、② Mac、③手机。Ctrl+C 退出。")
            stats = [0]
            started = time.monotonic()
            try:
                return watch(dev.raw, change, keys, preview, idle, period, stats, buttons)
            finally:
                say(
                    f"本次监听 {time.monotonic() - started:.0f} 秒，保活查询 {stats[0]} 次。"
                )


# The Windows worker owns the named event. No PID files or process-name matching.
STOP_NAME = r"Local\K855_M590_Native.Stop"
KEYBOARD_NAME = r"Local\K855_M590_Native.Keyboard"
BUTTONS_NAME = r"Local\K855_M590_Native.Buttons"
_stop_handle = None


@contextmanager
def windows_keyboard_ready():
    # Present only while the K855 session has successfully subscribed to its keys.
    handle = mx.kernel32.CreateEventW(None, True, False, KEYBOARD_NAME)
    try:
        yield
    finally:
        if handle:
            mx.kernel32.CloseHandle(handle)


class StopRequested(Exception):
    pass


def pause(seconds=0):
    """Wait interruptibly without polling or generating extra HID traffic."""
    if _stop_handle is None:
        if seconds:
            time.sleep(seconds)
        return
    result = mx.kernel32.WaitForSingleObject(_stop_handle, round(seconds * 1000))
    if result == 0:
        raise StopRequested
    if result != 258:  # WAIT_TIMEOUT
        raise ct.WinError(ct.get_last_error())


def windows_state(stop=False, *, name=STOP_NAME):
    from ctypes import wintypes as w

    api = mx.kernel32
    api.OpenEventW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    api.OpenEventW.restype = w.HANDLE
    api.SetEvent.argtypes = [w.HANDLE]
    api.SetEvent.restype = w.BOOL
    # SYNCHRONIZE, plus EVENT_MODIFY_STATE only when asking to stop.
    handle = api.OpenEventW(0x100000 | (2 if stop else 0), False, name)
    if not handle:
        error = ct.get_last_error()
        if error == 2:
            return "未运行"
        raise ct.WinError(error)
    try:
        if stop and not api.SetEvent(handle):
            raise ct.WinError(ct.get_last_error())
        state = api.WaitForSingleObject(handle, 0)
        if state not in (0, 258):
            raise ct.WinError(ct.get_last_error())
        return "正在退出" if state == 0 else "运行中"
    finally:
        api.CloseHandle(handle)


def windows_autostart(action):
    """Only an explicit auto/noauto command changes the current user's Run entry."""
    import winreg
    from pathlib import Path

    root = winreg.HKEY_CURRENT_USER
    run = r"Software\Microsoft\Windows\CurrentVersion\Run"
    name = "K855 M590 Native"
    try:
        if action == "auto":
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            if not pythonw.is_file():
                raise SystemExit(f"找不到 {pythonw}，未设置自启。")
            # pythonw has no console. Run the listener directly at sign-in.
            command = f'"{pythonw}" -B "{Path(__file__).absolute()}" --foreground'
            if len(command.encode("utf-16-le")) > 520:
                raise SystemExit("自启命令超过 260 个字符，请缩短脚本路径。")
            with winreg.CreateKeyEx(root, run, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)
            say("已为当前用户设置登录自启。")
        elif action == "noauto":
            try:
                with winreg.OpenKey(root, run, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
            say("已取消登录自启。当前运行状态不变。")
        elif action == "status":
            try:
                with winreg.OpenKey(root, run, 0, winreg.KEY_QUERY_VALUE) as key:
                    winreg.QueryValueEx(key, name)
                say("登录启动项已登记。")
            except FileNotFoundError:
                say("未设置登录自启。")
    except OSError as exc:
        raise SystemExit(
            f"无法访问当前用户的启动项，请检查权限或单位策略。{exc}"
        ) from None


def windows_command(action, options):
    import os
    import subprocess

    if action == "status":
        say(f"当前目录的键鼠联动脚本 {VERSION}")
    state = windows_state(stop=action == "stop")
    if action == "status" or (action == "stop" and state == "未运行"):
        if action == "status" and state == "运行中":
            if windows_state(name=BUTTONS_NAME) == "运行中":
                say("鼠标增强已启用。")
            else:
                say("未检测到鼠标增强。请确认新版脚本已放在同一目录，停止旧进程后再启动。")
            say("K855 监听就绪。" if windows_state(name=KEYBOARD_NAME) == "运行中" else "等待 K855 连接或就绪。")
        say(state)
        return
    if action == "stop":
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            time.sleep(0.1)
            if windows_state() == "未运行":
                say("已停止。")
                return
        raise SystemExit("已请求退出，请稍后用 python native.py status 确认。")
    if state != "未运行":
        say(state)
        return
    child = subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            os.path.abspath(__file__),
            "--foreground",
            *options,
        ],
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if windows_state() == "运行中":
            say("已在后台运行。退出命令：python native.py stop")
            return
        if child.poll() is not None:
            raise SystemExit(
                "后台启动失败。请先关闭旧版，再用 python native.py --foreground 查看原因。"
            )
        time.sleep(0.05)
    raise SystemExit("尚未确认启动，请用 python native.py status 查看状态。")


@contextmanager
def windows_control():
    global _stop_handle
    handle = mx.kernel32.CreateEventW(None, True, False, STOP_NAME)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    _stop_handle = handle
    try:
        yield handle
    finally:
        _stop_handle = None
        mx.kernel32.CloseHandle(handle)


def claim():
    if MAC:
        import fcntl

        lock = open(__file__, "rb")  # noqa: SIM115 - retained for the process lifetime
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("原生联动已在运行。") from None
        return lock
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ct.c_void_p
    lock = kernel.CreateMutexW(None, False, "Local\\K855_M590_Native")
    if not lock or ct.get_last_error() == 183:
        raise SystemExit("无法启动，请检查是否已在运行。")
    return lock


def main():
    args = sys.argv[1:]
    if sys.platform == "win32":
        if sys.stdout is not None:
            sys.stdout.reconfigure(errors="replace")
        if args in (["auto"], ["noauto"]):
            windows_autostart(args[0])
            if args == ["auto"]:
                windows_command("start", [])
            return
        if args in (["status"], ["stop"]):
            windows_command(args[0], [])
            if args == ["status"]:
                windows_autostart("status")
            return
        if args[:1] == ["start"]:
            args = args[1:]
        if any(
            a not in ("--foreground", "--steady", "--preview", "--one") for a in args
        ):
            raise SystemExit(
                "用法: python native.py [auto|noauto|start|stop|status|--foreground|--steady]"
            )
        # Preview and one-shot diagnostics stay attached to their console.
        if not any(a in args for a in ("--foreground", "--preview", "--one")):
            return windows_command("start", args)
    prepare()
    _lock = claim()

    def finish(*_):
        raise KeyboardInterrupt

    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if sig:
            signal.signal(sig, finish)
    preview = "--preview" in sys.argv
    period = 0.8 if "--steady" in sys.argv else ACTIVE_PERIOD
    idle = idle_meter()
    if preview:
        say("预览模式，不切鼠标。")
    say(f"原生省电联动 {VERSION} · 使用中每 {period:g} 秒查询一次，空闲 {IDLE_SECONDS} 秒暂停。")
    say("等待 K855 …")
    last = None
    backoff = 0.12
    try:
        with ExitStack() as stack:
            buttons = None
            if not MAC:
                stop = stack.enter_context(windows_control())
                if not preview and "--one" not in args:
                    try:
                        import mouse_buttons

                        buttons = stack.enter_context(mouse_buttons.running(say, stop))
                    except (ImportError, OSError, RuntimeError, AttributeError) as exc:
                        say(f"未启用鼠标增强，键鼠联动继续运行。{exc}")
            try:
                wait = stack.enter_context(mac_arrival() if MAC else windows_arrival(buttons))
            except (AttributeError, OSError):
                say("系统设备通知不可用，改为低频检查本机设备列表。")

                def wait():
                    pause(2)

            while True:
                try:
                    pause()
                    while not interfaces(K855):
                        backoff = 0.12
                        wait()
                    dest = session(preview, idle, period, buttons)
                    if dest and "--one" in sys.argv:
                        return
                    say("等待 K855 返回 …")
                    backoff = 0.12
                    last = None
                    pause(0.6)
                except OSError as exc:
                    if str(exc) != last:
                        say(f"{exc}，等待重连。")
                        last = str(exc)
                    pause(backoff)
                    backoff = min(15, max(1, backoff * 2))
    except (KeyboardInterrupt, StopRequested):
        say("已停止原生联动。")


if __name__ == "__main__":
    main()
