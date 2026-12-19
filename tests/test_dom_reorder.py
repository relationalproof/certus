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
