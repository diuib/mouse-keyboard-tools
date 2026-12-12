"""Offline protocol checks. No physical devices are opened."""

import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

import mxswitch
import native


def press(key):
    return bytes((0x11, 0xFF, 8, 0x20, 0, 0xD0 + key, 1)).ljust(20, b"\0")


class NotificationTest(unittest.TestCase):
    def test_mouse_name(self):
        self.assertEqual(mxswitch.product_name("", 0xB01B), "M585/M590")
        self.assertEqual(mxswitch.product_name("", 0xB372), "")
        self.assertEqual(mxswitch.product_name("custom", 0xB01B), "custom")

    def test_irrelevant_packets(self):
        for frame in (
            b"",
            press(1)[:6],
            press(4),
            bytes.fromhex("11 ff 08 20 00 d1 00"),
            bytes.fromhex("11 ff 09 08 03 01 00"),
            bytes.fromhex("11 ff 08 30 00 d1 01"),
        ):
            self.assertIsNone(native.target(frame, 8, 9, 2))

    def test_switches(self):
        for source in (1, 2):
            for dest in (1, 2, 3):
                for preview in (True, False):
                    with self.subTest(source=source, dest=dest, preview=preview):
                        self.check_switch(source, dest, preview)

    def check_switch(self, source, dest, preview):
        mouse = (object(), 255, 17, 9)
        dev = Mock()
        dev.read.side_effect = [press(dest), OSError("gone")]

        def connected(pid):
            self.assertEqual(pid, native.M590)
            return nullcontext((mouse, (2, source - 1)))

        with (
            patch.object(native, "LOCAL", source),
            patch.object(native, "connected", connected),
            patch.object(native, "say"),
            patch.object(mxswitch, "set_host") as send,
        ):

            def run():
                return native.watch(dev, 9, 8, preview, lambda: 0, 5, [0])

            if source == dest:
                self.assertRaises(OSError, run)
            else:
                self.assertEqual(run(), dest)
            if dest == 3 - source and not preview:
                send.assert_called_once_with(*mouse, dest - 1)
            else:
                send.assert_not_called()

    def test_disconnect_does_not_switch(self):
        dev = Mock()
        dev.read.side_effect = OSError("gone")
        with patch.object(native, "move_mouse") as move:
            self.assertRaises(
                OSError, native.watch, dev, 9, 8, False, lambda: 0, 5, [0]
            )
            move.assert_not_called()

    def test_no_queries_while_idle(self):
        for period in (0.8, 5.0):
            clock = [0.0]
            writes = []
            dev = Mock()

            def read(ms):
                clock[0] += ms / 1000
                if clock[0] >= 60:
                    raise OSError("end")
                return b""

            def idle():
                return 0 if 20 <= clock[0] < 40 else 100

            dev.read.side_effect = read
            dev.write.side_effect = lambda _: writes.append(clock[0])
            with patch.object(native.time, "monotonic", lambda: clock[0]):
                self.assertRaises(
                    OSError, native.watch, dev, 9, 8, False, idle, period, [0]
                )
            self.assertTrue(writes)
            self.assertTrue(all(20 <= v < 40 for v in writes))
            self.assertTrue(
                all(b - a >= period - 1e-6 for a, b in zip(writes, writes[1:]))
            )


if __name__ == "__main__":
    unittest.main()
