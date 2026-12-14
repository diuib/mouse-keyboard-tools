"""Exercise Windows HID++ requests on a simulated Bluetooth M590."""

import unittest
from contextlib import ExitStack
from unittest.mock import patch

import native as n


class Mouse:
    def __init__(self, index=9, channel=0, fail_write=False):
        self.index, self.channel = index, channel
        self.fail_write = fail_write
        self.calls = []
        self.closed = False

    def write(self, frame):
        feature, fn = frame[2], frame[3] >> 4
        if feature == 0 and frame[4:6] == b"\x18\x14":
            self.calls.append("resolve")
            data = bytes([self.index])
        elif feature != self.index:
            self.calls.append("stale")
            raise OSError("stale feature")
        elif fn == 0:
            self.calls.append("channel")
            data = bytes([2, self.channel])
        elif fn == 1 and frame[4] == 1:
            self.calls.append("switch")
            if self.fail_write:
                raise OSError("write timed out")
            return
        else:
            raise AssertionError(frame)
        self.reply = (frame[:4] + data).ljust(len(frame), b"\0")

    def read(self, timeout_ms):
        return self.reply

    def close(self):
        self.closed = True


class MouseSwitch(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.info = dict(path="mouse", product_id=n.M590, out_len=20, in_len=20)
        self.devices = [self.info, dict(path="keyboard", product_id=n.K855)]
        self.cache = n.MouseCache()
        self.cache.changed()
        stack.enter_context(patch.multiple(n, MAC=False, LOCAL=1, mouse_cache=self.cache))
        self.scan = stack.enter_context(patch.object(n.mx, "enumerate_interfaces", return_value=self.devices))
        self.open = stack.enter_context(patch.object(n.mx, "Device"))
        self.pause = stack.enter_context(patch.object(n, "pause"))
        self.log = stack.enter_context(patch.object(n, "say"))

    def prime(self):
        mouse = self.open.return_value = Mouse()
        n.interfaces(n.K855)
        self.open.assert_not_called()
        self.assertTrue(n.move_mouse(2))
        self.assertEqual(mouse.calls, ["resolve", "channel", "switch"])
        self.assertTrue(mouse.closed)
        self.assertIn("完整查询", self.log.call_args.args[0])
        self.scan.assert_called_once_with()
        self.scan.reset_mock()
        self.open.reset_mock()

    def test_repeat_reuses_scan_and_feature_but_reads_channel(self):
        self.prime()
        self.cache.changed()
        n.interfaces(n.K855)
        mouse = self.open.return_value = Mouse()
        self.assertTrue(n.move_mouse(2))
        self.scan.assert_called_once_with()
        self.assertEqual(mouse.calls, ["channel", "switch"])
        self.assertTrue(mouse.closed)
        self.assertIn("复用接口", self.log.call_args.args[0])
        self.assertIn("毫秒", self.log.call_args.args[0])

    def test_no_notifications_requires_fresh_scan(self):
        self.prime()
        self.cache.generation = None
        n.interfaces(n.K855)
        mouse = self.open.return_value = Mouse(channel=1)
        self.assertFalse(n.move_mouse(2))
        self.assertEqual(self.scan.call_count, 2)
        self.assertEqual(mouse.calls, ["channel"])
        self.assertTrue(mouse.closed)

    def test_new_mouse_during_scan_invalidates_snapshot_and_blocks_ambiguity(self):
        self.prime()
        def raced():
            self.cache.changed()
            return list(self.devices)
        self.scan.side_effect = raced
        n.interfaces(n.K855)
        self.scan.side_effect = None
        self.devices.append(dict(self.info, path="second"))
        with self.assertRaisesRegex(OSError, "多台"):
            n.move_mouse(2)
        self.open.assert_not_called()

    def test_changed_path_uses_full_detection(self):
        self.prime()
        n.interfaces(n.K855)
        self.devices[0] = dict(self.info, path="replacement")
        self.cache.changed()
        mouse = self.open.return_value = Mouse(index=12)
        self.assertTrue(n.move_mouse(2))
        self.open.assert_called_once_with(self.devices[0])
        self.assertEqual(mouse.calls, ["resolve", "channel", "switch"])

    def test_stale_feature_relearned_before_switch(self):
        self.prime()
        stale, fresh, repeat = [Mouse(index=12) for _ in range(3)]
        self.open.side_effect = [stale, fresh, repeat]
        self.assertTrue(n.move_mouse(2))
        self.assertTrue(n.move_mouse(2))
        self.assertEqual(stale.calls, ["stale"])
        self.assertEqual(fresh.calls, ["resolve", "channel", "switch"])
        self.assertEqual(repeat.calls, ["channel", "switch"])
        self.assertTrue(all(m.closed for m in (stale, fresh, repeat)))

    def test_failed_open_rediscovered_without_extra_delay(self):
        self.prime()
        fresh = Mouse()
        self.open.side_effect = [OSError("disconnected"), fresh]
        self.assertTrue(n.move_mouse(2))
        self.assertEqual(fresh.calls, ["resolve", "channel", "switch"])
        self.assertTrue(fresh.closed)
        self.assertTrue(all(not c.args for c in self.pause.call_args_list))

    def test_failed_write_never_retried(self):
        self.prime()
        mouse = self.open.return_value = Mouse(fail_write=True)
        with self.assertRaisesRegex(OSError, "write timed out"):
            n.move_mouse(2)
        self.assertEqual(mouse.calls, ["channel", "switch"])
        self.assertTrue(mouse.closed)

    def test_preview_stop_phone_and_local_never_switch(self):
        self.prime()
        self.assertFalse(n.move_mouse(3))
        self.assertFalse(n.move_mouse(1))
        self.open.assert_not_called()
        preview, stopped = Mouse(), Mouse()
        self.open.side_effect = [preview, stopped]
        self.assertFalse(n.move_mouse(2, preview=True))
        self.pause.side_effect = n.StopRequested
        with self.assertRaises(n.StopRequested):
            n.move_mouse(2)
        for mouse in (preview, stopped):
            self.assertEqual(mouse.calls, ["channel"])
            self.assertTrue(mouse.closed)
