# partsfinds_crawl.py
"""
Runner / CLI for crawling PartsFinds.

- Default --delay is 0.0 for fastest run.
- Injects PARTSFINDS_COOKIES into requests.Session when available.
- Keeps progress & cache behavior.
- WARNING: running with no delay increases risk of WAF/Cloudflare blocks.
"""
import argparse
import csv
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from getpass import getpass
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin

# dependency check (requests, bs4, lxml must be installed)
def check_dependencies():
    missing = []
    try:
        import requests  # noqa: F401
    except Exception:
        missing.append("requests")
    try:
        import bs4  # noqa: F401
    except Exception:
        missing.append("beautifulsoup4")
    try:
        import lxml  # noqa: F401
    except Exception:
        missing.append("lxml")
    if missing:
        print("Missing dependencies:", ", ".join(missing))
        print("Install them with: pip install " + " ".join(missing))
        sys.exit(1)

check_dependencies()

import requests  # used for exceptions and fallback requests
from requests.exceptions import ReadTimeout, ConnectionError

from partsfinds_client import PartsFindsClient, CACHE_FILENAME, PROGRESS_FILENAME, dump_debug_response  # type: ignore

LOG = logging.getLogger("partsfinds_crawl")
LOG.setLevel(logging.INFO)
ch = logging.StreamHandler(sys.stdout)
ch.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
LOG.addHandler(ch)


def load_progress(filename: str = PROGRESS_FILENAME) -> Dict[str, Any]:
    try:
        with open(filename, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        # structure: {"pending": [], "processing": [], "done": []}
        return {"pending": [], "processing": [], "done": []}


def save_progress(progress: Dict[str, Any], filename: str = PROGRESS_FILENAME):
    with open(filename, "w", encoding="utf-8") as fh:
        json.dump(progress, fh, ensure_ascii=False, indent=2)


def read_proxies_file(path: str) -> List[str]:
    lines = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for l in fh:
                s = l.strip()
                if s:
                    lines.append(s)
    except Exception:
        LOG.warning("Could not read proxies file: %s", path)
    return lines


def make_requests_proxy_dict(proxy_line: str) -> Dict[str, str]:
    if "@" in proxy_line:
        creds, host = proxy_line.split("@", 1)
        proxy = f"http://{creds}@{host}"
    else:
        proxy = f"http://{proxy_line}"
    return {"http": proxy, "https": proxy}


def write_csv_row(output_dir: str, manufacturer: str, row: Dict[str, Any]):
    os.makedirs(output_dir, exist_ok=True)
    manufacturer_safe = (manufacturer or "UNKNOWN").replace(" ", "_").upper()
    filename = os.path.join(output_dir, f"partsfinds_{manufacturer_safe}_.csv")
    file_exists = os.path.exists(filename)
    columns = [
        "part_number_input", "normalized_part_number", "partsfinds_title", "partsfinds_url",
        "replace_part_numbers", "manufacturer", "model", "year_from", "year_to", "fitment_confidence",
        "fetched_at", "raw_compatibility_text", "part_type", "notes", "needs_ocr"
    ]
    with open(filename, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        if not file_exists:
            writer.writeheader()
        row_out = {}
        for c in columns:
            v = row.get(c)
            if isinstance(v, (list, dict)):
                row_out[c] = json.dumps(v, ensure_ascii=False)
            else:
                row_out[c] = "" if v is None else v
        writer.writerow(row_out)


def worker_fetch_parse(url: str, client: PartsFindsClient, retries: int, delay: float, proxies_cycle: Optional[List[str]] = None) -> Dict[str, Any]:
    attempt = 0
    last_exc = None
    while attempt <= retries:
        try:
            kwargs = {}
            if proxies_cycle:
                proxy_line = proxies_cycle[attempt % len(proxies_cycle)]
                kwargs["proxies"] = make_requests_proxy_dict(proxy_line)
            # prefer client._get if it supports timeout
            try:
                r = client._get(url, timeout=60, **kwargs)  # try giving timeout
            except TypeError:
                # client._get doesn't accept timeout
                r = client._get(url, **kwargs)
            except Exception as e:
                # fallback to session.get (explicit timeout)
                LOG.debug("client._get raised, falling back to session.get: %s", e)
                r = client.session.get(url, timeout=60, **kwargs)

            if not hasattr(r, "status_code"):
                raise Exception("Invalid response object")

            if r.status_code != 200:
                LOG.warning("Non-200 status %s for %s", r.status_code, url)
                try:
                    dump_debug_response(url.replace("/", "_"), r)
                except Exception:
                    LOG.debug("Could not dump debug response for %s", url)
                if r.status_code in (403, 429):
                    return {"url": url, "notes": ["blocked"], "blocked": True}
                last_exc = Exception(f"status {r.status_code}")
            else:
                # small heuristic for challenge pages
                body = (r.text or "").lower()
                if "captcha" in body or "verify" in body or "please enable javascript" in body or "cf-chl-bypass" in body:
                    LOG.warning("Blocked/challenge detected for %s (heuristic).", url)
                    try:
                        dump_debug_response(url.replace("/", "_"), r)
                    except Exception:
                        pass
                    return {"url": url, "notes": ["blocked"], "blocked": True}
                parsed = client.parse_product_page(r.text, url)
                parsed["url"] = url
                return parsed
        except (ReadTimeout, ConnectionError) as e:
            last_exc = e
            LOG.warning("Network timeout/connection error fetching %s (attempt %s/%s): %s", url, attempt + 1, retries, e)
        except Exception as e:
            last_exc = e
            LOG.debug("Worker fetch error: %s (attempt %s)", e, attempt)
        attempt += 1
        backoff = (2 ** (attempt - 1))
        # NOTE: delay may be 0.0 for fastest execution; backoff*delay will be 0 if delay==0
        time.sleep(backoff * delay)
    LOG.error("Failed to fetch %s after %s attempts: %s", url, retries, last_exc)
    return {"url": url, "notes": ["failed", "timeout" if isinstance(last_exc, (ReadTimeout, ConnectionError)) else "failed"], "failed": True}


def gather_product_links_from_brand(client: PartsFindsClient, brand: str, per_page_retries: int = 3, max_consecutive_page_errors: int = 5) -> List[str]:
    links = []
    page = 1
    consecutive_errors = 0
    while True:
        success = False
        last_exc = None
        for attempt in range(per_page_retries):
            try:
                # client.search_brand_page should return (response, soup)
                resp, soup = client.search_brand_page(brand=brand, page=page)
                success = True
                break
            except Exception as e:
                last_exc = e
                LOG.warning("Error fetching brand page %s (attempt %s/%s): %s", page, attempt + 1, per_page_retries, e)
                time.sleep(1 * (attempt + 1))

        if not success:
            consecutive_errors += 1
            LOG.warning("Failed to fetch page %s after %s attempts (consecutive_errors=%s). Last error: %s", page, per_page_retries, consecutive_errors, last_exc)
            if consecutive_errors >= max_consecutive_page_errors:
                LOG.error("Too many consecutive errors while gathering pages; stopping at page %s", page)
                break
            page += 1
            continue

        consecutive_errors = 0

        page_links = client._extract_product_links_from_listing(soup)
        normalized = []
        for href in page_links:
            if not href:
                continue
            # skip query-only links early
            if isinstance(href, str) and href.strip().startswith("?"):
                continue
            full = href if href.startswith("http") else urljoin(client.BASE, href)
            if "add-to-cart" in str(full).lower():
                continue
            normalized.append(full)

        if not normalized:
            LOG.debug("No links found on page %s; stopping", page)
            break

        links.extend(normalized)
        LOG.info("Found %s product links on page %s for brand %s", len(normalized), page, brand)

        # guarda progreso parcial inmediatamente (para no perder todo si falla)
        try:
            p = load_progress()
            p.setdefault("pending", [])
            p.setdefault("processing", [])
            p.setdefault("done", [])
            for l in normalized:
                if l not in p["pending"] and l not in p.get("processing", []) and l not in p.get("done", []):
                    p["pending"].append(l)
            save_progress(p)
        except Exception:
            LOG.debug("Could not save partial progress after page %s", page)

        # detección conservadora de fin de paginación
        if not soup.select_one("a.next, .pagination a.next, li-next, .page-numbers .next"):
            if len(normalized) < 10:
                break
        page += 1

    return links


def main():
    parser = argparse.ArgumentParser(description="PartsFinds crawler")
    parser.add_argument("--login-user", help="PartsFinds username (optional; will prompt if not set)")
    parser.add_argument("--login-pass", help="PartsFinds password (avoid putting in CLI; will prompt if not set)", default=None)
    parser.add_argument("--output-dir", default="./partsfinds_output")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--delay", type=float, default=0.0, help="delay per worker base in seconds (default 0.0 for fastest)")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--proxies-file", help="Optional proxies file (one per line host:port or user:pass@host:port)")
    parser.add_argument("--start-brand", default="chery")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--full-run", action="store_true")
    parser.add_argument("--debug-parse", action="store_true", help="Enable DEBUG logging for parse results")
    args = parser.parse_args()

    if args.debug_parse:
        LOG.setLevel(logging.DEBUG)
        LOG.debug("Debug parse logging enabled")

    cookies_env = os.environ.get("PARTSFINDS_COOKIES")
    if cookies_env:
        LOG.info("PARTSFINDS_COOKIES detected in environment — will use cookie-based session (skip interactive login if no credentials provided).")

    username = args.login_user or os.environ.get("PARTSFINDS_USER")
    password = args.login_pass or os.environ.get("PARTSFINDS_PASS")
    if not username and not cookies_env:
        username = input("PartsFinds username: ").strip()
    if not password and not cookies_env:
        password = getpass("PartsFinds password (input hidden): ")

    proxies_cycle = None
    if args.proxies_file:
        proxy_lines = read_proxies_file(args.proxies_file)
        if proxy_lines:
            proxies_cycle = proxy_lines
            LOG.info("Loaded %s proxies", len(proxy_lines))

    client_proxies = make_requests_proxy_dict(proxies_cycle[0]) if proxies_cycle else None
    client = PartsFindsClient(proxies=client_proxies)

    # Inject PARTSFINDS_COOKIES into client.session if present
    if cookies_env:
        try:
            injected = 0
            for p in [x.strip() for x in cookies_env.split(";") if x.strip()]:
                if "=" in p:
                    k, v = p.split("=", 1)
                    client.session.cookies.set(k.strip(), v.strip(), domain="www.partsfinds.com")
                    injected += 1
            LOG.info("Injected %s cookies into client.session from PARTSFINDS_COOKIES.", injected)
        except Exception:
            LOG.exception("Failed to inject PARTSFINDS_COOKIES into client.session.")

    if cookies_env and not username:
        LOG.info("Using cookie-only mode; skipping interactive login.")
    else:
        try:
            logged = client.login(username, password)
            if not logged:
                LOG.warning("Login did not appear to succeed; proceeding with session as-is.")
        except Exception:
            LOG.exception("Login attempt failed; proceeding with session as-is.")

    progress = load_progress()
    if args.resume:
        LOG.info("Resuming crawl using progress file.")
    else:
        progress = {"pending": [], "processing": [], "done": []}
        LOG.info("Gathering product links for brand %s ...", args.start_brand)
        links = gather_product_links_from_brand(client, args.start_brand)
        LOG.info("Seeded %s links for brand %s", len(links), args.start_brand)
        # if gather saved partials, load the progress file to avoid overwrite
        saved = load_progress()
        if saved and saved.get("pending"):
            progress = saved
        else:
            progress["pending"] = links
            save_progress(progress)

    concurrency = max(1, args.concurrency)
    LOG.info("Starting worker pool with concurrency=%s", concurrency)
    with ThreadPoolExecutor(max_workers=concurrency) as exe:
        futures = {}
        try:
            while progress["pending"]:
                to_process = []
                for _ in range(min(len(progress["pending"]), concurrency)):
                    url = progress["pending"].pop(0)
                    progress["processing"].append(url)
                    to_process.append(url)
                save_progress(progress)
                for url in to_process:
                    fut = exe.submit(worker_fetch_parse, url, client, args.retries, args.delay, proxies_cycle)
                    futures[fut] = url
                for fut in as_completed(list(futures.keys())):
                    url = futures.pop(fut)
                    try:
                        res = fut.result()
                    except Exception as e:
                        res = {"url": url, "notes": ["exception"], "exception": str(e)}
                    # Skip writing rows for blocked/failed items
                    notes = res.get("notes", [])
                    # normalize notes to string for easy checks
                    notes_str = ""
                    if isinstance(notes, list):
                        notes_str = " ".join(notes).lower()
                    elif isinstance(notes, str):
                        notes_str = notes.lower()
                    # build URL out
                    url_out = (res.get("partsfinds_url") or res.get("url") or "")
                    if isinstance(url_out, str):
                        url_out = url_out.strip()
                    # Skip if blocked/failed or url is query-only
                    if ("blocked" in notes_str) or ("failed" in notes_str) or (not isinstance(url_out, str)) or (not url_out.lower().startswith("http")):
                        LOG.info("Skipping write for %s (notes=%s, url=%s)", url, notes_str, url_out)
                        # still update progress and cache if helpful
                        if res.get("normalized_part_number"):
                            try:
                                client.set_cached(res.get("normalized_part_number"), res)
                            except Exception:
                                pass
                        if url in progress["processing"]:
                            progress["processing"].remove(url)
                        progress["done"].append(url)
                        save_progress(progress)
                        continue

                    # Debug: show parse result
                    LOG.debug("Parse result for %s: %s", url, json.dumps(res, ensure_ascii=False))

                    # Determine part_input
                    part_input = None
                    if res.get("replace_part_numbers"):
                        rp = res.get("replace_part_numbers")
                        if isinstance(rp, list) and rp:
                            part_input = rp[0]
                        elif isinstance(rp, str) and rp:
                            part_input = rp
                    if not part_input and res.get("partsfinds_title"):
                        import re as _re
                        m = _re.search(r"([A-Z0-9\-\s]{3,})", (res.get("partsfinds_title") or "").upper())
                        if m:
                            part_input = m.group(1).strip()
                    normalized = client.normalize_part_number(part_input or "")

                    # Heuristic: mark needs_ocr if page indicates image-based compat (client provides detect_needs_ocr)
                    needs_ocr = False
                    try:
                        if hasattr(client, "detect_needs_ocr"):
                            needs_ocr = client.detect_needs_ocr(res.get("raw_compatibility_text") or "")
                    except Exception:
                        needs_ocr = False

                    row = {
                        "part_number_input": part_input or "",
                        "normalized_part_number": normalized,
                        "partsfinds_title": res.get("partsfinds_title"),
                        "partsfinds_url": url_out,
                        "replace_part_numbers": res.get("replace_part_numbers", []),
                        "manufacturer": res.get("manufacturer") or args.start_brand,
                        "model": res.get("model"),
                        "year_from": res.get("year_from"),
                        "year_to": res.get("year_to"),
                        "fitment_confidence": res.get("fitment_confidence", 0.0),
                        "fetched_at": res.get("fetched_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "raw_compatibility_text": res.get("raw_compatibility_text"),
                        "part_type": res.get("part_type"),
                        "notes": res.get("notes", []),
                        "needs_ocr": needs_ocr
                    }
                    manufacturer_out = (row["manufacturer"] or args.start_brand).replace(" ", "_").upper()
                    write_csv_row(args.output_dir, manufacturer_out, row)

                    # print/log useful result immediately (streaming)
                    if normalized:
                        LOG.info("FOUND: %s <- %s", normalized, url_out)
                    elif part_input:
                        LOG.info("FOUND (un-normalized): %s <- %s", part_input, url_out)

                    if normalized:
                        try:
                            client.set_cached(normalized, res)
                        except Exception:
                            LOG.debug("Failed to set cache for %s", normalized)
                    if url in progress["processing"]:
                        progress["processing"].remove(url)
                    progress["done"].append(url)
                    save_progress(progress)
                    LOG.info("Processed %s -> %s", url, normalized or "no-part")
                    # no delay here for speed
        except KeyboardInterrupt:
            LOG.warning("Interrupted by user; saving progress.")
            save_progress(progress)
        except Exception:
            LOG.exception("Unexpected error in main loop; saving progress.")
            save_progress(progress)

    LOG.info("Crawl finished. Processed %s items.", len(progress["done"]))
    save_progress(progress)


if __name__ == "__main__":
    main()