# Price tracker (demo)
Demo built against books.toscrape.com, a public scraping practice site.

## Setup
    pip install -r requirements.txt
    python tracker.py

## Products
Edit `products.csv`: `product_id`, `url`, `match_text`. `match_text` lists text that must appear in the
product title (separate several with `|`, e.g. `Gloves|Box of 100`); otherwise the row is VARIANT_MISMATCH.

## Output
`output/price_history.csv` (all runs), `output/run_<id>.csv` (one run), `output/tracker.log`.

## Statuses
OK, PRICE_MISSING, VARIANT_MISMATCH, LAYOUT_CHANGED, NOT_FOUND, REQUEST_FAILED, NOT_PERMITTED,
BLOCKED, SKIPPED_AFTER_BLOCK. A block stops further requests to that site; the tool does not bypass it.

## Scheduling
- GitHub Actions: edit the cron line in `.github/workflows/track.yml`.
- Linux cron: `30 9 * * 1,3,5 cd /path/to/tracker && python3 tracker.py`
- Windows Task Scheduler: weekly task running `python tracker.py`, "Start in" set to this folder.

## Tests
    python test_tracker.py
