"""Observe page reads and transaction failures at the real DOM bridge."""
from collections import Counter
import unittest
from unittest.mock import patch

from test_javascript import evaluate, load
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

    def test_snapshot_arrays_and_links_across_moves(self):
        self.assertEqual(self.js("""const main=document.querySelector('main'), saved=main.childNodes,
            [p,a]=saved, b=p.lastChild, box=document.createElement('div');
            saved.reverse();
            [main.firstChild===p,p.nextSibling===a,p.parentElement===main,b.isConnected]"""),
                         [True, True, True, True])
        self.assertEqual(self.js("""main.insertBefore(a,p); main.insertBefore(p,p);
            [p.previousSibling===a,a.nextSibling===p,main.lastChild===p]"""), [True]*3)
        self.assertEqual(self.js("""box.appendChild(p);
            [main.lastChild===a,box.firstChild===p,p.parentElement===box,b.isConnected]"""),
                         [True, True, True, False])
        self.assertEqual(self.js("""main.appendChild(p); a.remove();
            [main.firstChild===p,box.firstChild,a.parentNode,b.isConnected]"""),
                         [True, None, None, True])
        self.assertEqual((self.calls['children'], self.calls['parent']), (2, 0))

    def test_replace_then_retire_cached_children(self):
        self.assertTrue(self.js("""const p=document.querySelector('p'), main=p.parentElement;
            const t=p.firstChild, b=p.lastChild;
            main.firstChild===p && t.parentNode===p && b.isConnected"""))
        self.assertEqual(self.js("""p.replaceWith(b);
            [main.firstChild===b,b.parentElement===main,t.parentNode===p,p.lastChild===t,t.isConnected]"""),
                         [True, True, True, True, False])
        for expression in ('parentElement', 'childNodes', 'isConnected'):
            with self.subTest(expression=expression):
                self.session.run(load())
                with self.assertRaisesRegex(client.CertusError, 'detached'):
                    self.js("""const p=document.querySelector('p'), b=p.lastChild;
                        b.childNodes; b.isConnected; p.textContent=''; b.""" + expression)

    def test_cached_path_tracks_listener_moves_on_next_dispatch(self):
        self.assertEqual(self.js("""const b=document.querySelector('b'), a=document.querySelector('a');
            const log=[];
            b.addEventListener('click',()=>a.appendChild(b),{once:true});
            document.querySelector('p').addEventListener('click',()=>log.push('old'));
            a.addEventListener('click',()=>log.push('new'));
            b.click(); b.click(); b.click(); log"""), ['old', 'new', 'new'])

    def test_text_only_replacement_invalidates_old_text_but_keeps_ancestors(self):
        self.assertTrue(self.js("""const a=document.querySelector('a'), t=a.firstChild;
            a.parentElement && t.isConnected && t.childNodes.length===0"""))
        self.assertTrue(self.js("a.textContent='next'; a.parentElement && a.firstChild!==t"))
        self.assertEqual(self.calls['parent'], 1)
        with self.assertRaisesRegex(client.CertusError, 'detached'):
            self.js("t.isConnected")
