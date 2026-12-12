#!/usr/bin/env python3
"""
Builds docs/supporters.txt (NAMES ONLY, one per line) from the Buy Me a Coffee API.

 - The token comes only from the BMC_TOKEN environment variable (GitHub Secret). It is never printed or written anywhere.
 - Only a name is published: no amounts, no e-mails, no messages.
 - Every supporter with a visible name appears (set "requireOptIn": true in config.json to list only those who write the
   word "ranking" in the message). Writing   ranking: MyNameInGame   in the message lets a person choose the name shown.
 - manual.txt  = names pinned at the top (in that order);   exclude.txt = names that must never appear.
 - If the API fails or answers with far fewer people than before, the old list is kept (nothing is wiped by a hiccup).

Usage:
  python scripts/update_supporters.py              build the list and write docs/supporters.txt
  python scripts/update_supporters.py --dry-run    show the names that would be written (writes nothing)
  python scripts/update_supporters.py --check-fields   print the NAMES of the fields the API returns (no values), to check the format
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_API = "https://developers.buymeacoffee.com/api/v1"
MAX_PAGES = 200
MAX_CHARS = 40


def load_config():
    cfg = {"requireOptIn": False, "nicknameKeyword": "ranking", "includeSubscriptions": True, "maxNames": 300,
           "output": "docs/supporters.txt", "rates": {}}
    path = os.path.join(ROOT, "config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def parse_entry(line):
    """'Name' or 'Name|count|first|last' (count and dates optional, dates as yyyy-mm-dd) -> dict, or None."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    parts = line.split("|")
    name = clean(parts[0])
    if not name:
        return None
    count = 0
    if len(parts) > 1 and parts[1].strip().isdigit():
        count = max(0, min(999, int(parts[1].strip())))
    def day(i):
        v = parts[i].strip() if len(parts) > i else ""
        return v if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else ""
    return {"name": name, "count": count, "first": day(2), "last": day(3)}


def read_entries(name):
    path = os.path.join(ROOT, name)
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                e = parse_entry(line)
                if e:
                    out.append(e)
    return out


def read_lines(name):
    return [e["name"] for e in read_entries(name)]


def clean(s):
    """Same rules as the mod: no control characters, no < >, trimmed, at most 40 characters."""
    if not isinstance(s, str):
        return ""
    s = re.sub(r"<[^>]*>", "", s)  # rich-text tags disappear with their brackets
    s = "".join(c for c in s if c not in "<>|" and (c == " " or c.isprintable()))
    s = " ".join(s.split())
    return s[:MAX_CHARS].rstrip()


def api_get(base, token, path, params, retries=3):
    url = base + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                                               "User-Agent": "ultimate-qol-supporters"})
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit("The API refused the token (HTTP %d). Create a new one and update the BMC_TOKEN secret." % e.code)
            last = "HTTP %d" % e.code
        except Exception as e:  # network, timeout, bad JSON
            last = type(e).__name__
        time.sleep(2 * (attempt + 1))
    raise SystemExit("API request failed (%s): %s" % (path, last))


def fetch_all(base, token, path, extra=None):
    items = []
    page = 1
    while page <= MAX_PAGES:
        params = dict(extra or {})
        params["page"] = page
        body = api_get(base, token, path, params)
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list) or not data:
            break
        items.extend(x for x in data if isinstance(x, dict))
        last_page = body.get("last_page")
        if isinstance(last_page, int) and page >= last_page:
            break
        if last_page is None and not body.get("next_page_url"):
            break
        page += 1
    return items


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def truthy(v):
    return v in (True, 1, "1", "true", "True")


def parse_date(v):
    if not isinstance(v, str):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(v[:19], fmt)
        except ValueError:
            pass
    return None


def opt_in(note, keyword, require):
    """(agreed, chosen_name). The keyword lets a person choose the name to show ("ranking: Nick");
    it is only REQUIRED to appear when requireOptIn is true. A support without it is included with the name of the support."""
    m = re.search(re.escape(keyword) + r"[ \t]*[:=\-]?[ \t]*([^\r\n]*)", note or "", re.IGNORECASE) if keyword else None
    nick = clean(m.group(1).lstrip("@")) if m else ""
    return (bool(m) if require else True), nick


def is_anonymous(name):
    return not name or name.strip().lower() in ("someone", "anonymous", "anonimo", "anônimo")


def day_of(d):
    return d.strftime("%Y-%m-%d") if d else ""


def add_person(people, name, note, amount, currency, keyword, require, rates, count=1, first=None, last=None):
    agreed, nick = opt_in(note, keyword, require)
    if is_anonymous(name) and not nick:
        return  # we do not know who it is and they did not choose a name
    key = (nick or name).strip().lower() if is_anonymous(name) else name.strip().lower()
    p = people.setdefault(key, {"name": name, "total": 0.0, "agreed": False, "shown": "", "count": 0, "first": None, "last": None})
    p["total"] += amount * num(rates.get(currency), 1.0)
    p["count"] += max(1, int(count))
    if first and (p["first"] is None or first < p["first"]):
        p["first"] = first
    if last and (p["last"] is None or last > p["last"]):
        p["last"] = last
    if agreed:
        p["agreed"] = True
        if nick:
            p["shown"] = nick


def build(base, token, cfg, check_fields=False):
    keyword = cfg.get("nicknameKeyword", "ranking")
    require = bool(cfg.get("requireOptIn", False))
    rates = cfg.get("rates", {}) or {}
    people = {}
    supports = fetch_all(base, token, "/supporters")
    subs = fetch_all(base, token, "/subscriptions", {"status": "all"}) if cfg.get("includeSubscriptions", True) else []
    if check_fields:
        for label, items in (("supporters", supports), ("subscriptions", subs)):
            print("%s: %d items; fields of the first: %s" % (label, len(items), sorted(items[0].keys()) if items else "-"))
        return None, len(supports) + len(subs)
    for s in supports:
        if truthy(s.get("is_refunded")) or truthy(s.get("support_hidden")):
            continue
        name = s.get("payer_name") or s.get("supporter_name") or ""
        coffees = num(s.get("support_coffees"), 1.0)
        amount = coffees * num(s.get("support_coffee_price"), 1.0)
        when = parse_date(s.get("support_created_on"))
        add_person(people, name, s.get("support_note") or "", amount, s.get("support_currency"), keyword, require, rates, 1, when, when)
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    for s in subs:
        if truthy(s.get("subscription_hidden")):
            continue
        name = s.get("payer_name") or ""
        start = parse_date(s.get("subscription_created_on"))
        end = parse_date(s.get("subscription_cancelled_on") or s.get("subscription_canceled_at")) or now
        periods = 1
        if start and end > start:
            days = 365.0 if str(s.get("subscription_duration_type", "month")).lower().startswith("y") else 30.4
            periods = max(1, int((end - start).days / days) + 1)
        amount = periods * num(s.get("subscription_coffee_num"), 1.0) * num(s.get("subscription_coffee_price"), 1.0)
        add_person(people, name, s.get("subscription_message") or "", amount, s.get("subscription_currency"), keyword, require, rates,
                   periods, start, min(end, now))
    ranked = sorted((p for p in people.values() if p["agreed"]), key=lambda p: (-p["total"], p["name"].lower()))
    entries = [{"name": clean(p["shown"] or p["name"]), "count": p["count"], "first": day_of(p["first"]), "last": day_of(p["last"])} for p in ranked]
    return [e for e in entries if e["name"]], len(supports) + len(subs)


def merge(api_entries, cfg):
    """Pinned names first (in the order written), then the ranking of the API. A pinned name that also came from the API
    takes the count and dates of the API when the pinned line has none."""
    exclude = {n.lower() for n in read_lines("exclude.txt")}
    by_api = {e["name"].lower(): e for e in api_entries}
    out, seen = [], set()
    for e in read_entries("manual.txt") + api_entries:
        k = e["name"].lower()
        if k in exclude or k in seen:
            continue
        seen.add(k)
        if not e["count"] and k in by_api:
            e = dict(by_api[k])
        out.append(e)
    return out[: int(cfg.get("maxNames", 300))]


def line_of(e):
    if not e["count"] and not e["first"] and not e["last"]:
        return e["name"]
    return "%s|%d|%s|%s" % (e["name"], e["count"], e["first"], e["last"])


HEADER = ("# Ultimate QOL - supporters list (names only, the first line is the top of the ranking).\n"
          "# Generated by scripts/update_supporters.py. Do not edit: change manual.txt / exclude.txt instead.\n"
          "# Format: Name|contributions|first day|last day  (the order of the lines is the ranking; no amounts are ever written).\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check-fields", action="store_true")
    ap.add_argument("--api-base", default=DEFAULT_API, help="for tests only")
    args = ap.parse_args()
    token = os.environ.get("BMC_TOKEN", "").strip()
    if not token:
        raise SystemExit("BMC_TOKEN is not set (it must be a GitHub Secret / environment variable).")
    cfg = load_config()
    api_entries, raw_count = build(args.api_base, token, cfg, args.check_fields)
    if args.check_fields:
        return
    names = merge(api_entries, cfg)
    out_path = os.path.join(ROOT, cfg.get("output", "docs/supporters.txt"))
    previous = []
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8-sig") as f:
            previous = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    pinned = len(read_entries("manual.txt"))
    # a hiccup must never wipe the list: no data at all, or far fewer people than before, keeps the old file
    if previous and os.environ.get("FORCE") != "1":
        if raw_count == 0 or (len(previous) - pinned >= 6 and len(names) - pinned < (len(previous) - pinned) * 0.5):
            print("The new list is much smaller than the current one (%d -> %d names): kept the old file. "
                  "Run with FORCE=1 if this is intended." % (len(previous), len(names)))
            return
    text = HEADER + "".join(line_of(e) + "\n" for e in names)
    print("%d supports read, %d names in the list." % (raw_count, len(names)))
    if args.dry_run:
        print("\n".join(line_of(e) for e in names))
        return
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    old = open(out_path, encoding="utf-8").read() if os.path.exists(out_path) else None
    if old != text:
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("Wrote", os.path.relpath(out_path, ROOT))
    else:
        print("No change.")


if __name__ == "__main__":
    main()
