"""Bounded construction requests share the same transaction as ordinary edits."""
import struct
import unittest
from unittest.mock import Mock

from transport import client, javascript


class BuildProtocol(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.bridge = javascript.Bridge(self.page)

    def test_reference_order_and_frame_boundaries(self):
        self.page.command.return_value = (None, 0, struct.pack("<QQ", 11, 13))
        result = self.bridge.call(['build', [
            ['create', 'p'], ['create-text', 'a\n&'], ['append', -1, -2], ['append', 5, -1],
        ]])
        self.assertEqual(result, [11, 13])
        self.page.command.assert_called_once_with(
            'build 4 e 1 t 3 local 1 2 existing 5 1', b'pa\n&')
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
        self.page.command.return_value = (None, 0, struct.pack("<8Q", *range(1, 9)))
        self.bridge.calls = 127
        self.bridge.call(['build', [['create', 'p']]*8])
        with self.assertRaisesRegex(client.CertusError, 'call limit'):
            self.bridge.call(['build', [['create', 'p']]])
        self.assertEqual(self.page.command.call_count, 1)

    def test_truncated_reply_is_rejected(self):
        self.page.command.return_value = (None, 0, b'')
        with self.assertRaisesRegex(client.CertusError, 'construction reply'):
            self.bridge.call(['build', [['create', 'p']]])

    def test_compact_leaves_keep_local_indices_and_binary_lengths(self):
        self.page.command.return_value = (None, 0, struct.pack('<5Q', 6, 7, 8, 9, 10))
        handles = self.bridge.call(['build', [
            ['create', 'ul'], ['leaves', [['li', '雪', -1], ['li', '', None]]],
            ['append', -1, -4],
        ]])
        self.assertEqual(handles, [6, 7, 8, 9, 10])
        self.page.command.assert_called_once_with(
            'build 9 e 2 e 2 t 3 local 2 3 local 1 2 e 2 t 0 local 4 5 local 1 4',
            'ulli雪li'.encode())

    def test_leaf_groups_validate_every_record_before_sending(self):
        for leaves in [None, [], [['li', 'x', None]]*5, [['p', 'x']], [['p', 'x', -1]],
                       [['p', 'x', False]], [['a', 'x', 0]], [['p', 'x'*513, None]],
                       [['p', 'x\0', 7]], [['p\ncommit', '', 1]]]:
            with self.subTest(leaves=leaves), self.assertRaises(client.CertusError):
                self.bridge.call(['build', [['leaves', leaves]]])
        self.page.command.assert_not_called()

    def test_ordered_append_group_has_a_separate_bound(self):
        for args in [[], [1], [1, True], [1, -1], [1, '2'], [0, 1], [1, 1048577], [1]*34]:
            with self.subTest(args=args), self.assertRaises(client.CertusError):
                self.bridge.call(['append-many', *args])
        self.page.command.assert_not_called()
        self.bridge.call(['append-many', 7, 4, 2, 9])
        self.page.command.assert_called_once_with('append-many 7 4 2 9')


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class NativeGroups(unittest.TestCase):
    def setUp(self):
        from transport.session import Session
        self.session = Session(js=True)
        self.addCleanup(self.session.close)
        self.session.load('about:blank', b'<main><p>old</p></main>')
        self.page = self.session.page
        self.bridge = javascript.Bridge(self.page)
        self.page.command('begin')

    def test_combined_native_frame_and_attachment_order(self):
        refs = self.bridge.call(['build', [['leaves', [['b', 'A', None], ['i', 'B', None]]]]])
        self.bridge.call(['append-many', 1, refs[2], refs[0]])
        self.assertEqual(self.bridge.call(['text', 1]), 'oldBA')
        self.assertEqual(self.bridge.call(['parent', refs[1]]), refs[0])
        self.assertEqual(self.page.command('commit')[1], 2)

    def test_full_frame_preserves_all_64_handles_and_128_steps(self):
        labels = [f'{i}雪' for i in range(32)]
        groups = [['leaves', [['i', label, 1] for label in labels[i:i+4]]]
                  for i in range(0, 32, 4)]
        refs = self.bridge.call(['build', groups])
        self.assertEqual(len(refs), 64)
        self.assertEqual(len(set(refs)), 64)
        self.assertEqual(self.bridge.call(['text', 1]), 'old' + ''.join(labels))
        for i, label in enumerate(labels):
            element, text = refs[2*i:2*i+2]
            self.assertEqual(self.bridge.call(['parent', text]), element)
            self.assertEqual(self.bridge.call(['text', element]), label)
        self.assertEqual(self.page.command('commit')[1], 32)

    def test_rollback_on_late_invalid_attachment(self):
        with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
            self.bridge.call(['append-many', 1, 3, 1, 2])
        self.page.command('abort')
        self.page.command('begin')
        self.assertEqual(self.bridge.call(['parent', 3]), 2)
        self.assertEqual(self.bridge.call(['text', 2]), 'old')
        self.page.command('commit')
