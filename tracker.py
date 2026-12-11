"""Price tracker demo. Runs against a public practice site; each real portal needs its own extractor."""
import argparse, csv, logging, re, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

FIELDS = ["run_id", "product_id", "url", "match_text", "product_name",
          "collected_at_utc", "price", "currency", "status", "detail"]
USER_AGENT = "PriceTrackerDemo/1.0"
CURRENCIES = {"£": "GBP", "€": "EUR", "₹": "INR", "$": "USD"}


def result(status, detail="", name="", price="", currency=""):
    return dict(status=status, detail=detail, product_name=name, price=price, currency=currency)


def extract(html, match_text):
    """Site-specific part: replace the selectors (or call an approved API) per portal."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("div.product_main h1")
    if not title:
        return result("LAYOUT_CHANGED", "product title not found")
    name = title.get_text(strip=True)
    wanted = [t.strip() for t in match_text.split("|") if t.strip()]
    missing = [t for t in wanted if t.lower() not in name.lower()]
    if missing:
        return result("VARIANT_MISMATCH", f"not in title: {missing}", name)
    tag = soup.select_one("div.product_main p.price_color")
    found = re.search(r"([£€₹$])\s*([\d,]+\.?\d*)", tag.get_text()) if tag else None
    if not found:
        return result("PRICE_MISSING", "no readable price", name)
    return result("OK", name=name, price=found[2].replace(",", ""), currency=CURRENCIES[found[1]])


def allowed_by_robots(session, url, cache):
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    if root not in cache:
        r = session.get(root + "/robots.txt", timeout=20)
        if r.status_code not in (200, 404):
            return False  # cannot confirm permission
        parser = RobotFileParser()
        parser.parse(r.text.splitlines() if r.status_code == 200 else [])
        cache[root] = parser
    return cache[root].can_fetch(USER_AGENT, url)


def check(session, row, robots, retries=2, wait=5):
    url = row["url"]
    for attempt in range(retries + 1):
        try:
            if not allowed_by_robots(session, url, robots):
                return result("NOT_PERMITTED", "robots.txt disallows or is unavailable")
            r = session.get(url, timeout=20)
        except requests.RequestException as e:
            error = result("REQUEST_FAILED", type(e).__name__)
        else:
            # A block is a stop signal: no retries, no workarounds.
            if r.status_code in (401, 403, 429) or "cf-mitigated" in r.headers:
                return result("BLOCKED", f"HTTP {r.status_code}")
            if r.status_code == 404:
                return result("NOT_FOUND", "HTTP 404")
            if r.ok:
                return extract(r.content, row.get("match_text") or "")
            error = result("REQUEST_FAILED", f"HTTP {r.status_code}")
        if attempt < retries:
            time.sleep(wait)
    return error


def append_csv(path, rows):
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        writer.writerows(rows)


def run(products="products.csv", out="output", delay=3, wait=5):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(out / "tracker.log"), logging.StreamHandler()],
                        force=True)
    with open(products, newline="", encoding="utf-8-sig") as f:
        items = list(csv.DictReader(f))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    robots, blocked_hosts, rows = {}, set(), []
    for item in items:
        host = urlsplit(item["url"]).netloc
        if host in blocked_hosts:
            res = result("SKIPPED_AFTER_BLOCK", "site blocked an earlier request")
        else:
            res = check(session, item, robots, wait=wait)
            time.sleep(delay)
        if res["status"] == "BLOCKED":
            blocked_hosts.add(host)
        row = {"run_id": run_id, "product_id": item["product_id"], "url": item["url"],
               "match_text": item.get("match_text", ""),
               "collected_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **res}
        rows.append(row)
        level = logging.INFO if res["status"] == "OK" else logging.WARNING
        logging.log(level, "%s %s %s %s", item["product_id"], res["status"], res["price"], res["detail"])
    append_csv(out / "price_history.csv", rows)
    append_csv(out / f"run_{run_id}.csv", rows)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", default="products.csv")
    ap.add_argument("--out", default="output")
    args = ap.parse_args()
    rows = run(args.products, args.out)
    raise SystemExit(0 if all(r["status"] == "OK" for r in rows) else 1)
