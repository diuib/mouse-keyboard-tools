"""Offline tests. Run with PYTHONPATH=. python3 macos/test_reconnect.py."""

from collections import deque
import unittest
from unittest.mock import patch

from macos import native as n


def notice(channel, index=8):
    return bytes([17, 255, index, 0x20, 0, 0xD0 + channel, 1]).ljust(20, b"\0")


class Keyboard:
    def __init__(self, step, event, enabled=False, host=1):
        self.step, self.event = step, event
        self.enabled, self.host = enabled, host
        self.inbox, self.writes = deque(), []
        self.closed = False

    def write(self, frame):
        self.writes.append(frame)
        if len(self.writes) == self.step:
            self.inbox.append(self.event)
        feature, fn = frame[2], frame[3] >> 4
        if feature == 0:
            data = bytes([8 if frame[4:6] == b"\x1b\x04" else 9])
        elif feature == 9:
            data = bytes([3, self.host])
        else:
            if fn == 3:
                self.enabled = bool(frame[9] & 1)
            data = bytes([0, frame[5], 0, 0, 0, int(self.enabled)])
        self.inbox.append((frame[:4] + data).ljust(20, b"\0"))

    def read(self, timeout_ms):
        if not self.inbox:
            raise OSError("disconnected")
        return self.inbox.popleft()

    def close(self):
        self.closed = True


class Reconnect(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.ready = []

    def run_session(self, k, preview=False):
        entry = dict(path=b"mock", out_len=20)
        def log(text):
            if text.startswith("READY"):
                self.ready.append(len(k.writes))
        def move(dest, preview):
            self.sent.append((dest, preview, len(k.writes)))
        with (patch.object(n, "interfaces", return_value=[entry]),
              patch.object(n.mx, "Device", return_value=k),
              patch.object(n, "move_mouse", side_effect=move),
              patch.object(n, "say", side_effect=log)):
            return n.session(preview, lambda: 0, 5)

    def test_each_setup_reply_can_contain_a_switch(self):
        for step in range(1, 7):
            with self.subTest(step=step):
                self.sent.clear()
                k = Keyboard(step, notice(1))
                self.assertEqual(self.run_session(k), 1)
                self.assertEqual(self.sent, [(1, False, max(3, step))])
                self.assertFalse(self.ready)
                self.assertTrue(k.closed)
                self.assertFalse(k.enabled)

    def test_host_notification_and_preview(self):
        host = bytes.fromhex("11 ff 09 00 01 00 00").ljust(20, b"\0")
        self.assertEqual(self.run_session(Keyboard(2, host), True), 1)
        self.assertEqual(self.sent, [(1, True, 2)])

    def test_only_key_one_is_configured_and_restored(self):
        k = Keyboard(None, None)
        with self.assertRaises(OSError):
            self.run_session(k)
        self.assertEqual(self.ready, [6])
        self.assertEqual([f[5] for f in k.writes if f[2] == 8], [0xD1] * 4)
        self.assertFalse(k.enabled)
        self.assertFalse(self.sent)

    def test_preexisting_reporting_stays_enabled(self):
        k = Keyboard(None, None, enabled=True)
        with self.assertRaises(OSError):
            self.run_session(k)
        self.assertEqual(self.ready, [4])
        self.assertEqual(len(k.writes), 4)
        self.assertTrue(k.enabled)

    def test_phone_local_release_unknown_and_wrong_host_never_move(self):
        self.assertEqual(self.run_session(Keyboard(5, notice(3))), 3)
        for event in [notice(2), notice(1, 7), notice(1)[:6].ljust(20, b"\0"), b""]:
            with self.assertRaises(OSError):
                self.run_session(Keyboard(4, event))
        with self.assertRaises(OSError):
            self.run_session(Keyboard(1, notice(1), host=0))
        self.assertFalse(self.sent)


if __name__ == "__main__":
    unittest.main()
