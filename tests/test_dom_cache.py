"""Observe page reads and transaction failures at the real DOM bridge."""
from collections import Counter
import unittest
from unittest.mock import patch

from test_javascript import SNAP, evaluate, load
from transport import client, javascript
from transport.session import Session


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class DomCache(unittest.TestCase):
    def setUp(self):
        self.session = Session(js=True)
        self.addCleanup(self.session.close)
        self.session.run(load())
        self.calls = Counter()
        original = javascript.Bridge.call

        def count(bridge, request):
            self.calls[request[0]] += 1
            return original(bridge, request)

        spy = patch.object(javascript.Bridge, "call", count)
        spy.start()
        self.addCleanup(spy.stop)

    def js(self, source):
        return self.session.run(evaluate(source))["value"]

    def test_names_hits_misses_and_attribute_edits(self):
        self.assertEqual(self.js("""const p=document.querySelector('p');
            const div=document.createElement('DIV');
            [p.localName,p.nodeName,div.tagName,p.id,p.getAttribute('ID'),p.hasAttribute('title')]"""),
                         ['p', 'P', 'DIV', 'name', 'name', False])
        self.assertEqual(self.js("[p.tagName,p.id,p.getAttribute('TITLE')]"), ['P', 'name', None])
        self.assertEqual((self.calls['tag'], self.calls['attr']), (1, 2))
        self.assertEqual(self.js("""p.setAttribute('TITLE','a&b'); const first=p.getAttribute('title');
            p.removeAttribute('title'); p.id='new'; [first,p.hasAttribute('title'),p.id]"""),
                         ['a&b', False, 'new'])
        self.assertEqual(self.calls['attr'], 5)

    def test_replaced_descendants_do_not_answer_from_cache(self):
        for prop in ('tagName', 'id'):
            self.session.run(load())
            self.js("const b=document.querySelector('b'); [b.tagName,b.id]")
            with self.assertRaisesRegex(client.CertusError, 'detached'):
                self.js("document.querySelector('p').textContent='discard'; b." + prop)
            self.assertEqual(self.js("document.querySelector('b').textContent"), 'there')

    def test_rollback_and_reload_drop_metadata(self):
        self.js("const p=document.querySelector('p'); p.id")
        with self.assertRaisesRegex(client.CertusError, 'rollback'):
            self.js("p.id='different'; p.id; throw Error('rollback')")
        self.assertEqual(self.js("document.querySelector('p').id"), 'name')
        self.session.run(load('<main><i id="other"></i></main>'))
        self.assertEqual(self.js("const i=document.querySelector('i'); [i.id,i.tagName]"), ['other', 'I'])
