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
