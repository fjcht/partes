# partsfinds_client.py
"""
PartsFinds client library.

- login(username, password): authenticate and keep requests.Session
- normalize_part_number(part_number): normalization heuristics
- generate_part_variants(normalized): simple variant generator
- search_by_brand_category(brand, category, page): returns listing HTML or parsed list
- search_by_part_number(part_number): attempt to find product page(s)
- parse_product_page(html, url): parse compatibilities, variants, metadata
- detect_needs_ocr(soup): heuristics to detect compat table in image
- cache API: load_cache, save_cache, get_cached, set_cached
"""
import re
import json
import time
import logging
import os
import pathlib
from typing import Optional, Dict, Any, List, Tuple
from urllib.parse import urljoin, urlparse, urlencode
import requests
from bs4 import BeautifulSoup

LOG = logging.getLogger(__name__)
LOG.addHandler(logging.NullHandler())

CACHE_FILENAME = "partsfinds_cache.json"
PROGRESS_FILENAME = "partsfinds_progress.json"
DEBUG_DIR = pathlib.Path("./debug_responses")
DEBUG_DIR.mkdir(parents=True, exist_ok=True)
IMAGES_DIR = pathlib.Path("./partsfinds_output/images")
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": "https://www.partsfinds.com/",
}

PART_TYPE_KEYWORDS = [
    "sensor", "coil", "tie rod", "ball joint", "radiator", "pump", "filter",
    "alternator", "starter", "clutch", "brake pad", "shock", "strut", "bearing",
    "gasket", "module", "control", "hose", "mount"
]

# Try to import OCR helper if present
OCR_ENABLED = False
try:
    from partsfinds_ocr import extract_compat_from_image_url  # type: ignore
    OCR_ENABLED = True
except Exception:
    OCR_ENABLED = False
    LOG.debug("partsfinds_ocr not available; OCR disabled.")


def load_cookies_from_env(session: requests.Session, domain: str = "www.partsfinds.com"):
    """
    Read PARTSFINDS_COOKIES (format: 'name1=value1; name2=value2') or
    PARTSFINDS_COOKIE_NAME / PARTSFINDS_COOKIE_VALUE and inject into session.cookies.
    """
    raw = os.getenv("PARTSFINDS_COOKIES", "").strip()
    single_name = os.getenv("PARTSFINDS_COOKIE_NAME")
    single_value = os.getenv("PARTSFINDS_COOKIE_VALUE")
    if single_name and single_value:
        try:
            session.cookies.set(single_name, single_value, domain=domain)
        except Exception:
            LOG.exception("Failed to set single cookie from env")
    if raw:
        parts = re.split(r';\s*', raw)
        for p in parts:
            if '=' in p:
                name, val = p.split('=', 1)
                name = name.strip()
                val = val.strip()
                if name and val:
                    try:
                        session.cookies.set(name, val, domain=domain)
                    except Exception:
                        LOG.exception("Failed to set cookie %s", name)
    # Optionally print the loaded cookie names for verification (not values)
    try:
        cookie_names = [c.name for c in session.cookies]
        LOG.info("Loaded cookies from env: %s", cookie_names)
    except Exception:
        pass


def dump_debug_response(product_id_or_slug: str, response: requests.Response):
    """
    Save headers + body for debugging when a response looks blocked or parsing fails.
    """
    try:
        ts = int(time.time())
        safe_name = re.sub(r"[^A-Za-z0-9_\-\.]", "_", str(product_id_or_slug))[:80]
        fname = DEBUG_DIR / f"{safe_name}_{ts}.html"
        hdrs = {}
        for k, v in response.headers.items():
            hdrs[k] = v
        with open(fname, "wb") as fh:
            fh.write(b"<!-- HEADERS:\n")
            fh.write(json.dumps(hdrs, indent=2).encode("utf-8"))
            fh.write(b"\n-->\n")
            fh.write(response.content or b"")
        LOG.info("Saved debug response: %s", fname)
    except Exception:
        LOG.exception("Failed to dump debug response for %s", product_id_or_slug)


def _is_valid_product_link(href: str) -> bool:
    if not href or not isinstance(href, str):
        return False
    href = href.strip()
    lower = href.lower()
    # avoid add-to-cart links, mailto, tel, javascript
    if "add-to-cart" in lower:
        return False
    if lower.startswith("javascript:") or lower.startswith("mailto:") or lower.startswith("tel:"):
        return False
    # avoid fragments only
    if href.startswith("#"):
        return False
    return True


class PartsFindsClient:
    BASE = "https://www.partsfinds.com/"

    def __init__(self,
                 session: Optional[requests.Session] = None,
                 proxies: Optional[Dict[str, str]] = None,
                 cache_filename: str = CACHE_FILENAME):
        self.session = session or requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.proxies = proxies or {}
        self.session.proxies.update(self.proxies)
        self.cache_filename = cache_filename
        self._cache = self.load_cache()

        # Load cookies from environment automatically (if provided)
        try:
            load_cookies_from_env(self.session, domain=urlparse(self.BASE).hostname or "www.partsfinds.com")
        except Exception:
            LOG.exception("Error loading cookies from environment during client init.")

        # Optional Tesseract path override via env (for Windows)
        tesseract_cmd = os.getenv("TESSERACT_CMD")
        if tesseract_cmd:
            try:
                import pytesseract
                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd  # type: ignore
                LOG.info("Set pytesseract command from TESSERACT_CMD")
            except Exception:
                LOG.exception("Failed to set pytesseract.tesseract_cmd")

    # -------------------------
    # Authentication / Session
    # -------------------------
    def login(self, username: str, password: str) -> bool:
        """
        Log in to PartsFinds. Returns True if login appears successful.
        This function performs the standard WP login flow used by site (form submit).
        """
        login_url = urljoin(self.BASE, "wp-login.php")
        try:
            # first GET to fetch cookies and any nonce if present
            r = self.session.get(login_url, timeout=30)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "lxml")
            # locate any hidden inputs (like redirect_to, test cookie)
            payload = {"log": username, "pwd": password, "rememberme": "forever", "wp-submit": "Log In"}
            hidden_inputs = soup.find_all("input", type="hidden")
            for i in hidden_inputs:
                name = i.get("name")
                value = i.get("value", "")
                if name and name not in payload:
                    payload[name] = value
            post = self.session.post(login_url, data=payload, timeout=30)
            # heuristic: after login successful, /my-account/ or wordpress_logged_in cookie exists
            if any(k.startswith("wordpress_logged_in") for k in self.session.cookies.keys()):
                LOG.info("Login appears successful (wordpress_logged_in cookie present).")
                return True
            # fallback: check redirect or page contents
            if "log out" in post.text.lower() or "my-account" in post.text.lower():
                LOG.info("Login appears successful (page content heuristic).")
                return True
            LOG.warning("Login did not produce wordpress_logged_in cookie; may have failed.")
            return False
        except Exception:
            LOG.exception("Login error")
            return False

    # -------------------------
    # Caching helpers
    # -------------------------
    def load_cache(self) -> Dict[str, Any]:
        try:
            with open(self.cache_filename, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def save_cache(self):
        with open(self.cache_filename, "w", encoding="utf-8") as fh:
            json.dump(self._cache, fh, ensure_ascii=False, indent=2)

    def get_cached(self, normalized_part: str) -> Optional[Dict[str, Any]]:
        return self._cache.get(normalized_part)

    def set_cached(self, normalized_part: str, data: Dict[str, Any]):
        data["_fetched_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._cache[normalized_part] = data
        self.save_cache()

    # -------------------------
    # Normalization & variants
    # -------------------------
    @staticmethod
    def normalize_part_number(part_number: str) -> str:
        if not part_number:
            return ""
        s = part_number.upper()
        # remove common noise characters
        s = re.sub(r"[^A-Z0-9]", "", s)
        # strip leading zeros? keep as-is to avoid false matches
        return s

    @staticmethod
    def generate_part_variants(normalized: str) -> List[str]:
        # basic variants: with/without dash, with space etc.
        if not normalized:
            return []
        variants = {normalized}
        # Try inserting dash after alpha prefix digits suffix (e.g., ABC123 -> ABC-123)
        m = re.match(r"^([A-Z]+)(\d+)$", normalized)
        if m:
            variants.add(f"{m.group(1)}-{m.group(2)}")
            variants.add(f"{m.group(1)} {m.group(2)}")
        # also variants with leading zeros variations (simple)
        if normalized.isdigit():
            variants.add(str(int(normalized)))
        return list(variants)

    # -------------------------
    # Search / index
    # -------------------------
    def _get(self, url: str, **kwargs) -> requests.Response:
        kwargs.setdefault("timeout", 30)
        try:
            r = self.session.get(url, **kwargs)
            return r
        except Exception:
            raise

    def search_brand_page(self, brand: str, category: Optional[str] = None, page: int = 1) -> Tuple[str, BeautifulSoup]:
        """
        Return listing HTML and soup for a brand (and optional category) page.
        Example brand seed: /shop-2/?filter_make=chery
        """
        params = {"filter_make": brand.lower()}
        if category:
            # category mapping might be via filter_category param - try common patterns
            params["filter_category"] = category
        if page and page > 1:
            params["paged"] = page
        url = urljoin(self.BASE, "shop-2/") + ("?" + urlencode(params))
        r = self._get(url)
        if r.status_code != 200:
            LOG.warning("Brand page returned %s for %s", r.status_code, url)
        soup = BeautifulSoup(r.text, "lxml")
        return r.text, soup

    def search_by_part_number(self, part_number: str) -> List[str]:
        """
        Try to find product pages searching the site for a part number.
        This uses site search or product listing heuristics. Return list of product URLs.
        """
        normalized = self.normalize_part_number(part_number)
        # If cache exists return quickly
        cached = self.get_cached(normalized)
        if cached and cached.get("product_urls"):
            return cached["product_urls"]
        # try site search URL (if present)
        search_url = urljoin(self.BASE, "shop-2/?s=" + part_number)
        r = self._get(search_url)
        soup = BeautifulSoup(r.text, "lxml")
        product_urls = self._extract_product_links_from_listing(soup)
        # Save partial cache
        self.set_cached(normalized, {"input": part_number, "product_urls": product_urls})
        return product_urls

    # -------------------------
    # Parsing helpers
    # -------------------------
    def _extract_product_links_from_listing(self, soup: BeautifulSoup) -> List[str]:
        links = []
        # common pattern: product loop with anchor tags to product pages
        selectors = [
            "a.woocommerce-LoopProduct-link",
            "a.product-title",
            "div.product a",
            "a[rel='bookmark']",
        ]
        for sel in selectors:
            for a in soup.select(sel):
                href = a.get("href")
                if not href:
                    continue
                if not _is_valid_product_link(href):
                    continue
                # normalize relative -> absolute
                full = href if href.startswith("http") else urljoin(self.BASE, href)
                links.append(full)
        # fallback: any product item anchor
        if not links:
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if not _is_valid_product_link(href):
                    continue
                if "/product/" in href or "/shop/" in href or (href.startswith(self.BASE) and "product" in href):
                    full = href if href.startswith("http") else urljoin(self.BASE, href)
                    links.append(full)
        # dedupe preserve order
        return list(dict.fromkeys(links))

    def parse_product_page(self, html: str, url: str) -> Dict[str, Any]:
        """
        Parse a product page and extract:
        - partsfinds_title
        - partsfinds_url
        - replace_part_numbers (alternatives)
        - manufacturer, model, year_from, year_to, fitment_confidence
        - raw_compatibility_text
        - part_type
        - notes
        """
        soup = BeautifulSoup(html, "lxml")
        out: Dict[str, Any] = {
            "partsfinds_title": None,
            "partsfinds_url": url,
            "replace_part_numbers": [],
            "manufacturer": None,
            "model": None,
            "year_from": None,
            "year_to": None,
            "fitment_confidence": 0.0,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "raw_compatibility_text": None,
            "part_type": None,
            "notes": []
        }
        # title
        title_tag = soup.find(["h1", "h2"], class_=re.compile("product[-_ ]*title", re.I)) or soup.find("h1")
        if title_tag:
            out["partsfinds_title"] = title_tag.get_text(strip=True)
        else:
            out["partsfinds_title"] = soup.title.string.strip() if soup.title else None

        # find part numbers in page (alternatives)
        text = soup.get_text(" ", strip=True)
        # a simple regex for part numbers: alnum combos with digits
        found = re.findall(r"\b[A-Z0-9]{2,}\-\d{1,}\b|\b[A-Z0-9]{3,}\d{2,}\b", text.upper())
        out["replace_part_numbers"] = list(dict.fromkeys(found))[:20]

        # compatibility extraction heuristics:
        compat_html = None
        compat_section = soup.find(lambda tag: tag.name in ["div", "section", "table"]
                                  and (("compat" in " ".join(tag.get("class", [])).lower())
                                       or ("fitment" in " ".join(tag.get("class", [])).lower())
                                       or ("vehicle" in " ".join(tag.get("class", [])).lower())))
        # Also attempt common id selectors or known image id
        if not compat_section:
            compat_section = soup.find(id=re.compile("compat|fitment|vehicle", re.I))

        if compat_section:
            compat_html = str(compat_section)
            # If the compat section contains an image, prefer the image url for OCR
            img = compat_section.find("img")
            if img and img.get("src"):
                image_src = img.get("src")
                # normalize to absolute URL
                image_url = image_src if image_src.startswith("http") else urljoin(self.BASE, image_src)
                out["raw_compatibility_text"] = image_url
                # mark that OCR is needed and attempt to run OCR if available
                out["notes"].append("compat_image")
                if OCR_ENABLED:
                    try:
                        rows, meta = extract_compat_from_image_url(self.session, image_url,
                                                                  out_image_dir=str(IMAGES_DIR))
                        # meta may contain needs_ocr, mean_conf etc.
                        if meta.get("needs_ocr") or meta.get("mean_confidence", 0) < 45:
                            out["notes"].append("needs_ocr")
                        else:
                            # try to infer manufacturer/model/year from rows (if structured)
                            # rows is expected list[dict] with keys manufacturer, model, year_from, year_to
                            if rows:
                                # pick first match heuristics
                                first = rows[0]
                                out["manufacturer"] = first.get("manufacturer") or out["manufacturer"]
                                out["model"] = first.get("model") or out["model"]
                                yf = first.get("year_from") or first.get("year")
                                yt = first.get("year_to") or first.get("year")
                                try:
                                    if yf:
                                        out["year_from"] = int(yf)
                                    if yt:
                                        out["year_to"] = int(yt)
                                    if out["year_from"] or out["year_to"]:
                                        out["fitment_confidence"] = 0.8
                                except Exception:
                                    pass
                    except Exception:
                        LOG.exception("OCR processing failed for %s", image_url)
                        out["notes"].append("ocr_error")
                else:
                    out["notes"].append("ocr_disabled")
            else:
                # if it's a table, parse rows
                if compat_section.find("table"):
                    try:
                        rows = compat_section.find_all("tr")
                        found_any = False
                        years = []
                        for tr in rows:
                            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
                            if not cells:
                                continue
                            row_text = " | ".join(cells)
                            if not out["manufacturer"]:
                                if len(cells[0]) <= 30:
                                    out["manufacturer"] = cells[0]
                            m = re.search(r"(\b19\d{2}\b|\b20\d{2}\b)(?:\s*-\s*(\b19\d{2}\b|\b20\d{2}\b))?", row_text)
                            if m:
                                y1 = int(m.group(1))
                                y2 = int(m.group(2)) if m.group(2) else y1
                                years.append((y1, y2))
                                found_any = True
                        if years:
                            out["year_from"] = min(y[0] for y in years)
                            out["year_to"] = max(y[1] for y in years)
                            out["fitment_confidence"] = 1.0
                            out["raw_compatibility_text"] = compat_html
                    except Exception:
                        LOG.exception("Failed to parse compatibility table HTML")
                        out["notes"].append("compat_parse_error")
                else:
                    # plain text section
                    out["raw_compatibility_text"] = compat_section.get_text(" ", strip=True)
                    m = re.search(r"(\b19\d{2}\b|\b20\d{2}\b)(?:\s*-\s*(\b19\d{2}\b|\b20\d{2}\b))?", out["raw_compatibility_text"])
                    if m:
                        out["year_from"] = int(m.group(1))
                        out["year_to"] = int(m.group(2)) if m.group(2) else out["year_from"]
                        out["fitment_confidence"] = 0.9

        # fallback: try to find 'compatibility' keyword blocks or direct mp-visible-image id
        if not out["raw_compatibility_text"]:
            by_id = soup.find(id=re.compile("compat|fitment|vehicle|mp-visible-image", re.I))
            if by_id:
                # If it's an image element or contains one, prefer image URL
                img = by_id.find("img") or (by_id if by_id.name == "img" else None)
                if img and getattr(img, "get", None):
                    src = img.get("src")
                    if src:
                        image_url = src if src.startswith("http") else urljoin(self.BASE, src)
                        out["raw_compatibility_text"] = image_url
                        out["notes"].append("compat_image")
                        if OCR_ENABLED:
                            try:
                                rows, meta = extract_compat_from_image_url(self.session, image_url,
                                                                          out_image_dir=str(IMAGES_DIR))
                                if meta.get("needs_ocr") or meta.get("mean_confidence", 0) < 45:
                                    out["notes"].append("needs_ocr")
                                else:
                                    if rows:
                                        first = rows[0]
                                        out["manufacturer"] = first.get("manufacturer") or out["manufacturer"]
                                        out["model"] = first.get("model") or out["model"]
                                        yf = first.get("year_from") or first.get("year")
                                        yt = first.get("year_to") or first.get("year")
                                        try:
                                            if yf:
                                                out["year_from"] = int(yf)
                                            if yt:
                                                out["year_to"] = int(yt)
                                            if out["year_from"] or out["year_to"]:
                                                out["fitment_confidence"] = 0.8
                                        except Exception:
                                            pass
                            except Exception:
                                LOG.exception("OCR processing failed for %s", image_url)
                                out["notes"].append("ocr_error")
                        else:
                            out["notes"].append("ocr_disabled")
                else:
                    out["raw_compatibility_text"] = by_id.get_text(" ", strip=True)
                    if by_id.find("img"):
                        out["notes"].append("needs_ocr")

        # part_type inference by title/description
        combined = (out.get("partsfinds_title") or "") + " " + (out.get("raw_compatibility_text") or "") + " " + text
        combined = combined.lower()
        for kw in PART_TYPE_KEYWORDS:
            if kw in combined:
                out["part_type"] = kw
                break

        # manufacturer/model heuristic from breadcrumbs or meta
        breadcrumb = soup.select_one("nav.breadcrumb, ul.breadcrumb, .breadcrumbs")
        if breadcrumb:
            crumbs = " ".join([c.get_text(" ", strip=True) for c in breadcrumb.select("li, a")])
            for brand in ["CHERY", "GEELY", "MG", "BYD", "CHANGAN", "HAVAL"]:
                if brand.lower() in crumbs.lower():
                    out["manufacturer"] = brand
                    break

        # final notes if nothing found
        if not out["raw_compatibility_text"]:
            out["notes"].append("not_found")

        return out

    def detect_needs_ocr(self, html: str) -> bool:
        soup = BeautifulSoup(html, "lxml")
        # heuristic: presence of image inside compat area or large image with text-like alt
        compat = soup.find(lambda tag: tag.name in ["div", "section"] and (
            ("compat" in " ".join(tag.get("class", [])).lower())
            or ("fitment" in " ".join(tag.get("class", [])).lower())
            or ("vehicle" in " ".join(tag.get("class", [])).lower())
        ))
        if compat:
            if compat.find("img"):
                return True
        # check for specific known id used on the site
        if soup.find("img", {"id": re.compile("mp-visible-image", re.I)}) or soup.find("img", {"class": re.compile("compat|fitment|table", re.I)}):
            return True
        return False