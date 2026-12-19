"""Compare grouped moves with the existing one-child native protocol."""
import random
import unittest

from transport import client, javascript
from transport.session import Session


class Reorder(unittest.TestCase):
    HTML = (b'<main><div>0<a>A<b>B</b></a>1<i>I</i><u><em>E</em>U</u>2</div>'
            b'<p>after</p></main><footer>outside</footer>')

    def exercise(self, grouped, detached):
        with Session() as session:
            size = session.load('about:blank', self.HTML)['nodes']
            page = session.page
            page.command('begin')
            setup = javascript.Bridge(page).call
            if detached:
                setup(['remove', 1, 2])
            rows = [handle for handle, _ in setup(['children', 2])]
            self.assertEqual(len(rows), 6)
            page.command('commit')
            rng = random.Random(742)
            observations = []
            for step in range(40):
                # Include mid-list runs, suffixes, repeated handles and gaps.
                if step % 4 == 3:
                    group = rng.choices(rows, k=5)
                else:
                    start = rng.randrange(len(rows) - 1)
                    group = rows[start:rng.randint(start + 2, len(rows))]
                page.command('begin')
                call = javascript.Bridge(page).call
                if grouped:
                    call(['append-many', 2, *group])
                else:
                    for handle in group:
                        call(['append', 2, handle])
                for handle in group:
                    rows.remove(handle)
                    rows.append(handle)
                self.assertEqual([h for h, _ in call(['children', 2])], rows)
                tree = [(call(['parent', i]), call(['children', i]), call(['text', i]),
                         call(['connected', i])) for i in range(1, size + 1)]
                state, writes, _ = page.command('commit')
                self.assertEqual(writes, 0 if detached else len(group))
                observations.append((state, tree))
            return observations

    def test_sibling_runs_match_sequential_edits(self):
        for detached in (False, True):
            with self.subTest(detached=detached):
                self.assertEqual(self.exercise(True, detached), self.exercise(False, detached))

    def test_late_failure_rolls_back_nested_rotation(self):
        with Session() as session:
            session.load('about:blank', self.HTML)
            page = session.page
            page.command('begin')
            call = javascript.Bridge(page).call
            original = call(['children', 2])
            call(['append-many', 2, *[h for h, _ in original[1:4]]])
            self.assertEqual(call(['children', 2]), original[:1] + original[4:] + original[1:4])
            with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
                call(['append-many', 2, original[0][0], 1])
            page.command('abort')
            page.command('begin')
            self.assertEqual(call(['children', 2]), original)
            self.assertEqual(call(['text', 1]), '0AB1IEU2after')
            page.command('commit')

    def test_restricted_parent_cannot_take_an_existing_run(self):
        with Session() as session:
            session.load('about:blank', b'<base><b>B</b><i>I</i>')
            page = session.page
            page.command('begin')
            call = javascript.Bridge(page).call
            with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
                call(['append-many', 1, 2, 4])
            page.command('abort')

    def adopt(self, grouped):
        with Session() as session:
            original = session.load('about:blank', b'<main></main>')
            page = session.page
            page.command('begin')
            call = javascript.Bridge(page).call
            # Earlier roots, an intervening tree, a destination with children,
            # and a later tree all share the same private arena.
            refs = call(['build', [
                ['leaves', [['i', value, None] for value in '0123']],
                ['leaves', [['b', value, None] for value in '45']],
                ['leaves', [['aside', 'gap', None], ['ul', 'x', None], ['p', 'last', None]]],
            ]])
            target = refs[14]
            for group in (refs[:8:2], refs[8:12:2]):
                if grouped:
                    call(['append-many', target, *group])
                else:
                    for child in group:
                        call(['append', target, child])
            state, writes, _ = page.command('commit')
            self.assertEqual((state['nodes'], state['epoch'], writes), (1, original['epoch'], 0))
            page.command('begin')
            call = javascript.Bridge(page).call
            self.assertEqual(call(['text', target]), 'x012345')
            self.assertEqual(call(['lookup', 'i']), [])
            call(['append', 1, target])
            self.assertEqual(call(['text', 1]), 'x012345')
            self.assertEqual(call(['lookup', 'i']), refs[:8:2])
            tree = [(call(['parent', i]), call(['children', i]), call(['connected', i]),
                     call(['text', i])) for i in refs]
            self.assertFalse(call(['connected', refs[12]]))
            self.assertFalse(call(['connected', refs[16]]))
            return tree, page.command('commit')

    def test_adopt_before_later_detached_root_matches_individual_appends(self):
        self.assertEqual(self.adopt(True), self.adopt(False))

    def test_cannot_adopt_the_target_itself(self):
        with Session() as session:
            session.load('about:blank', b'<main></main>')
            page = session.page
            page.command('begin')
            call = javascript.Bridge(page).call
            a, b, target = call(['build', [['create', name] for name in ('a', 'b', 'div')]])
            with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
                call(['append-many', target, a, b, target])
            page.command('abort')
