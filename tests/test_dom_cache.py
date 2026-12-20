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

    def test_preorder_read_includes_names_identity_and_text(self):
        self.session.run(load("<main>lead<X-Item><B>body</B></X-Item>end</main>"))
        self.assertEqual(self.js("""const m=document.querySelector('main'), kids=m.childNodes,
            x=kids[1], bold=x.firstChild, t=bold.firstChild;
            kids.pop();
            [m.childNodes.length,x.localName,bold.tagName,bold.parentElement===x,
             t.nodeType,t.firstChild,x.nextSibling===m.lastChild,bold===document.querySelector('b')]"""),
                         [3, 'x-item', 'B', True, 3, None, True, True])
        self.assertEqual(self.calls, {'lookup': 2, 'child-tree': 1})
        self.assertEqual(self.js("""m.appendChild(bold); x.remove();
            [t.parentElement===bold,bold.parentElement===m,x.childNodes.length,m.lastChild===bold]"""),
                         [True, True, 0, True])
        self.assertEqual(self.calls['child-tree'], 1)

    def test_retiring_prefetched_descendants_discards_links_and_names(self):
        for prop in ("localName", "firstChild", "parentElement"):
            self.session.run(load())
            self.js("const m=document.querySelector('main'), b=m.firstChild.lastChild; b.tagName")
            with self.assertRaisesRegex(client.CertusError, 'detached'):
                self.js("m.textContent='gone'; b." + prop)
            self.assertEqual(self.js("document.querySelector('main').firstChild.lastChild.tagName"), 'B')

    def test_large_tree_falls_back_without_caching_incomplete_lists(self):
        self.session.run(load("<main><section>" + "<i></i>" * 64 + "</section></main>"))
        self.assertEqual(self.js("""const section=document.querySelector('main').firstChild;
            [section.tagName,section.childNodes.length,section.lastChild.localName]"""),
                         ['SECTION', 64, 'i'])
        self.assertEqual(self.calls, {'lookup': 1, 'child-tree': 2, 'tag': 1})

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
        self.assertEqual((self.calls['child-tree'], self.calls['children'], self.calls['parent']), (1, 0, 0))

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

    def test_unobserved_text_does_not_hide_later_children(self):
        self.assertEqual(self.js("""const p=document.querySelector('p');
            p.textContent='old'; p.textContent='new';
            const b=document.createElement('b'); p.appendChild(b);
            [p.firstChild.data,p.lastChild===b,p.childNodes.length]"""), ['new', True, 2])
        self.assertTrue(self.js("p.textContent=''; p.firstChild===null"))

    def test_batch_visibility_and_identity_across_flushes(self):
        self.assertEqual(self.js("""const main=document.querySelector('main');
            const holder=document.createElement('ul'), nodes=[];
            for(let i=0; i<70; i++){
              const li=document.createElement('li'); li.textContent=String(i);
              holder.appendChild(li); nodes.push(li);
            }
            main.appendChild(holder);
            const found=document.querySelectorAll('li');
            [found.length, found.every((n,i)=>n===nodes[i]), holder.lastChild.textContent]"""),
                         [70, True, '69'])
        self.assertGreater(self.calls['build'], 1)
        self.assertLess(sum(self.calls.values()), 40)
        self.assertTrue(self.js("""const first=nodes[0].firstChild;
            nodes[0].textContent='changed'; nodes[0].firstChild!==first"""))
        self.assertIn('changed', self.session.run({'action':'snapshot'})['markdown'])

    def test_pending_promise_and_result_getter_flush_before_commit(self):
        self.session.run(load('<main></main>'))
        result = self.session.run(evaluate("""const main=document.querySelector('main');
            main.parentElement;
            const a=document.createElement('a'); main.appendChild(a);
            new Promise(()=>{})"""))
        self.assertTrue(result['promisePending'])
        self.assertEqual(result['writes'], 1)
        result = self.session.run(evaluate("""({get value() {
            main.appendChild(document.createElement('b')); return 9;
        }})"""))
        self.assertEqual((result['value'], result['writes']), ({'value':9}, 1))
        self.assertTrue(self.js("main.firstChild===a && document.querySelector('b')===main.lastChild"))

    def test_late_batch_failure_aborts_prior_writes(self):
        snapshot = self.session.run({'action':'snapshot'})
        with self.assertRaisesRegex(client.CertusError, 'invalid DOM value'):
            self.js(r"""document.querySelector('a').id='lost';
                const p=document.createElement('p'); p.textContent='bad\0text'; void 0""")
        self.assertEqual(self.js("document.querySelector('a').id"), '')
        self.assertEqual(self.session.run({'action':'snapshot'})['markdown'], snapshot['markdown'])

    def test_batch_limit_cannot_be_bypassed_by_local_creation(self):
        with self.assertRaisesRegex(client.CertusError, 'DOM call limit'):
            self.js("for(let i=0;i<1025;i++) document.createElement('p')")
        self.assertEqual(self.calls['build'], 129)

    def test_failed_native_batch_rolls_back_and_preserves_protocol(self):
        self.session.run(load('<main></main>'))
        with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
            self.js("""const main=document.querySelector('main'); main.parentElement;
                main.appendChild(document.createElement('i'));
                const script=document.createElement('script');
                script.appendChild(document.createTextNode('bad'));
                document.createElement('p'); void 0""")
        self.assertEqual(self.js("document.querySelector('main').childNodes.length"), 0)
        self.assertEqual(self.js("const p=document.createElement('p'); p.textContent='ok'; p.textContent"), 'ok')

    def test_native_batch_counts_connected_edits_and_preserves_payload_boundaries(self):
        self.session.run(load('<main></main>'))
        result = self.session.run(evaluate(r"""const main=document.querySelector('main'); main.parentElement;
            const box=document.createElement('p'); box.textContent='中文\ncommit\n<&';
            main.appendChild(box); main.appendChild(document.createTextNode(''));
            [box.firstChild.data,main.childNodes.length,main.lastChild.data]"""))
        self.assertEqual(result['value'], ['中文\ncommit\n<&', 2, ''])
        self.assertEqual(result['writes'], 2)
        self.assertEqual(self.calls['build'], 1)
        self.assertTrue(self.js("document.querySelector('p')===box"))

    def test_explicit_and_implicit_text_keep_identity_after_grouping(self):
        self.assertTrue(self.js("""const box=document.createElement('section'), links=[];
            for (let i=0;i<64;i++) {
                const item=document.createElement('p');
                if(i%2) item.textContent=String(i);
                else item.appendChild(document.createTextNode(String(i)));
                links.push(item.firstChild);
                box.appendChild(item);
            }
            document.querySelector('main').appendChild(box);
            const items=document.querySelectorAll('section > p');
            items.length===64 && items.every((el,i)=>el.firstChild===links[i] &&
              links[i].data===String(i))"""))
        self.assertLess(self.calls['build'], 6)

    def test_prior_roots_and_sibling_moves_flush_in_order(self):
        self.js("""const box=document.createElement('section');
            const items=Array.from({length:66},()=>document.createElement('i')); void 0""")
        self.assertEqual(self.js("""items.forEach(item=>box.appendChild(item));
            document.querySelector('main').appendChild(box);
            document.querySelectorAll('i').length"""), 66)
        self.assertEqual(self.calls['append-many'], 3)
        result = self.session.run(evaluate("""items.slice(0,61).forEach(item=>box.appendChild(item));
            document.querySelectorAll('i').every((el,i)=>el===items[(i+61)%66])"""))
        self.assertTrue(result['value'])
        self.assertEqual(result['writes'], 61)
        self.assertEqual(self.calls['append-many'], 5)

    def test_uncompressed_creations_still_fit_eight_per_request(self):
        self.js("for(let i=0;i<1024;i++) document.createElement('p')")
        self.assertEqual(self.calls['build'], 128)

    def test_same_parent_moves_observe_order_before_host_flush(self):
        self.session.run(load('<main><a>A</a><b>B</b><i>I</i><u>U</u></main>'))
        self.js("""const box=document.querySelector('main'), saved=box.childNodes,
            [a,b,i,u]=saved, t=a.firstChild; t.isConnected""")
        self.calls.clear()
        self.assertTrue(self.js("""box.appendChild(a); box.appendChild(b);
            const first = box.firstChild === i;
            box.appendChild(i);
            const last = box.lastChild === i;
            box.appendChild(u);
            const next = u.previousSibling === i && a.nextSibling === b;
            box.appendChild(a);
            const rows = box.childNodes;
            first && last && next && rows.every((v,j)=>v===[b,i,u,a][j]) &&
              saved[0]===a && saved[3]===u && t.isConnected"""))
        self.assertEqual(self.calls, {'append-many': 1})
        self.assertEqual(self.js("box.textContent"), 'BIUA')
        self.assertTrue(self.js("""box.insertBefore(a,b); t.isConnected"""))
        self.assertEqual(self.calls['connected'], 0)
        self.assertFalse(self.js("a.remove(); t.isConnected"))
        self.assertEqual(self.calls['connected'], 1)

    def test_mixed_runs_across_batches_match_individual_array_edits(self):
        self.session.run(load('<main>' + '<i></i>' * 80 + '</main>'))
        self.js("""const box=document.querySelector('main'), items=box.childNodes;
            const expected=items.slice(), same=xs=>xs.length===expected.length &&
              xs.every((node,i)=>node===expected[i]); void 0""")
        self.calls.clear()
        result = self.session.run(evaluate("""const moves=[...items.slice(4,41), items[4], items[4],
            items[1], items[79], ...items.slice(45,78)];
            for(const child of moves){
              expected.splice(expected.indexOf(child),1);
              expected.push(child);
              box.appendChild(child);
            }
            same(box.childNodes) && same(document.querySelectorAll('main > i'))"""))
        self.assertEqual(result['writes'], 74)
        self.assertTrue(result['value'])
        self.assertEqual(self.calls, {'append-many': 3, 'lookup-text': 1})

    def test_mix_cached_moves_and_detached_appends_in_one_request(self):
        self.js("""const box=document.createElement('div'), [a,b,c,d]=
            Array.from('abcd',name=>document.createElement(name));
            box.appendChild(a); box.appendChild(b); box.appendChild(c);
            a.isConnected""")
        self.calls.clear()
        self.assertTrue(self.js("""box.appendChild(a); box.appendChild(b); box.appendChild(d);
            box.appendChild(c);
            box.childNodes.every((node,i)=>node===[a,b,d,c][i]) && !a.isConnected"""))
        self.assertEqual(self.calls['append-many'], 1)
        self.assertTrue(self.js("""document.querySelector('main').appendChild(box);
            a.isConnected && box.firstElementChild===a && b.nextElementSibling===d"""))

    def test_uncached_parent_list_and_failure_after_a_flushed_run(self):
        self.session.run(load('<main><a>A</a><b>B</b><i>I</i></main>'))
        self.assertTrue(self.js("""const a=document.querySelector('a'), box=a.parentElement;
            box.appendChild(a); box.firstChild.localName==='b' && box.lastChild===a"""))
        with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
            self.js("""const [b,i]=box.childNodes;
                box.appendChild(b); box.appendChild(i);
                if (box.textContent!=='ABI') throw Error('wrong order');
                a.appendChild(box)""")
        self.assertEqual(self.js("document.querySelector('main').textContent"), 'BIA')

    def test_pending_moves_on_oversized_list_keep_single_node_reads_local(self):
        self.js("""const box=document.createElement('div'), items=[];
            for (let i=0; i<1025; i++) {
              const row=document.createElement('i');
              row.textContent=String(i);
              items.push(row);
              box.appendChild(row);
            }
            document.querySelector('main').appendChild(box); void 0""")
        self.calls.clear()
        self.assertTrue(self.js("""for(let i=0;i<33;i++) box.appendChild(items[i]);
            box.firstChild===items[33] && box.lastChild===items[32] &&
              items[0].previousSibling===items[1024]"""))
        self.assertEqual(self.calls, {'append-many': 2})
        self.assertTrue(self.js("box.firstElementChild===items[33]"))
        with self.assertRaisesRegex(client.CertusError, 'too-many-children'):
            self.js("box.appendChild(items[33]); box.childNodes")
        self.assertEqual(self.js("document.querySelector('div').firstElementChild.textContent"), '33')

    def test_sibling_positions_across_text_moves_replacement_and_reset(self):
        self.session.run(load('<main>0<b>B</b>1<i>I</i>2</main><aside>x<u>U</u></aside>'))
        self.assertTrue(self.js("""const main=document.querySelector('main'), aside=document.querySelector('aside');
            const [a,b,c,d,e]=main.childNodes, [x,u]=aside.childNodes;
            function matches(parent, expected) {
              return parent.childNodes.length===expected.length && expected.every((n,i)=>
                n.parentElement===parent && n.previousSibling===(expected[i-1]??null) &&
                n.nextSibling===(expected[i+1]??null));
            }
            Object.freeze(c);
            matches(main,[a,b,c,d,e]) && matches(aside,[x,u])"""))
        self.calls.clear()
        self.assertTrue(self.js("""main.appendChild(a); main.appendChild(b);
            const first=c.previousSibling===null && b.previousSibling===a;
            main.appendChild(c);
            first && matches(main,[d,e,a,b,c])"""))
        self.assertEqual(self.calls, {'append-many': 1})
        self.assertTrue(self.js("""aside.insertBefore(e,u); main.removeChild(a);
            matches(main,[d,b,c]) && matches(aside,[x,e,u]) &&
              a.nextSibling===null && a.previousSibling===null"""))
        self.assertTrue(self.js("""b.replaceWith(u);
            matches(main,[d,u,c]) && matches(aside,[x,e]) &&
              b.previousSibling===null && b.nextSibling===null"""))
        with self.assertRaisesRegex(client.CertusError, 'detached'):
            self.js("main.textContent='changed'; c.nextSibling")
        self.assertEqual(self.js("document.querySelector('main').textContent"), 'IU1')

    def test_cached_siblings_match_host_order_after_seeded_edits(self):
        self.session.run(load('<main>' + '<i></i>' * 70 + '</main><aside></aside>'))
        self.js("""const boxes=[document.querySelector('main'),document.querySelector('aside')];
            const all=boxes[0].childNodes;
            let seed=181;
            function pick(n){seed=(Math.imul(1664525,seed)+1013904223)>>>0; return seed%n}
            function verifyOrder(box, selector) {
              const actual=document.querySelectorAll(selector);
              return box.firstChild===(actual[0]??null) && box.lastChild===(actual.at(-1)??null) &&
                actual.every((node,i)=>node.parentElement===box &&
                  node.nextSibling===(actual[i+1]??null) && node.previousSibling===(actual[i-1]??null));
            }
            void 0""")
        for _ in range(12):
            self.assertTrue(self.js("""for(let j=0;j<16;j++) {
                const node=all[pick(all.length)], dest=boxes[pick(2)];
                const order=dest.childNodes;
                dest.insertBefore(node,order[pick(order.length+1)]??null);
                if(!verifyOrder(boxes[0],'main > i') || !verifyOrder(boxes[1],'aside > i'))
                  throw Error('wrong sibling');
            }
            true"""))

    def test_repeated_selectors_misses_and_result_arrays_are_private(self):
        self.session.run(load('<main><p id="a">A</p><p>B</p></main>'))
        self.assertEqual(self.js("""const rows=()=>document.querySelectorAll('p');
            const first=rows()[0], before=rows(); before.reverse(); before.pop();
            [rows().map(n=>n.textContent), document.querySelector('p')===first,
             document.getElementById('missing'), document.querySelector('#missing')]"""),
                         [['A', 'B'], True, None, None])
        self.assertEqual(self.calls, {'lookup-text': 1, 'lookup': 1})
        self.calls.clear()
        self.assertTrue(self.js("rows()[0]===first && rows()[1].textContent==='B'"))
        self.assertEqual(self.calls, {})
        self.assertTrue(self.js("""first.id='missing';
            const found=document.getElementById('missing')===first;
            first.removeAttribute('id'); found && !document.getElementById('missing')"""))
        self.assertEqual(self.calls['lookup'], 2)

    def test_text_batch_refreshes_after_leaf_edits_and_ancestor_retirement(self):
        self.session.run(load('<main><p>A</p><p>B</p></main>'))
        self.js("""const rows=()=>document.querySelectorAll('p'), [a,b]=rows();
            const main=document.querySelector('main'); main.textContent""")
        self.calls.clear()
        self.assertEqual(self.js("""b.firstChild.data='雪';
            [rows().map(n=>n.textContent),main.textContent]"""), [['A', '雪'], 'A雪'])
        self.assertEqual((self.calls['lookup-text'], self.calls['text']), (1, 1))
        with self.assertRaisesRegex(client.CertusError, 'detached'):
            self.js("main.textContent='done'; if(rows().length) throw Error('stale'); b.textContent")
        self.assertEqual(self.js("document.querySelector('main').textContent"), 'A雪')

    def test_selector_and_text_reads_follow_pending_moves_and_replacement(self):
        self.session.run(load('<main><p>A</p><p>B</p></main>'))
        self.assertTrue(self.js("""const main=document.querySelector('main'), rows=()=>document.querySelectorAll('p');
            const [a,b]=rows(), check=s=>main.textContent===s && rows().map(n=>n.textContent).join('')===s;
            main.childNodes; check('AB')"""))
        self.assertTrue(self.js("""main.appendChild(a); const moved=check('BA');
            main.insertBefore(a,b); const inserted=check('AB');
            b.remove(); const removed=check('A');
            a.replaceWith(b); moved && inserted && removed && check('B')"""))
        self.assertTrue(self.js("""const c=document.createElement('p'); c.textContent='C';
            main.appendChild(c); check('BC')"""))

    def test_cached_reads_preserve_snapshot_and_writes_still_invalidate_it(self):
        snapshot = self.session.run({'action': 'snapshot'})
        link_id = self.session.run(dict(action="query", selector="a"))["ids"][0]
        result = self.session.run(evaluate("""const links=()=>document.querySelectorAll('a');
            const link=links()[0]; for(let i=0;i<200;i++) links()[0].textContent; true"""))
        self.assertEqual((result['writes'], result['epoch'], result['budget']), (0, snapshot['epoch'], 32))
        self.assertEqual(self.calls, {'lookup-text': 1, 'text': 1})
        self.js("link.setAttribute('href','/new'); links()[0].getAttribute('href')")
        with self.assertRaisesRegex(client.CertusError, 'stale-snapshot|snapshot-required'):
            self.session.run(dict(action='click', epoch=snapshot['epoch'], id=link_id))
        self.assertEqual(self.session.run({'action': 'snapshot'})['budget'], 32)

    def test_large_values_and_wide_lists_are_read_on_demand(self):
        self.session.run(load('<p>' + 'x' * 1025 + '</p>' + '<p>B</p>' * 32))
        self.assertEqual(self.js("""const rows=()=>document.querySelectorAll('p');
            [rows().length,rows()[0].textContent.length,rows()[0].textContent.length]"""), [33, 1025, 1025])
        self.assertEqual(self.calls, {'lookup-text': 3, 'text': 2})

    def test_cache_caps_do_not_truncate_new_reads(self):
        self.session.run(load('<main>' + ''.join(f'<i>{n}</i>' for n in range(65)) + '</main>'))
        self.assertEqual(self.js("""const select=i=>document.querySelector('#absent'+i);
            for(let i=0;i<33;i++) select(i);
            [select(0),select(32),select(32)]"""), [None, None, None])
        self.assertEqual(self.calls['lookup'], 35)
        self.assertEqual(self.js("""const items=document.querySelectorAll('main i');
            items.forEach(n=>n.textContent);
            [items[0].textContent,items[64].textContent,items[64].textContent]"""), ['0', '64', '64'])
        self.assertEqual(self.calls['text'], 67)

    def test_live_attribute_and_descendant_selectors_after_rollback_and_reload(self):
        self.assertTrue(self.js("""const nested=()=>document.querySelector('main #name b');
            const b=nested(), p=b.parentElement;
            const saved=b.textContent; p.id='other'; nested()===null && saved==='there'"""))
        with self.assertRaisesRegex(client.CertusError, 'cancel'):
            self.js("""p.id='name'; b.textContent='changed';
                if(nested().textContent==='changed') throw Error('cancel')""")
        self.assertEqual(self.js("""[document.querySelector('main #name b'),
            document.querySelector('main #other b').textContent]"""), [None, 'there'])
        self.session.run(load('<main><p id="name"><b>new</b></p></main>'))
        self.assertEqual(self.js("document.querySelector('main #name b').textContent"), 'new')

    def test_remove_and_append_group_preserves_links_counts_and_authorization(self):
        self.session.run(load('<main><ul><li>A</li><li>B</li><li>C</li></ul><a href="/next">Go</a></main>'))
        snapshot = self.session.run(dict(action='snapshot'))
        link = self.session.run(dict(action='query', selector='a'))['ids'][0]
        self.js("""const main=document.querySelector('main'), list=main.firstChild;
            const [a,b,c]=list.childNodes, d=document.createElement('li');
            main.parentElement; d.textContent='D'; a.isConnected; list.textContent""")
        self.calls.clear()
        result = self.session.run(evaluate("""list.removeChild(a); list.removeChild(c);
            const alone=b.previousSibling===null && b.nextSibling===null && !a.parentElement;
            list.appendChild(d); list.appendChild(a);
            alone && list.firstChild===b && b.nextSibling===d && d.nextSibling===a &&
              a.parentElement===list && list.lastChild===a"""))
        self.assertTrue(result['value'])
        self.assertEqual((result['writes'], result['budget']), (4, 32))
        self.assertEqual(self.calls, {'edit-many': 1})
        self.assertEqual(self.js("[list.textContent, c.isConnected, a.isConnected]"), ['BDA', False, True])
        with self.assertRaisesRegex(client.CertusError, 'stale-snapshot|snapshot-required'):
            self.session.run(dict(action='click', epoch=snapshot['epoch'], id=link))
        self.assertEqual(self.session.run(dict(action='snapshot'))['budget'], 32)

    def test_edit_groups_split_at_32_parent_changes_reads_and_direction_changes(self):
        self.session.run(load('<main>' + '<i>x</i>' * 33 + '</main><aside><b>B</b></aside>'))
        self.js("""const box=document.querySelector('main'), side=document.querySelector('aside');
            const items=box.childNodes, b=side.firstChild; box.parentElement; side.parentElement; void 0""")
        self.calls.clear()
        result = self.session.run(evaluate("""for(const i of items) box.removeChild(i);
            side.removeChild(b); side.appendChild(b);
            const check=side.textContent;
            box.appendChild(items[0]); box.removeChild(items[0]); box.appendChild(items[1]);
            [check,box.firstChild===items[1],box.textContent]"""))
        self.assertEqual((result['writes'], result['value']), (38, ['B', True, 'x']))
        self.assertEqual(self.calls, {'edit-many': 4, 'append-many': 1, 'text': 2})

    def test_uncertain_paths_and_cycles_stay_synchronous_and_abort_queued_edits(self):
        self.session.run(load('<main><div><i>A</i><b>B</b></div></main>'))
        self.js("""const main=document.querySelector('main'), div=main.firstChild;
            const [i,b]=div.childNodes, leaf=document.createElement('u'); void 0""")
        self.calls.clear()
        self.js("div.appendChild(leaf); main.parentElement; void 0")
        self.assertEqual(self.calls['append'], 1)
        self.calls.clear()
        with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
            self.js("div.removeChild(i); div.appendChild(i); b.appendChild(main)")
        self.assertEqual(self.calls, {'edit-many': 1, 'append': 1})
        self.assertEqual(self.js("document.querySelector('main').textContent"), 'AB')

    def test_uncached_wrong_parent_does_not_queue_a_removal(self):
        self.session.run(load('<main><div><i>A</i></div><aside></aside></main>'))
        with self.assertRaisesRegex(client.CertusError, 'invalid-tree-edit'):
            self.js("document.querySelector('aside').removeChild(document.querySelector('i'))")
        self.assertEqual(self.calls['remove'], 1)
        self.assertEqual(self.calls['edit-many'], 0)
