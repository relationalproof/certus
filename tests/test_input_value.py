"""Input values for hydrated controls and script-driven edits."""
import unittest

from test_javascript import evaluate, load
from transport import client, javascript
from transport.session import Session


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class InputValue(unittest.TestCase):
    def setUp(self):
        self.page = Session(js=True)
        self.addCleanup(self.page.close)
        self.page.run(load('<main><input id="q"><input id="note" value="a&amp;b"></main>'))

    def js(self, source):
        return self.page.run(evaluate(source))["value"]

    def test_parsed_live_and_default_values(self):
        self.assertEqual(self.js("""const q=document.getElementById('q'), note=document.getElementById('note');
            [q.value, note.value, q.getAttribute('value')]"""), ['', 'a&b', None])
        self.assertEqual(self.js("""note.removeAttribute('value');
            [q.value, note.value]"""), ['', ''])
        result = self.page.run(evaluate(r"""q.value='one\rtwo\nthree';
            [q.value, q.getAttribute('value')]"""))
        self.assertEqual((result['value'], result['writes']), (['onetwothree', None], 0))
        with self.assertRaisesRegex(client.CertusError, 'unsupported'):
            self.js("q.setAttribute('value','next')")

    def test_created_input_and_ordinary_property(self):
        self.assertEqual(self.js("""const n=document.createElement('input'), d=document.createElement('div');
            const initial=[n.value, typeof d.value]; n.value=42; d.value={a:1}; d.appendChild(n);
            [...initial,n.value,d.value.a,n.getAttribute('value')]"""), ['', 'undefined', '42', 1, None])
        self.assertEqual(self.js("n.value=null; n.value"), '')

    def test_retired_handle_and_failed_turn_reset(self):
        self.js("const old=document.getElementById('note'); old.value='local'")
        with self.assertRaisesRegex(client.CertusError, 'detached'):
            self.js("document.querySelector('main').textContent='gone'; old.value")
        self.assertEqual(self.js("document.getElementById('note').value"), 'a&b')
