"""No real mouse, keyboard or window receives events from these tests."""

import ctypes as ct
import unittest
from collections import deque
from contextlib import nullcontext
from unittest.mock import Mock, patch

import mouse_buttons as mb
import native


class GesturesTest(unittest.TestCase):
    def setUp(self):
        self.g = mb.Gestures()

    def press(self, start, end, key="middle", window=10, point=(200, 100)):
        self.g.button(key, True, start, window, point)
        self.g.button(key, False, end, window, point)

    def results(self):
        if self.g.deadline() is not None:
            self.g.expire(self.g.deadline())
        return [command for command, _ in self.g.actions]

    def test_single_delayed_native(self):
        self.press(0, 45)
        self.assertEqual(self.g.deadline(), 345)
        self.g.expire(344)
        self.assertFalse(self.g.actions)
        self.g.expire(345)
        self.assertEqual(self.results(), ["middle"])
        self.assertIsNone(self.g.deadline())

    def test_double_only_after_second_release(self):
        self.press(0, 32)
        self.g.button("middle", True, 300, 10, (201, 100))
        self.g.expire(390)
        self.assertFalse(self.g.actions)
        self.g.button("middle", False, 450, 10, (201, 101))
        self.assertEqual(self.results(), ["close"])

    def test_two_singles(self):
        self.press(0, 50)
        self.press(350, 425)
        self.assertEqual(self.results(), ["middle", "middle"])

    def test_different_windows(self):
        self.press(0, 50)
        self.press(95, 140, window=11)
        self.assertNotIn("close", self.results())

    def test_different_positions(self):
        self.press(0, 50)
        self.press(80, 125, point=(280, 100))
        self.assertNotIn("close", self.results())

    def test_middle_click_just_below_hold_threshold(self):
        self.press(0, 199)
        self.assertEqual(self.g.deadline(), 499)
        self.assertEqual(self.results(), ["middle"])

    def test_second_is_hold(self):
        self.press(0, 60)
        self.press(100, 300)
        self.assertEqual(self.results(), ["overview"])

    def test_drag_does_not_close(self):
        self.press(0, 30)
        self.g.button("middle", True, 100, 10, (200, 100))
        self.g.move((207, 100))
        self.g.button("middle", False, 600, 10, (200, 100))
        self.assertEqual(list(self.g.actions), [("drag", 10), ("release_drag", 10)])

    def test_holds_fire_once_before_release(self):
        for key, delay, action in [
            ("middle", 200, "overview"), ("back", 200, "previous"), ("forward", 200, "next")
        ]:
            with self.subTest(key=key):
                self.g.reset()
                self.g.button(key, True, 0, 10, (0, 0))
                self.assertEqual(self.g.deadline(), delay)
                self.g.expire(delay - 1)
                self.assertFalse(self.g.actions)
                self.g.expire(delay)
                self.assertEqual(list(self.g.actions), [(action, 10)])
                self.g.expire(3000)
                self.g.button(key, False, 4000, 10, (0, 0))
                self.assertEqual(self.results(), [action])
                self.assertIsNone(self.g.deadline())

    def test_short_sides(self):
        self.press(0, 199, "back")
        self.press(300, 499, "forward")
        self.assertEqual(self.results(), ["back", "forward"])

    def test_two_double_clicks(self):
        for t in (0, 100, 210, 305):
            self.press(t, t + 40)
        self.assertEqual(self.results(), ["close", "close"])

    def test_reset_on_switch(self):
        self.press(0, 30)
        self.g.reset()
        self.press(90, 120)
        self.assertEqual(self.results(), ["middle"])
        self.g.button("back", True, 1000, 10, (0, 0))
        self.g.reset()
        self.assertFalse(self.results())

    def test_no_expired_action_after_sleep(self):
        self.g.button("back", True, 150, 10, (1, 1))
        self.g.expire(60000)
        self.assertFalse(self.g.actions)
        self.press(61000, 61050)
        self.g.expire(70000)
        self.assertFalse(self.g.actions)


class WindowsTest(unittest.TestCase):
    def setUp(self):
        self.dll = dll = Mock()
        dll.GetForegroundWindow.return_value = dll.GetAncestor.return_value = 12
        dll.GetAsyncKeyState.return_value = 0
        dll.GetCursorPos.return_value = 1
        dll.CallNextHookEx.return_value = 0
        dll.CreateEventW.return_value = 22
        dll.SendInput.side_effect = lambda n, buf, size: n
        self.log = []
        with (
            patch.object(ct, "WinDLL", return_value=dll, create=True),
            patch.object(ct, "WINFUNCTYPE", ct.CFUNCTYPE, create=True),
        ):
            self.b = mb.Buttons(self.log.append, 21)

    def hook(self, t, msg, data=0, flags=0, x=20, extra=0):
        self.dll.GetTickCount64.return_value = t
        packet = mb.MouseHook(mb.Point(x, 15), data << 16, flags, t, extra)
        return self.b.callback(0, msg, ct.addressof(packet))

    def test_passthrough(self):
        for msg in (0x200, 0x201, 0x202, 0x204, 0x205, 0x20A, 0x20E, 0x208):
            self.assertEqual(self.hook(0, msg), 0)
        self.assertEqual(self.hook(1, 0x207, flags=1), 0)
        self.assertEqual(self.hook(2, 0x20B, 1, 1, extra=mb.EXTRA_TAG), 0)
        self.dll.GetAsyncKeyState.return_value = -32768
        self.assertEqual(self.hook(3, 0x207), 0)
        self.assertFalse(self.b.state.down)
        self.assertFalse(self.b.state.actions)

    def test_injected_side_hold_in_both_directions(self):
        self.b.trace = deque()
        for side, arrow in ((1, 37), (2, 39)):
            self.assertEqual(self.hook(100, 0x20B, side, 1), 1)
            self.fire(299)
            self.dll.SendInput.assert_not_called()
            self.fire(300)
            self.dll.SendInput.assert_called_once()
            self.assertEqual(self.hook(1100, 0x20C, side, 1), 1)
            self.fire(1100)
            self.dll.SendInput.assert_called_once()
            batch = self.dll.SendInput.call_args.args[1]
            self.assertEqual([p.data.key.vk for p in batch], [91, 17, arrow, arrow, 17, 91])
            self.assertIn("1000 ms", self.b.trace[-1])
            self.dll.SendInput.reset_mock()

    def test_injected_short_click_replayed_once(self):
        self.b.trace = deque()
        for side, duration in ((1, 0), (2, 20), (1, 199), (2, 199)):
            self.assertEqual(self.hook(100, 0x20B, side, 1), 1)
            self.assertEqual(self.hook(100 + duration, 0x20C, side, 1), 1)
            self.fire(100 + duration)
            self.assertIn(f"{duration} ms", self.b.trace[-1])
            batch = self.dll.SendInput.call_args.args[1]
            self.assertEqual(len(batch), 2)
            for msg, item in zip((0x20B, 0x20C), batch):
                mouse = item.data.mouse
                self.assertEqual((mouse.data, mouse.extra), (side, mb.EXTRA_TAG))
                self.assertEqual(self.hook(100 + duration, msg, side, 1, extra=mouse.extra), 0)
            self.fire(700)
            self.dll.SendInput.assert_called_once()
            self.dll.SendInput.reset_mock()

    def test_injected_middle_and_lower_integrity_input_are_ignored(self):
        for msg, side, flags in ((0x207, 0, 1), (0x20B, 1, 3)):
            for start in (100, 200):
                self.assertEqual(self.hook(start, msg, side, flags), 0)
                self.assertEqual(self.hook(start + 20, msg + 1, side, flags), 0)
        self.fire(900)
        self.dll.SendInput.assert_not_called()

    def test_hold_without_motion(self):
        for button in (1, 2):
            self.assertEqual(self.hook(20, 0x20B, button), 1)
            self.assertEqual(self.hook(220, 0x20C, button), 1)
        self.assertEqual(list(self.b.state.actions), [("previous", 12), ("next", 12)])

    def test_click_at_uptime_wrap(self):
        for t, msg in [(0, 0x207), (40, 0x208), (170, 0x207), (240, 0x208)]:
            self.assertEqual(self.hook(2**32 - 80 + t, msg), 1)
        self.assertEqual(list(self.b.state.actions), [("close", 12)])

    def test_no_close_over_other_window_or_with_shift(self):
        self.dll.GetAncestor.return_value = 13
        self.b.dispatch("close", 12)
        self.dll.GetAncestor.return_value = 12
        self.dll.GetAsyncKeyState.return_value = -32768
        self.b.dispatch("close", 12)
        self.dll.GetAsyncKeyState.return_value = 0
        self.b.dispatch("close", 11)
        self.dll.SendInput.assert_not_called()

    def fire(self, t):
        self.b.state.expire(t)
        while self.b.state.actions:
            self.b.dispatch(*self.b.state.actions.popleft())

    def test_desktop_switches_across_empty_and_changing_foregrounds(self):
        for step, (side, start, end) in enumerate(
            [(2, 12, 12), (1, None, None), (2, None, 15), (1, 15, 18), (2, 18, None), (1, 12, 12)]
        ):
            now = step * 900
            self.dll.GetForegroundWindow.return_value = start
            self.hook(now, 0x20B, side)
            self.dll.GetForegroundWindow.return_value = end
            self.fire(now + 200)
            self.hook(now + 520, 0x20C, side)
            self.fire(now + 530)
            self.assertEqual(self.dll.SendInput.call_count, step + 1)
            _, buf, _ = self.dll.SendInput.call_args.args
            arrow = 37 if side == 1 else 39
            self.assertEqual([p.data.key.vk for p in buf], [91, 17, arrow, arrow, 17, 91])
            self.assertEqual([p.data.key.flags for p in buf], [1, 0, 1, 3, 2, 3])

    def test_lost_release_does_not_swallow_next_hold(self):
        for side in (1, 2):
            self.hook(0, 0x20B, side)
            self.fire(400)
            # First UP was lost when the desktop changed.
            self.hook(1000, 0x20B, side)
            self.fire(1400)
            self.hook(1460, 0x20C, side)
            self.fire(1460)
            self.assertEqual(self.dll.SendInput.call_count, 2)
            self.dll.SendInput.reset_mock()

    def test_duplicate_down_and_modifier_do_not_trigger_extra_desktop(self):
        self.hook(10, 0x20B, 1)
        self.hook(25, 0x20B, 1)
        self.fire(410)
        self.fire(550)
        self.assertEqual(self.dll.SendInput.call_count, 1)
        self.hook(600, 0x20C, 1)
        self.hook(700, 0x20B, 2)
        self.dll.GetAsyncKeyState.return_value = -32768
        self.fire(1100)
        self.hook(1200, 0x20C, 2)
        self.fire(1200)
        self.assertEqual(self.dll.SendInput.call_count, 1)

    def test_close_and_navigation_still_protected_on_focus_change(self):
        for name in ("close", "back", "forward", "middle"):
            self.b.dispatch(name, 13)
            self.b.dispatch(name, None)
        self.dll.SendInput.assert_not_called()

    def test_correct_balanced_input(self):
        for action, keys in {
            "previous": [91, 17, 37],
            "next": [91, 17, 39],
            "overview": [91, 9],
            "close": [17, 87],
        }.items():
            self.b.dispatch(action, 12)
            n, packets, size = self.dll.SendInput.call_args.args
            self.assertEqual(size, 40 if ct.sizeof(ct.c_void_p) == 8 else 28)
            self.assertEqual(n, len(keys) * 2)
            self.assertEqual([p.data.key.vk for p in packets], keys + keys[::-1])
            self.assertEqual(
                [p.data.key.flags & 2 for p in packets], [0] * len(keys) + [2] * len(keys)
            )
        for action, data in [("back", 1), ("forward", 2), ("middle", 0)]:
            self.b.dispatch(action, 12)
            n, packets, _ = self.dll.SendInput.call_args.args
            self.assertEqual(n, 2)
            self.assertEqual([p.data.mouse.data for p in packets], [data, data])
            self.assertEqual(
                [p.data.mouse.flags for p in packets], [128, 256] if data else [32, 64]
            )

    def test_incomplete_send_releases_modifier(self):
        self.dll.SendInput.side_effect = [1, 1]
        self.b.dispatch("close", 12)
        n, packets, _ = self.dll.SendInput.call_args.args
        self.assertEqual(n, 1)
        self.assertEqual((packets[0].data.key.vk, packets[0].data.key.flags), (17, 2))

    def test_message_loop_double_click_and_idle(self):
        waits = []
        events = iter([(0, 0x207), (40, 0x208), (120, 0x207), (160, 0x208)])

        def wait(count, handles, timeout, mask, mode):
            waits.append(timeout)
            return 2 if len(waits) <= 4 else 0

        def peek(*args):
            self.hook(*next(events))
            return 0

        self.dll.MsgWaitForMultipleObjectsEx.side_effect = wait
        self.dll.PeekMessageW.side_effect = peek
        self.b.run()
        self.assertEqual(waits, [0xFFFFFFFF, 200, 300, 200, 0xFFFFFFFF])
        self.assertEqual(self.dll.SendInput.call_count, 1)
        self.assertEqual(
            [p.data.key.vk for p in self.dll.SendInput.call_args.args[1]], [17, 87, 87, 17]
        )
        self.dll.UnhookWindowsHookEx.assert_called_once()

    def test_cancel_pending_on_removal(self):
        self.hook(10, 0x207)
        self.hook(80, 0x208)
        self.dll.MsgWaitForMultipleObjectsEx.side_effect = [1, 0]
        self.b.run()
        self.assertIsNone(self.b.state.deadline())
        self.dll.SendInput.assert_not_called()

    def test_keyboard_switch_signals_reset(self):
        for channel in (2, 3):
            buttons = Mock()
            dev = Mock()
            dev.read.return_value = bytes([17, 255, 8, 32, 0, 208 + channel, 1])
            with (
                patch.object(native, "LOCAL", 1),
                patch.object(native, "move_mouse") as move,
                patch.object(native, "say"),
            ):
                native.watch(dev, 9, 8, False, lambda: 0, 5, [0], buttons)
            buttons.reset.assert_called_once()
            self.assertEqual(move.called, channel == 2)

    def test_buttons_start_before_keyboard(self):
        self.dll.CreateEventW.return_value = 21
        self.dll.WaitForSingleObject.return_value = 258
        with (
            patch.object(native, "prepare"),
            patch.object(native, "claim"),
            patch.object(native, "idle_meter"),
            patch.object(native, "MAC", False),
            patch.object(native.mx, "kernel32", self.dll, create=True),
            patch.object(native, "windows_arrival", return_value=nullcontext()),
            patch.object(native, "interfaces", side_effect=native.StopRequested),
            patch.object(native.signal, "signal"),
            patch.object(native.sys, "argv", ["native.py", "--foreground"]),
            patch.object(native, "say"),
            patch.object(mb, "running", return_value=nullcontext(self.b)) as start,
        ):
            native.main()
            start.assert_called_once_with(native.say, 21)
            self.dll.CloseHandle.assert_called_once_with(21)


if __name__ == "__main__":
    unittest.main()
