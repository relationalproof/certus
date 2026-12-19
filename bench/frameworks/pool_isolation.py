"""Check the actual worker and Rattle boundaries with controlled local state."""
import unittest

from pool_worker import Slot, CertusError


class Isolation(unittest.TestCase):
    def slot(self, mode):
        slot = Slot(mode)
        self.addCleanup(slot.close)
        return slot

    def test_job_scoping_and_retirement(self):
        for mode in ("fresh", "pool", "reuse"):
            slot = self.slot(mode)
            job = dict(owner="alice", token="one")
            slot.run(dict(job, action="open", html="<p>A</p>"))
            for patch in [dict(owner="bob"), dict(token="two")]:
                with self.assertRaises(ValueError):
                    slot.run({**job, "action": "evaluate", "source": "1", **patch})
            with self.assertRaises(ValueError):
                slot.run(dict(job, action="open", html=""))
            self.assertEqual(slot.run(dict(job, action="evaluate", source="document.querySelector('p').textContent")), "A")
            slot.run(dict(job, action="finish"))
            with self.assertRaises(ValueError):
                slot.run(dict(job, action="evaluate", source="1"))
            if mode == "fresh":
                self.assertIsNone(slot.session)
                with self.assertRaises(ValueError):
                    slot.run(dict(job, action="open", html=""))

    def test_session_and_document_lifetimes(self):
        for mode in ("pool", "reuse"):
            slot = self.slot(mode)
            first = dict(owner="alice", token="one")
            self.assertEqual(slot.run(dict(first, action="open", html='<main><button>A</button></main>')), 32)
            old = slot.session
            old.cookies.append("alice-only")
            old.base = "/prior/"
            old.url = "https://example.test/old"
            slot.run(dict(first, action="evaluate", source="""
              globalThis.secret='alice'; const b=document.querySelector('button');
              b.id='old'; b.addEventListener('click',e=>e.preventDefault());
              setTimeout(()=>{secret='timer'},1); void 0"""))
            js = old.runtime.proc
            old.run(dict(action="snapshot"))
            q = old.run(dict(action="query", selector="button"))
            click = dict(action="click", id=q["ids"][0], epoch=q["epoch"])
            self.assertEqual(old.run(click)["budget"], 31)
            slot.run(dict(first, action="finish"))
            second = dict(owner="bob", token="two", action="open", html="<main><button>B</button></main>")
            if mode == "reuse":
                with self.assertRaisesRegex(ValueError, "owner mismatch"):
                    slot.run(second)
                second["owner"] = "alice"
            budget = slot.run(second)
            current = slot.session
            self.assertIsNotNone(js.poll())
            self.assertEqual((current.url, current.base), ("about:blank", ""))
            self.assertEqual(current.run(dict(action="tick", ms=10))["timers"], 0)
            self.assertEqual(current.run(dict(action="evaluate", source="""
              [typeof secret,typeof b,document.querySelector('#old'),document.querySelector('button').textContent]
            """))["value"], ["undefined", "undefined", None, "B"])
            if mode == "pool":
                self.assertIsNot(old, current)
                self.assertIsNotNone(old.page.proc.poll())
                self.assertEqual((old.cookies, current.cookies, budget), ([], [], 32))
            else:
                self.assertIs(old, current)
                self.assertEqual((current.cookies, budget), (["alice-only"], 31))
                current.run(dict(action="snapshot"))
                with self.assertRaisesRegex(CertusError, "stale-snapshot"):
                    current.run(click)


if __name__ == "__main__":
    unittest.main()
