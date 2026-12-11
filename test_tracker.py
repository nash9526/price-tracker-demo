"""Offline tests against site."""
import tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tracker

def page(title, price):
    return f'<meta charset="utf-8"><div class="product_main"><h1>{title}</h1>{price}</div>'

PAGES = {"/ok": (200, page("Gloves Box of 100", '<p class="price_color">£12.50</p>')),
         "/noprice": (200, page("Gloves Box of 100", "")),
         "/blocked": (403, "denied")}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = PAGES.get(self.path, (404, ""))
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body.encode())
    def log_message(self, *a):
        pass

class TrackerTest(unittest.TestCase):
    def test_statuses_and_history(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        cases = [("/ok", "Box of 100"), ("/ok", "Box of 50"), ("/noprice", ""),
                 ("/gone", ""), ("/blocked", ""), ("/ok", "")]
        with tempfile.TemporaryDirectory() as d:
            products = Path(d, "p.csv")
            products.write_text("product_id,url,match_text\n" + "".join(
                f"{i},{base}{p},{m}\n" for i, (p, m) in enumerate(cases)))
            rows = tracker.run(products, d, delay=0, wait=0)
            tracker.run(products, d, delay=0, wait=0)
            tracker.logging.shutdown()
            history = Path(d, "price_history.csv").read_text(encoding="utf-8-sig").splitlines()
        server.shutdown()
        server.server_close()
        self.assertEqual([r["status"] for r in rows], ["OK", "VARIANT_MISMATCH", "PRICE_MISSING",
                         "NOT_FOUND", "BLOCKED", "SKIPPED_AFTER_BLOCK"])
        self.assertEqual((rows[0]["price"], rows[0]["currency"]), ("12.50", "GBP"))
        self.assertEqual(len(history), 13)

if __name__ == "__main__":
    unittest.main()
