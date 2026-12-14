"""K855 on channel 1. Simulate HID++ frames, never open a physical device."""
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

import native as n
from macos.test_reconnect import Keyboard, notice


class WindowsKeyboard(Keyboard):
    def __init__(self, step=None, event=None, host=0, enabled=False):
        super().__init__(step, event, enabled, host)
        self.reporting = {0xD2: enabled}

    def write(self, frame):
        cid = frame[5]
        self.enabled = self.reporting.get(cid, False)
        super().write(frame)
        if frame[2] == 8:
            self.reporting[cid] = self.enabled


class WindowsReconnect(unittest.TestCase):
    def run_session(self, k, preview=False):
        buttons = Mock()
        entry = dict(path="mock", out_len=20)
        sent, ready = [], []

        def log(text):
            if text.startswith("READY"):
                ready.append(len(k.writes))

        def move(dest, preview):
            sent.append((dest, preview, len(k.writes)))

        with (patch.object(n, "LOCAL", 1), patch.object(n, "MAC", False),
              patch.object(n, "interfaces", return_value=[entry]),
              patch.object(n.mx, "Device", return_value=k),
              patch.object(n, "windows_keyboard_ready", return_value=nullcontext()),
              patch.object(n, "move_mouse", side_effect=move),
              patch.object(n, "say", side_effect=log)):
            try:
                result = n.session(preview, lambda: 0, 5, buttons)
            except OSError as exc:
                if str(exc) != "disconnected":
                    raise
                result = None
        self.assertTrue(k.closed)
        self.assertEqual(buttons.reset.call_count, int(result in (2, 3)))
        return result, sent, ready

    def test_mac_press_during_each_setup_request(self):
        for step in range(1, 7):
            with self.subTest(step=step):
                k = WindowsKeyboard(step, notice(2))
                self.assertEqual(self.run_session(k), (2, [(2, False, max(3, step))], []))
                self.assertFalse(k.reporting[0xD2])

    def test_notification_without_final_reply(self):
        k = WindowsKeyboard(6, notice(2))
        write = k.write
        def disconnect(frame):
            write(frame)
            if len(k.writes) == 6:
                k.inbox.pop()
        k.write = disconnect
        self.assertEqual(self.run_session(k), (2, [(2, False, 6)], []))

    def test_only_channel_two_configured_and_restored(self):
        k = WindowsKeyboard()
        self.assertEqual(self.run_session(k), (None, [], [6]))
        self.assertEqual([f[5] for f in k.writes if f[2] == 8], [0xD2] * 4)
        self.assertEqual(k.reporting, {0xD2: False})

    def test_preserve_preexisting_reporting(self):
        k = WindowsKeyboard(enabled=True)
        self.assertEqual(self.run_session(k), (None, [], [4]))
        self.assertEqual(len(k.writes), 4)
        self.assertTrue(k.reporting[0xD2])

    def test_preview_and_change_host_notifications(self):
        event = bytes.fromhex("11 ff 09 00 00 01 00").ljust(20, b"\0")
        self.assertEqual(self.run_session(WindowsKeyboard(2, event), True),
                         (2, [(2, True, 2)], []))

    def test_phone_local_release_and_unrelated_reports_never_send(self):
        self.assertEqual(self.run_session(WindowsKeyboard(5, notice(3))), (3, [], []))
        for event in (notice(1), notice(2, 7), notice(2)[:6].ljust(20, b"\0"), b""):
            self.assertEqual(self.run_session(WindowsKeyboard(4, event)), (None, [], [6]))

    def test_wrong_host_not_allowed(self):
        k = WindowsKeyboard(1, notice(2), host=1)
        with self.assertRaisesRegex(OSError, "频道 1"):
            self.run_session(k)
        self.assertEqual(len(k.writes), 2)
        self.assertTrue(k.closed)

    def test_stop_during_setup_wins_over_switch(self):
        k = WindowsKeyboard(6, notice(2))
        with patch.object(n, "pause", side_effect=n.StopRequested), self.assertRaises(n.StopRequested):
            self.run_session(k)
        self.assertFalse(k.reporting[0xD2])
        self.assertTrue(k.closed)


if __name__ == "__main__":
    unittest.main()
