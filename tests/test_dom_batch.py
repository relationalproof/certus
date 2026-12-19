"""Bounded construction requests share the same transaction as ordinary edits."""
import unittest
from unittest.mock import Mock

from transport import client, javascript


class BuildProtocol(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.bridge = javascript.Bridge(self.page)

    def test_reference_order_and_frame_boundaries(self):
        self.page.command.side_effect = [(None, 11, b''), (None, 13, b''), None, None]
        result = self.bridge.call(['build', [
            ['create', 'p'], ['create-text', 'a\n&'], ['append', -1, -2], ['append', 5, -1],
        ]])
        self.assertEqual(result, [11, 13])
        self.assertEqual([call.args for call in self.page.command.call_args_list], [
            ('create p',), ('create-text 3', b'a\n&'), ('append 11 13',), ('append 5 11',)])
        self.assertEqual(self.bridge.calls, 1)

    def test_reject_unbounded_and_unrelated_operations(self):
        for commands in [None, [], [['create', 'p']]*9, [[]], [['build', []]], [['lookup', 'p']],
                         [['create', 'p\ncommit']], [['create-text', 'x'*4097]],
                         [['create-text', 'x\0y']], [['append', 1, 2]], [['append', 1, -1]]]:
            with self.subTest(commands=commands), self.assertRaises(client.CertusError):
                self.bridge.call(['build', commands])
        self.page.command.assert_not_called()

    def test_only_one_attachment_per_new_child(self):
        self.page.command.return_value = (None, 7, b'')
        for invalid in [[1, -1], [True, -1], [-2, -1], [1, True], [1, -2], [1, 2]]:
            with self.subTest(args=invalid), self.assertRaises(client.CertusError):
                self.bridge.call(['build', [['create', 'p'], ['append', 2, -1], ['append', *invalid]]])

    def test_outer_call_budget_applies_to_batches(self):
        self.page.command.return_value = (None, 7, b'')
        self.bridge.calls = 127
        self.bridge.call(['build', [['create', 'p']]*8])
        with self.assertRaisesRegex(client.CertusError, 'call limit'):
            self.bridge.call(['build', [['create', 'p']]])
        self.assertEqual(self.page.command.call_count, 8)
