"""Exercise element identity and document transactions through the real worker."""
import unittest

from test_javascript import SNAP, click, evaluate, load, query
from transport import client, javascript
from transport.session import Session


@unittest.skipUnless(javascript.ENGINE.is_file(), "run ./build.sh --js")
class DomEdits(unittest.TestCase):
    def setUp(self):
        session = Session(js=True)
        self.addCleanup(session.close)
        self.op = session.run
        self.op(load())
        self.initial = self.op(SNAP)

    def js(self, source):
        return self.op(evaluate(source))["value"]

    def test_create_is_private_until_inserted(self):
        result = self.op(evaluate("""const item = document.createElement('BUTTON');
            item.id='new'; item.classList.add('ready'); item.textContent='staged';
            let local=0, global=0;
            item.addEventListener('click', ()=>local++);
            document.addEventListener('click', ()=>global++, true);
            item.click();
            [item.isConnected, item.parentElement, document.querySelector('#new'), local, global]"""))
        self.assertEqual(result["value"], [False, None, None, 1, 0])
        self.assertEqual(result["writes"], 0)
        self.assertEqual(self.op(query("#new"))["epoch"], self.initial["epoch"])
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])
        self.assertEqual(self.js("[item.id, item.className, item.textContent]"), ["new", "ready", "staged"])

    def test_detached_node_survives_connected_text_replacement(self):
        self.js("""const link=document.createElement('a');
            link.setAttribute('href','/?x=1&y=2'); link.textContent='saved';
            document.querySelector('p').textContent='new'""")
        self.assertEqual(self.js("[link.getAttribute('href'), link.textContent]"), ["/?x=1&y=2", "saved"])
        self.assertEqual(self.op(SNAP)["nodes"], 5)
        self.assertEqual(self.op(query("a"))["total"], 1)

    def test_create_rejects_markup_and_cannot_write_active_content(self):
        for name in ["", "p id=a", "a>", "div\ncommit", "1invalid", "x"*129]:
            with self.subTest(name=name), self.assertRaisesRegex(client.CertusError, "element name"):
                self.js(f"document.createElement({name!r})")
        with self.assertRaisesRegex(client.CertusError, "unsupported"):
            self.js("document.createElement('script').textContent='bad'")
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])

    def test_insert_detached_subtree_and_click_saved_listener(self):
        old = click(self.op(query()))
        before = self.op(evaluate("""const box=document.createElement('section');
            const button=document.createElement('button'); button.id='send'; button.textContent='Go';
            button.addEventListener('click', ()=>button.textContent='Done');
            const child=box.appendChild(button);
            [child===button, button.parentElement===box, button.isConnected, box.textContent]"""))
        self.assertEqual(before["value"], [True, True, False, "Go"])
        self.assertEqual(before["writes"], 0)
        result = self.op(evaluate("""document.querySelector('main').appendChild(box);
            [button.isConnected, document.querySelector('section > button')===button]"""))
        self.assertEqual(result["value"], [True, True])
        self.assertEqual(result["writes"], 1)
        with self.assertRaisesRegex(client.CertusError, "snapshot-required"):
            self.op(old)
        self.assertIn("Go", self.op(SNAP)["markdown"])
        with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
            self.op(old)
        self.assertEqual(self.op(click(self.op(query("#send"))))["budget"], 31)
        self.assertIn("Done", self.op(SNAP)["markdown"])

    def test_replace_preserves_displaced_subtree_and_identity(self):
        old = self.op(query("p"))
        self.assertEqual(self.js("""const p=document.querySelector('p'), b=document.querySelector('b');
            const main=document.querySelector('main'), a=document.querySelector('a');
            const fresh=document.createElement('p'); fresh.textContent='<b>inert</b>';
            p.replaceWith(fresh);
            [p.isConnected, b.parentElement===p, fresh.parentElement===main,
             document.querySelector('p')===fresh, a===document.querySelector('a'),
             document.querySelector('b'), p.textContent]"""),
                         [False, True, True, True, True, None, 'Hi there'])
        self.op(SNAP)
        self.assertEqual(self.op(query("p"))["ids"], old["ids"])
        with self.assertRaisesRegex(client.CertusError, "stale-snapshot"):
            self.op(click(old))
        self.assertTrue(self.js("main.appendChild(p); b.isConnected && b===document.querySelector('p > b')"))
        self.assertIn("Hi **there**", self.op(SNAP)["markdown"])

    def test_move_between_connected_and_detached_parents(self):
        self.assertEqual(self.js("""const holder = document.createElement('div');
            const link = document.querySelector('a'), main = document.querySelector('main');
            holder.appendChild(link); [link.isConnected, document.querySelector('a')]"""), [False, None])
        self.assertNotIn("Link", self.op(SNAP)["markdown"])
        self.assertEqual(self.op(query())["total"], 0)
        self.js("main.appendChild(link)")
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])
        self.assertEqual(self.js("holder.textContent"), "")

    def test_replace_ancestor_by_descendant(self):
        self.assertEqual(self.js("""const p=document.querySelector('p'), b=document.querySelector('b');
            p.replaceWith(b);
            [p.textContent, b.parentElement===document.querySelector('main'), p.isConnected,
             document.querySelector('main > b')===b]"""), ["Hi ", True, False, True])
        self.assertEqual(self.op(evaluate("b.replaceWith(b); p.replaceWith(b)"))["writes"], 0)
        self.assertTrue(self.js("b.isConnected"))

    def test_cycles_rollback_all_edits(self):
        for action in ["p.appendChild(p)", "b.appendChild(p)", "b.replaceWith(p)",
                       "p.replaceWith(document.createElement('span')); throw Error('rollback')"]:
            with self.subTest(action=action), self.assertRaisesRegex(client.CertusError, "invalid-tree-edit|rollback"):
                self.js("""const p=document.querySelector('p'), b=document.querySelector('b');
                    p.appendChild(document.querySelector('a')); p.id='changed'; """ + action)
            self.assertEqual(self.op(query("main > a"))["total"], 1)
            self.assertEqual(self.op(query("#name"))["epoch"], self.initial["epoch"])
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])

    def test_invalid_tree_edit_arguments(self):
        for action in ["appendChild({})", "replaceWith('text')", "replaceWith()", "replaceWith(p,p)"]:
            with self.subTest(action=action), self.assertRaisesRegex(client.CertusError, "TypeError"):
                self.js("const p=document.querySelector('p'); p." + action)

    def test_insert_remove_and_reinsert_preserve_subtree(self):
        self.assertEqual(self.js("""const main=document.querySelector('main'),
            p=document.querySelector('p'), link=document.querySelector('a');
            [main.insertBefore(link,p)===link, main.textContent]"""), [True, "LinkHi there"])
        self.assertEqual(self.op(evaluate("main.insertBefore(p,p); void 0"))["writes"], 0)
        self.assertEqual(self.js("""[main.removeChild(p)===p, p.isConnected, p.parentElement,
            document.querySelector('b'), p.textContent]"""), [True, False, None, None, "Hi there"])
        self.assertNotIn("there", self.op(SNAP)["markdown"])
        self.assertTrue(self.js("main.insertBefore(p,null); document.querySelector('p')===p"))
        self.assertEqual(self.js("main.insertBefore(p,link); main.textContent"), "Hi thereLink")
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])

    def test_foreign_child_and_reference_abort_transaction(self):
        for action in ["main.removeChild(b)", "main.insertBefore(p,b)", "main.insertBefore(p,link)"]:
            epoch = self.op(query("main > a"))["epoch"]
            with self.subTest(action=action), self.assertRaisesRegex(client.CertusError, "invalid-tree-edit"):
                self.js("""const main=document.querySelector('main'), p=document.querySelector('p'),
                    link=document.querySelector('a'), b=document.querySelector('b');
                    link.remove(); """ + action)
            self.assertEqual(self.op(query("main > a"))["epoch"], epoch)
            self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])

    def test_parsed_children_and_text_identity(self):
        self.assertEqual(self.js("""const p=document.querySelector('p'), [t,b]=p.childNodes;
            [p.nodeName, p.localName, p.ownerDocument===document, p.nodeType,
             t instanceof Node, t instanceof Text, t.nodeType, t.nodeName, t.data,
             p.firstChild===t, t.nextSibling===b, b.previousSibling===t,
             b.lastChild.nodeValue, p.contains(b.firstChild), t.hasChildNodes()]"""),
                         ["P", "p", True, 1, True, True, 3, "#text", "Hi ",
                          True, True, True, "there", True, False])
        self.assertEqual(self.js("""t.data='&amp; <b>'; t.meta=42;
            [p.textContent, t===p.firstChild, t.nodeValue]"""),
                         ["&amp; <b>there", True, "&amp; <b>"])
        self.assertEqual(self.js("p.firstChild.meta"), 42)

    def test_empty_text_nodes_and_moves(self):
        self.assertEqual(self.js("""const p=document.querySelector('p'), t=document.createTextNode('');
            p.insertBefore(t,p.lastChild);
            [t.data,t.length,t.parentNode===p,p.childNodes.length,p.textContent]"""),
                         ["", 0, True, 3, "Hi there"])
        self.assertEqual(self.op(SNAP)["markdown"], self.initial["markdown"])
        self.assertEqual(self.js("""t.nodeValue='new '; p.appendChild(t);
            [t===p.lastChild,p.textContent, t.length]"""), [True, "Hi therenew ", 4])
        self.assertEqual(self.js("""t.nodeValue=''; t.remove(); p.textContent='X';
            const first=p.firstChild; first.nodeValue='Y'; p.appendChild(t);
            [p.firstChild===first, t===p.lastChild, p.textContent]"""), [True, True, "Y"])

    def test_text_edits_rollback_and_reject_invalid_parents(self):
        for edit in ["t.appendChild(document.createElement('i'))",
                     "document.createElement('script').appendChild(t)", "throw Error('rollback')"]:
            with self.subTest(edit=edit), self.assertRaisesRegex(client.CertusError, "invalid-tree-edit|rollback"):
                self.js("""const t=document.querySelector('p').firstChild; t.data='changed';
                    t.parentElement.appendChild(document.createTextNode('new')); """ + edit)
            self.assertEqual(self.js("document.querySelector('p').textContent"), "Hi there")

    def test_document_and_html_namespace(self):
        self.op(load('<html><head></head><body><iframe></iframe></body></html>'))
        self.assertEqual(self.js("""const root=document.documentElement, body=document.body;
            const div=document.createElementNS(root.namespaceURI,'div');
            [self===window, document.defaultView===self, document.nodeType,
             body===document.activeElement, root.parentNode===document,
             div instanceof HTMLElement, div instanceof Element, div instanceof SVGElement,
             div.namespaceURI, document.querySelector('iframe') instanceof HTMLIFrameElement,
             div instanceof HTMLIFrameElement]"""),
                         [True, True, 9, True, True, True, True, False,
                          "http://www.w3.org/1999/xhtml", True, False])
        with self.assertRaisesRegex(client.CertusError, "unsupported namespace"):
            self.js("document.createElementNS('urn:example','div')")

    def test_handler_properties_preserve_listener_order(self):
        self.assertEqual(self.js("""const p=document.querySelector('p'), log=[];
            const fn=()=>log.push('fn');
            p.onclick=()=>log.push('old');
            p.addEventListener('click', fn);
            p.onclick=fn; p.click(); p.onclick=null; p.click();
            p.oninput=()=>false;
            [log, p.onclick, p.dispatchEvent(new Event('input',{cancelable:true}))]"""),
                         [["fn", "fn", "fn"], None, False])

    def test_attribute_removal_drops_duplicates_and_preserves_neighbors(self):
        self.op(load("""<p disabled DATA-state='old>value' data-state=fallback v-cloak id=x title="a > b">T</p>"""))
        result = self.op(evaluate("""const p=document.querySelector('p');
            p.removeAttribute('data-STATE'); p.removeAttribute('v-cloak');
            [p.hasAttribute('data-state'),p.hasAttribute('disabled'),p.id,p.getAttribute('title'),
             document.querySelector('[v-cloak]')]"""))
        self.assertEqual(result["writes"], 2)
        self.assertEqual(result["value"], [False, True, "x", "a > b", None])
        self.assertEqual(self.op(evaluate("p.removeAttribute('v-cloak')"))["writes"], 0)
        self.assertEqual(self.js("""p.setAttribute('data-x','<b>&"'); p.setAttribute('data-y','');
            [p.getAttribute('data-x'),p.hasAttribute('data-y'),p.getAttribute('data-y')]"""),
                         ['<b>&"', True, ""])

    def test_attribute_removal_rolls_back_on_restricted_edit(self):
        self.op(load('<p title="saved"></p><script type="application/json">{}</script>'))
        with self.assertRaisesRegex(client.CertusError, "unsupported"):
            self.js("""document.querySelector('p').removeAttribute('title');
                document.querySelector('script').removeAttribute('type')""")
        self.assertEqual(self.js("document.querySelector('p').getAttribute('title')"), "saved")

    def test_append_adjacent_subtrees_keeps_later_roots_private(self):
        self.op(load('<main><section><i>start</i></section></main>'))
        result = self.op(evaluate("""const section=document.querySelector('section');
            const box=document.createElement('div'), span=document.createElement('span');
            span.textContent='one'; box.appendChild(span);
            const end=document.createElement('b'); end.textContent='two'; box.appendChild(end);
            const spare=document.createElement('aside'); spare.textContent='private';
            section.appendChild(box);
            [document.querySelector('section > div > span')===span, document.querySelector('aside'),
             end.isConnected, spare.isConnected, section.textContent]"""))
        self.assertEqual(result['writes'], 1)
        self.assertEqual(result['value'], [True, None, True, False, 'startonetwo'])
        self.assertNotIn('private', self.op(SNAP)['markdown'])
        self.assertTrue(self.js("section.appendChild(spare); document.querySelector('aside')===spare"))
        self.assertIn('private', self.op(SNAP)['markdown'])

    def test_append_with_intervening_sibling_and_detached_root(self):
        self.assertTrue(self.js("""const p=document.querySelector('p'), a=document.querySelector('a');
            const other=document.createElement('aside'), box=document.createElement('div');
            box.textContent='new'; p.appendChild(box);
            p.textContent==='Hi therenew' && a.textContent==='Link' &&
              document.querySelector('p > div')===box && !other.isConnected"""))
        self.assertEqual(self.js("""p.appendChild(other);
            [document.querySelector('p > aside')===other, document.querySelector('a')===a,
             document.querySelector('main').textContent]"""), [True, True, 'Hi therenewLink'])

    def test_rollback_after_publishing_an_adjacent_root(self):
        self.op(load('<main></main>'))
        self.js("""const saved=document.createElement('div'); saved.textContent='hidden'""")
        with self.assertRaisesRegex(client.CertusError, 'rollback'):
            self.js("""document.querySelector('main').appendChild(saved);
                if (!saved.isConnected) throw Error('visibility');
                throw Error('rollback')""")
        self.assertIsNone(self.js("document.querySelector('div')"))
        self.assertNotIn('hidden', self.op(SNAP)['markdown'])

    def test_element_navigation_skips_text_and_descendants(self):
        self.op(load('<main>head<p><b>nested</b></p>between<a>end</a></main><aside></aside>'))
        self.assertEqual(self.js("""const main=document.querySelector('main'), p=main.firstElementChild;
            const a=p.nextElementSibling;
            [p.localName,a.localName,a.nextElementSibling,p.firstElementChild.localName,
             a.firstElementChild,p.firstElementChild.nextElementSibling]"""),
                         ['p','a',None,'b',None,None])
        self.assertTrue(self.js("""main.insertBefore(a,p);
            main.firstElementChild===a && a.nextElementSibling===p"""))

    def test_single_node_navigation_across_snapshot_limit(self):
        self.op(load('<main></main>'))
        self.assertTrue(self.js("""const box=document.createElement('ul');
            for(let i=0;i<1025;i++){
              const li=document.createElement('li'); li.textContent=i; box.appendChild(li);
            }
            document.querySelector('main').appendChild(box);
            const tail=box.lastChild;
            box.firstElementChild===box.firstChild &&
              tail.previousSibling.nextElementSibling===tail && tail.textContent==='1024'"""))
        with self.assertRaisesRegex(client.CertusError, 'too-many-children'):
            self.js("box.childNodes.length")
        with self.assertRaisesRegex(client.CertusError, 'too-many-matches'):
            self.js("document.querySelectorAll('li').length")
