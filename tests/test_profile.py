"""The benchmark clock and bridge counters belong only to the profiling worker."""
import unittest
from unittest.mock import patch

from transport import javascript
from transport.session import Session

PROFILE = javascript.ENGINE.with_name("certus_profile")


class Profile(unittest.TestCase):
    @unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
    def test_no_profiling_globals_in_normal_sessions(self):
        with Session(js=True) as session:
            session.load('about:blank', b'<main></main>')
            result = session.run(dict(action='evaluate', source='[typeof __cpuNs, typeof __readBridge]'))
            self.assertEqual(result['value'], ['undefined', 'undefined'])

    @unittest.skipUnless(PROFILE.is_file(), "build //js:certus_profile")
    def test_counters_include_deferred_writes_and_reset_on_read(self):
        with patch.object(javascript, 'ENGINE', PROFILE), Session(js=True) as session:
            session.load('about:blank', b'<main></main>')

            def evaluate(source):
                return session.run(dict(action='evaluate', source=source))['value']

            start = evaluate('__cpuNs()')
            evaluate("const box=document.querySelector('main'); document.createElement('i'); void 0")
            result = evaluate('__readBridge()')
            self.assertEqual(result['calls'], 2)
            self.assertGreater(result['wall'], 0)
            self.assertGreater(result['cpu'], 0)
            self.assertEqual(evaluate('__readBridge()'), {'calls': 0, 'wall': 0, 'cpu': 0})
            self.assertGreater(evaluate('__cpuNs()'), start)
