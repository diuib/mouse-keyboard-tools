"""Windows mouse buttons. No HID access, keyboard hook, or idle timer."""

import ctypes as ct
import sys
import threading
from collections import deque
from contextlib import contextmanager
from ctypes import wintypes as w

SIDE_HOLD_MS = 200
MIDDLE_HOLD_MS = 200
DOUBLE_MS = 300
SLOP_PX = 6
READY_NAME = r"Local\K855_M590_Native.Buttons"

SIDES = {"back": "后退", "forward": "前进"}
DESKTOP = {"previous": "Win+Ctrl+左", "next": "Win+Ctrl+右"}
EXTRA_TAG = 0x4D353930  # never process our own replays

HOLD_MS = {"back": SIDE_HOLD_MS, "forward": SIDE_HOLD_MS, "middle": MIDDLE_HOLD_MS}
LONG = {"forward": "previous", "back": "next", "middle": "overview"}
KEYS = {
    "previous": (0x5B, 0x11, 0x25),  # Win + Ctrl + Left
    "next": (0x5B, 0x11, 0x27),
    "overview": (0x5B, 0x09),
    "close": (0x11, 0x57),  # Ctrl + W
}


def near(a, b):
    return abs(a[0] - b[0]) <= SLOP_PX and abs(a[1] - b[1]) <= SLOP_PX


class Gestures:
    """Only two completed short clicks can close a tab. Times are in ms."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.down = {}
        self.drag = False
        self.pending = None
        self.actions = deque()

    def deadline(self):
        times = [p[0] + HOLD_MS[key] for key, p in self.down.items() if p]
        if self.pending:
            times.append(self.pending[0] + DOUBLE_MS)
        return min(times, default=None)

    def expire(self, now):
        if self.pending and now >= self.pending[0] + DOUBLE_MS:
            if now - self.pending[0] < DOUBLE_MS + 500:
                self.single()
            else:
                self.pending = None  # e.g. resume from sleep
        for button, press in self.down.items():
            if press and now >= press[0] + HOLD_MS[button]:
                self.down[button] = None  # consume the eventual release
                if now - press[0] < HOLD_MS[button] + 500:
                    self.actions.append((LONG[button], press[1]))

    def single(self):
        _, hwnd, _ = self.pending
        self.actions.append(("middle", hwnd))
        self.pending = None

    def move(self, point):
        if self.pending and not near(point, self.pending[2]):
            self.single()
        press = self.down.get("middle")
        if press and not near(point, press[2]):
            # A drag has its own balanced down/up, even across device removal.
            self.down["middle"] = None
            self.drag = True
            self.actions.append(("drag", press[1]))

    def button(self, key, pressed, now, hwnd, point):
        self.expire(now)
        if pressed:
            if self.pending and (
                key != "middle" or self.pending[1] != hwnd or not near(point, self.pending[2])
            ):
                self.single()
            self.down[key] = (now, hwnd, point, self.pending is not None)
            self.pending = None
            return
        press = self.down.pop(key, None)
        if key == "middle" and self.drag:
            self.drag = False
            self.actions.append(("release_drag", hwnd))
        if not press or press[1] != hwnd:
            return
        if key != "middle":
            self.actions.append((key, hwnd))
        elif near(point, press[2]):
            if press[3]:
                self.actions.append(("close", hwnd))
            else:
                self.pending = (now, hwnd, point)


# Fixed-width Win32 fields, with pointer-sized dwExtraInfo on both architectures.
DWORD = ct.c_uint32
LONG32 = ct.c_int32
PTR = ct.c_size_t


class Message(w.MSG):
    # Reserve the Win32 MSG trailing private field also on 32-bit Python.
    _fields_ = (("private", DWORD),)


class Point(ct.Structure):
    _fields_ = [("x", LONG32), ("y", LONG32)]


class MouseHook(ct.Structure):
    _fields_ = [("pt", Point), ("data", DWORD), ("flags", DWORD), ("time", DWORD), ("extra", PTR)]


class MouseInput(ct.Structure):
    _fields_ = [
        ("dx", LONG32),
        ("dy", LONG32),
        ("data", DWORD),
        ("flags", DWORD),
        ("time", DWORD),
        ("extra", PTR),
    ]


class KeyInput(ct.Structure):
    _fields_ = [
        ("vk", ct.c_uint16),
        ("scan", ct.c_uint16),
        ("flags", DWORD),
        ("time", DWORD),
        ("extra", PTR),
    ]


class Payload(ct.Union):
    _fields_ = [("mouse", MouseInput), ("key", KeyInput)]


class Input(ct.Structure):
    _fields_ = [("kind", DWORD), ("data", Payload)]


def packets(action):
    if action in KEYS:
        keys = KEYS[action]
        for up, sequence in ((0, keys), (2, reversed(keys))):
            for vk in sequence:
                extended = int(vk in (0x25, 0x27, 0x5B))
                yield Input(1, Payload(key=KeyInput(vk=vk, flags=up | extended)))
    elif action == "release_drag":
        yield Input(0, Payload(mouse=MouseInput(flags=0x40)))
    else:
        data = {"middle": 0, "drag": 0, "back": 1, "forward": 2}[action]
        down, up = (0x80, 0x100) if data else (0x20, 0x40)
        yield Input(0, Payload(mouse=MouseInput(data=data, flags=down, extra=EXTRA_TAG)))
        if action != "drag":
            yield Input(0, Payload(mouse=MouseInput(data=data, flags=up, extra=EXTRA_TAG)))


def bind(dll, name, result, *args):
    func = getattr(dll, name)
    func.restype, func.argtypes = result, args
    return func


class Buttons:
    def __init__(self, log, stop):
        self.log = log
        self.state = Gestures()
        # Never write to a console from the hook. The background worker has no trace.
        self.trace = deque(maxlen=32) if sys.stdout and sys.stdout.isatty() else None
        self.trace_starts = {}
        self.stop = stop
        self.ready = threading.Event()
        self.closing = False
        self.dragging = False
        self.thread = threading.Thread(target=self.run, name="MouseButtons", daemon=True)
        user = ct.WinDLL("user32", use_last_error=True)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        handle = w.HANDLE
        proc = ct.WINFUNCTYPE(ct.c_ssize_t, ct.c_int, PTR, ct.c_ssize_t)
        self.callback = proc(self.hook)
        self.install = bind(user, "SetWindowsHookExW", handle, ct.c_int, proc, handle, DWORD)
        self.remove = bind(user, "UnhookWindowsHookEx", w.BOOL, handle)
        self.forward = bind(
            user, "CallNextHookEx", ct.c_ssize_t, handle, ct.c_int, PTR, ct.c_ssize_t
        )
        self.peek = bind(
            user, "PeekMessageW", w.BOOL, ct.POINTER(w.MSG), handle, DWORD, DWORD, DWORD
        )
        self.wait = bind(
            user,
            "MsgWaitForMultipleObjectsEx",
            DWORD,
            DWORD,
            ct.POINTER(handle),
            DWORD,
            DWORD,
            DWORD,
        )
        self.send = bind(user, "SendInput", DWORD, DWORD, ct.POINTER(Input), ct.c_int)
        self.foreground = bind(user, "GetForegroundWindow", handle)
        self.key_state = bind(user, "GetAsyncKeyState", ct.c_short, ct.c_int)
        self.window_at = bind(user, "WindowFromPoint", handle, Point)
        self.ancestor = bind(user, "GetAncestor", handle, handle, DWORD)
        self.position = bind(user, "GetCursorPos", w.BOOL, ct.POINTER(Point))
        self.module = bind(kernel, "GetModuleHandleW", handle, w.LPCWSTR)(None)
        self.clock = bind(kernel, "GetTickCount64", ct.c_uint64)
        self.signal = bind(kernel, "SetEvent", w.BOOL, handle)
        self.release = bind(kernel, "CloseHandle", w.BOOL, handle)
        self.create_event = bind(kernel, "CreateEventW", handle, handle, w.BOOL, w.BOOL, w.LPCWSTR)
        self.cancel = self.create_event(None, False, False, None)
        if not self.cancel:
            raise ct.WinError(ct.get_last_error())

    def modified(self):
        return any(self.key_state(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C))

    def hook(self, code, msg, address):
        try:
            if code == 0 and not self.closing and self.consume(msg, address):
                return 1
        except Exception:  # noqa: BLE001 - a ctypes callback must return a valid LRESULT
            self.state.reset()  # fail open
        return self.forward(None, code, msg, address)

    def consume(self, msg, address):
        state = self.state
        if msg == 0x200:  # No work on ordinary motion.
            if not state.pending and not state.down.get("middle"):
                return False
        elif msg not in (0x207, 0x208, 0x20B, 0x20C):
            if msg in (0x201, 0x204, 0x20A, 0x20E):
                state.pending = None
            return False
        event = MouseHook.from_address(address)
        injected = event.flags & 1
        if injected:
            # Drivers can forward XBUTTON events as injected input. Only handle
            # side buttons, excluding our own replay and lower-integrity senders.
            if msg not in (0x20B, 0x20C) or event.extra == EXTRA_TAG:
                return False
            if event.flags & 2:
                if self.trace is not None and msg == 0x20B:
                    self.trace.append("模拟侧键来自较低权限的进程，已放行。")
                return False
        point = (event.pt.x, event.pt.y)
        if msg == 0x200:
            state.move(point)
            return False
        key = "middle" if msg in (0x207, 0x208) else {1: "back", 2: "forward"}.get(event.data >> 16)
        pressed = msg in (0x207, 0x20B)
        if not key or (not pressed and key not in state.down):
            return False
        now = self.clock()
        age = (now - event.time) & 0xFFFFFFFF
        if 500 < age < 0x80000000:
            state.reset()
            state.actions.append(("release_drag", None))
            return False
        when = now - age if age <= 500 else now
        if pressed and key in state.down:
            old = state.down[key]
            # A completed hold has no pending timer. A fresh physical side DOWN
            # starts a new gesture even if the old UP was lost in a desktop change.
            if key == "middle" or (old and when - old[0] < HOLD_MS[key] + 500):
                return True
            del state.down[key]
        if pressed and self.modified():
            state.pending = None
            if self.trace is not None and key in SIDES:
                self.trace.append(f"{SIDES[key]}侧键按下时有修饰键，已放行。")
            return False
        if self.trace is not None and key in SIDES:
            source = "模拟" if injected else "原生"
            if pressed:
                self.trace_starts[key] = when
                detail = "按下"
            else:
                elapsed = when - self.trace_starts.pop(key, when)
                detail = f"松开 · 收到的按压时长 {elapsed} ms"
            self.trace.append(f"{SIDES[key]}侧键（{source}）{detail}")
        state.button(key, pressed, when, self.foreground(), point)
        return True

    def dispatch(self, action, hwnd):
        if action == "release_drag":
            if not self.dragging:
                return
            self.dragging = False
        elif action in DESKTOP:
            # A virtual desktop belongs to the session, not the focused window.
            if self.modified():
                if self.trace is not None:
                    self.log(f"{DESKTOP[action]} 未发送，检测到其他修饰键。")
                return
        elif not hwnd or self.foreground() != hwnd or self.modified():
            return
        if action == "close":
            pt = Point()
            if not self.position(ct.byref(pt)) or self.ancestor(self.window_at(pt), 2) != hwnd:
                return
        items = list(packets(action))
        batch = (Input * len(items))(*items)
        sent = self.send(len(items), batch, ct.sizeof(Input))
        if self.trace is not None and action in DESKTOP:
            self.log(
                f"侧键长按 · {DESKTOP[action]} · Windows 接收 {sent}/{len(items)} 个按键事件。"
            )
        if action == "drag":
            self.dragging = bool(sent)
        if sent != len(items):
            if sent:
                # Finish only releases for keys/buttons that actually went down.
                count = min(sent, len(items) - sent)
                releases = (Input * count)(*items[-count:])
                self.send(count, releases, ct.sizeof(Input))
            self.log("Windows 未完整发送按键，请检查前台程序权限。")

    def run(self):
        hook = marker = None
        try:
            hook = self.install(14, self.callback, self.module, 0)  # WH_MOUSE_LL
            if not hook:
                raise ct.WinError(ct.get_last_error())
            # Separate from the process stop event. Status follows the hook thread.
            marker = self.create_event(None, True, False, READY_NAME)
            self.ready.set()
            self.log("鼠标增强已启用。Windows 1.7.6 · 中键双击关闭，长按任务视图。")
            handles = (w.HANDLE * 2)(self.stop, self.cancel)
            msg = Message()
            while not self.closing:
                deadline = self.state.deadline()
                wait_ms = 0xFFFFFFFF if deadline is None else max(0, deadline - self.clock())
                # Stop, reset, actual input or a pending gesture. No idle polling.
                reason = self.wait(2, handles, wait_ms, 0x04FF, 4)
                if reason == 0 or self.closing:
                    break
                if reason == 1:
                    self.state.reset()
                    self.dispatch("release_drag", None)
                    continue
                if reason not in (2, 258):
                    raise ct.WinError(ct.get_last_error())
                while self.peek(ct.byref(msg), None, 0, 0, 1):
                    if msg.message == 0x12:  # WM_QUIT
                        return
                self.state.expire(self.clock())
                while self.trace:
                    self.log(self.trace.popleft())
                while self.state.actions and not self.closing:
                    self.dispatch(*self.state.actions.popleft())
        except (OSError, ct.ArgumentError, ValueError) as exc:
            self.log(f"鼠标增强不可用，键鼠联动继续运行。{exc}")
        finally:
            if marker:
                self.release(marker)
            if hook:
                self.remove(hook)
            self.ready.set()
            self.dispatch("release_drag", None)

    def reset(self):
        self.signal(self.cancel)

    def close(self):
        self.closing = True
        self.reset()
        self.thread.join()
        self.release(self.cancel)


@contextmanager
def running(log, stop):
    buttons = Buttons(log, stop)
    try:
        buttons.thread.start()
    except RuntimeError:
        buttons.release(buttons.cancel)
        raise
    try:
        buttons.ready.wait(3)
        yield buttons
    finally:
        buttons.close()
