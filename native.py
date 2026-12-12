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


def say(text):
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


def interfaces(pid):
    return [info for info in mx.enumerate_interfaces() if info["product_id"] == pid]


@contextmanager
def connected(pid):
    entries = interfaces(pid)
    if len({mx.interface_identity(e) for e in entries}) > 1:
        raise OSError("检测到多台同型号设备，请只保留一台连接。")
    for info in entries * 2:
        try:
            dev = mx.Device(info)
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
                yield (dev, 255, report, idx), hosts
                return
        finally:
            dev.close()
    yield None, None


def reporting(dev, idx, cid, enabled=None):
    # Write only the valid bit and value for analytics. No diversion or remapping.
    key = bytes((0, cid))
    payload = key if enabled is None else key + bytes((0, 0, 0, 2 + int(enabled)))
    r = mx.request(dev, mx.LONG, 255, idx, 2 if enabled is None else 3, payload)
    if not r or len(r) < 10 or r[4:6] != key:
        raise OSError("K855 未确认切换键上报设置。")
    return bool(r[9] & 1)


@contextmanager
def listen_keys(dev):
    idx = mx.resolve_feature(dev, mx.LONG, 255, 0x1B04)
    if not idx:
        raise OSError("无法读取 K855 的按键功能。")
    changed = []
    try:
        for cid in (0xD1, 0xD2, 0xD3):
            if not reporting(dev, idx, cid):
                changed.append(cid)
                reporting(dev, idx, cid, True)
                if not reporting(dev, idx, cid):
                    raise OSError("K855 未启用切换键上报。")
        yield idx
    finally:
        for cid in changed:
            try:
                reporting(dev, idx, cid, False)
            except OSError:
                pass  # Bluetooth handle has already disconnected on a host change.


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
    for delay in (0, 0.18):
        if delay:
            time.sleep(delay)
        with connected(M590) as (mouse, hosts):
            if not mouse:
                continue
            if hosts != (2, LOCAL - 1):
                say("M590 频道与本机不一致，已跳过。")
                return False
            if preview:
                say(f"预览：鼠标会切到 {dest}。")
                return False
            # The only host change command in this application goes to the mouse.
            mx.set_host(*mouse, dest - 1)
            say(f"已发送 M590 → {dest}。")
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
def windows_arrival():
    # HID arrival only. No message window and no keyboard hooks.
    import threading
    from ctypes import wintypes as w

    changed = threading.Event()
    api = ct.WinDLL("cfgmgr32")
    handler_type = ct.WINFUNCTYPE(
        w.DWORD, ct.c_void_p, ct.c_void_p, w.DWORD, ct.c_void_p, w.DWORD
    )

    @handler_type
    def on_device(handle, context, action, data, length):
        if action == 0:
            changed.set()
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
    if (
        api.CM_Register_Notification(ct.byref(spec), None, on_device, ct.byref(handle))
        != 0
    ):
        raise OSError("无法订阅 Windows 设备连接通知")

    def wait():
        if changed.wait(12):
            changed.clear()
            time.sleep(0.12)

    try:
        yield wait
    finally:
        api.CM_Unregister_Notification(handle)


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


def watch(dev, change, keys, preview, idle, period, stats):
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
        if not frame:
            # mxswitch's Windows driver returns empty bytes for both device
            # removal and timeouts. A disconnected handle returns immediately.
            if not MAC and timeout >= 50 and time.monotonic() - before < 0.025:
                errors += 1
                if errors >= 2:
                    raise OSError("K855 已离线")
                time.sleep(0.08)
            else:
                errors = 0
            continue
        errors = 0
        channel = target(frame, keys, change, LOCAL)
        if channel is None or channel == LOCAL:
            continue
        say(f"原生按键 {channel}")
        if channel == 3:
            say("手机频道，鼠标留在原处。")
        else:
            move_mouse(channel, preview)
        return channel


def session(preview, idle, period):
    with connected(K855) as (args, h):
        if not args or h != (3, LOCAL - 1):
            raise OSError(f"等待 K855 连接频道 {LOCAL}")
        dev, _, report, change = args
        if report != mx.LONG:
            raise OSError("K855 缺少长报文接口")
        with listen_keys(dev) as keys:
            say(f"READY  K855 在 {LOCAL}。原生键① Windows、② Mac、③手机。Ctrl+C 退出。")
            stats = [0]
            started = time.monotonic()
            try:
                return watch(dev, change, keys, preview, idle, period, stats)
            finally:
                say(
                    f"本次监听 {time.monotonic() - started:.0f} 秒，保活查询 {stats[0]} 次。"
                )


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
    say(f"原生省电联动 · 使用中每 {period:g} 秒查询一次，空闲 {IDLE_SECONDS} 秒暂停。")
    say("等待 K855 …")
    last = None
    backoff = 1
    try:
        with ExitStack() as stack:
            try:
                wait = stack.enter_context(mac_arrival() if MAC else windows_arrival())
            except (AttributeError, OSError):
                say("系统设备通知不可用，改为低频检查本机设备列表。")

                def wait():
                    time.sleep(2)

            while True:
                try:
                    while not interfaces(K855):
                        backoff = 1
                        wait()
                    dest = session(preview, idle, period)
                    if dest and "--one" in sys.argv:
                        return
                    say("等待 K855 返回 …")
                    backoff = 1
                    last = None
                    time.sleep(0.6)
                except OSError as exc:
                    if str(exc) != last:
                        say(f"{exc}，等待重连。")
                        last = str(exc)
                    time.sleep(backoff)
                    backoff = min(15, backoff * 2)
    except KeyboardInterrupt:
        say("已停止原生联动。")


if __name__ == "__main__":
    main()
