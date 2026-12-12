"""Offline test of update_supporters.py against a fake Buy Me a Coffee API (nothing real is contacted)."""
import json, os, shutil, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

SUP = [
    {"payer_name": "Alice", "payer_email": "a@x.com", "support_coffees": 3, "support_coffee_price": 5, "support_note": "ranking: AliceInGame", "support_currency": "USD", "support_created_on": "2026-03-01 10:00:00"},
    {"payer_name": "Bob", "support_coffees": 1, "support_coffee_price": 5, "support_note": "Ranking", "support_currency": "USD"},
    {"payer_name": "Carol", "support_coffees": 10, "support_coffee_price": 5, "support_note": "thanks!", "support_currency": "USD"},          # did not agree
    {"payer_name": "Dave", "support_coffees": 2, "support_coffee_price": 5, "support_note": "ranking", "is_refunded": 1},                       # refunded
    {"payer_name": "Someone", "support_coffees": 4, "support_coffee_price": 5, "support_note": "ranking", "support_currency": "USD"},           # anonymous, no name
    {"payer_name": "Someone", "support_coffees": 1, "support_coffee_price": 5, "support_note": "ranking: <b>Ghost</b>", "support_currency": "USD"},
    {"payer_name": "Alice", "support_coffees": 1, "support_coffee_price": 5, "support_note": "", "support_currency": "USD", "support_created_on": "2026-11-20 09:00:00"},
    {"payer_name": "Eve", "support_coffees": 1, "support_coffee_price": 5, "support_note": "ranking", "support_hidden": 1},                      # hidden
    {"payer_name": "Zed", "support_coffees": 1, "support_coffee_price": 5, "support_note": "ranking", "support_currency": "USD"},
]
SUBS = [{"payer_name": "Frank", "subscription_coffee_num": 1, "subscription_coffee_price": 5, "subscription_created_on": "2026-01-01 10:00:00",
         "subscription_message": "ranking", "subscription_currency": "USD", "subscription_duration_type": "month"}]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if self.headers.get("Authorization") != "Bearer TESTTOKEN":
            self.send_response(401); self.end_headers(); return
        page = int(q.get("page", ["1"])[0]); per = 4
        items = SUP if u.path.endswith("/supporters") else SUBS
        chunk = items[(page - 1) * per: page * per]
        last = max(1, -(-len(items) // per))
        body = json.dumps({"current_page": page, "data": chunk, "last_page": last}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)


def run(root, *args, env=None):
    e = dict(os.environ); e.update(env or {})
    return subprocess.run([sys.executable, os.path.join(root, "scripts", "update_supporters.py"), *args], capture_output=True, text=True, env=e)


def main():
    src = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    srv = HTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    tmp = tempfile.mkdtemp()
    try:
        root = os.path.join(tmp, "r"); shutil.copytree(src, root, ignore=shutil.ignore_patterns(".git", "tests"))
        open(os.path.join(root, "exclude.txt"), "a").write("Zed\n")
        r = run(root, "--api-base", base, env={"BMC_TOKEN": "TESTTOKEN"}); print(r.stdout, r.stderr)
        lines = [l.strip() for l in open(os.path.join(root, "docs", "supporters.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")]
        print("RESULT:", lines)
        out = [l.split("|")[0] for l in lines]
        alice = [l for l in lines if l.startswith("AliceInGame")][0]
        assert alice == "AliceInGame|2|2026-03-01|2026-11-20", alice  # two supports, first and last day, no amount
        assert all(len(l.split("|")) in (1, 4) for l in lines), lines
        # Gumberbunbder (manual) first; AliceInGame (3+1 coffees = 20) > Frank (subscription, ~12 months) vs Bob 5 ...
        assert out[0] == "Gumberbunbder", out
        # everybody with a visible name is listed, no opt-in needed; refunded, hidden, excluded and anonymous-without-name are not
        assert "AliceInGame" in out and "Bob" in out and "Frank" in out and "Ghost" in out and "Carol" in out, out
        assert "Dave" not in out and "Eve" not in out and "Zed" not in out and "Someone" not in out, out
        assert out.index("Carol") < out.index("Bob"), out  # 50 > 5
        assert all("<" not in n and ">" not in n and "@" not in n for n in out), out
        assert "a@x.com" not in open(os.path.join(root, "docs", "supporters.txt"), encoding="utf-8").read()
        # with requireOptIn only the people who wrote the word are listed
        cfg = json.load(open(os.path.join(root, "config.json"))); cfg["requireOptIn"] = True
        json.dump(cfg, open(os.path.join(root, "config.json"), "w"))
        os.remove(os.path.join(root, "docs", "supporters.txt"))
        r = run(root, "--api-base", base, env={"BMC_TOKEN": "TESTTOKEN"})
        out2 = [l.strip().split("|")[0] for l in open(os.path.join(root, "docs", "supporters.txt"), encoding="utf-8") if l.strip() and not l.startswith("#")]
        assert "Carol" not in out2 and "Bob" in out2 and "AliceInGame" in out2, out2
        cfg["requireOptIn"] = False; json.dump(cfg, open(os.path.join(root, "config.json"), "w"))
        run(root, "--api-base", base, env={"BMC_TOKEN": "TESTTOKEN", "FORCE": "1"})
        # token refused
        r = run(root, "--api-base", base, env={"BMC_TOKEN": "WRONG"}); assert r.returncode != 0 and "WRONG" not in (r.stdout + r.stderr), r
        # API without data must not wipe the list
        SUP.clear(); SUBS.clear()
        before = open(os.path.join(root, "docs", "supporters.txt"), encoding="utf-8").read()
        r = run(root, "--api-base", base, env={"BMC_TOKEN": "TESTTOKEN"}); print(r.stdout)
        assert open(os.path.join(root, "docs", "supporters.txt"), encoding="utf-8").read() == before
        print("ALL OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
