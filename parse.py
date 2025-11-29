from __future__ import annotations
from typing import Optional, Set, Dict, List
import json, re, html
from collections import defaultdict
from playwright.sync_api import Browser

PARENS_TAIL = re.compile(r"\((.*)\)\s*$")

def get_product_ldjson(page):
    for raw in page.locator('script[type="application/ld+json"]').all_text_contents():
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for obj in items:
            if isinstance(obj, dict) and obj.get("@type") == "Product":
                return obj
    return None


SIZE_RE = re.compile(r"^(?:\d{1,2})(?:\.\d)?$")  # 4, 6.5, 10, 10.5, 13

def parse_size_color(offer_name: str):
    """
    Extract size & color from the trailing parenthesized segment of offer_name.
    Strategy:
      1) Grab the last (...) block.
      2) Remove any nested (...) in there (catalog codes).
      3) Tokenize by whitespace.
      4) Find the FIRST token that matches a shoe-size pattern.
      5) Color is everything AFTER the size token (joined with spaces).
    Returns (size, color) or (None, None).
    """
    if not offer_name:
        return None, None

    m = PARENS_TAIL.search(offer_name.strip())
    if not m:
        return None, None

    tail = m.group(1)
    # Drop any nested (...); they are usually internal codes
    tail = re.sub(r"\([^)]+\)", " ", tail).strip()

    toks = tail.split()
    if len(toks) < 2:
        return None, None

    # Find the first token that looks like a shoe size
    size_idx = None
    for i, tok in enumerate(toks):
        if SIZE_RE.match(tok):
            size_idx = i
            break

    if size_idx is None:
        # Fallback: try to pick a size from the END (sometimes safer)
        for i in range(len(toks) - 1, -1, -1):
            if SIZE_RE.match(toks[i]):
                size_idx = i
                break

    if size_idx is None or size_idx == len(toks) - 1:
        # No size found, or no tokens after size to form a color
        return None, None

    size = toks[size_idx]
    color = " ".join(toks[size_idx + 1:]).strip()
    if not color:
        return None, None

    return size, color


def scrape_product_with_browser(
    browser: Browser,
    url: str,
    target_sizes: Optional[Set[str]] = None,
):
    """
    Uses an already-open Playwright browser to scrape a product page.

    Returns:
        {
          "name": str | None,
          "rating": float | None,
          "n_reviews": int,
          "offers": [
             {
               "size": str,
               "color": str,
               "price_low": float,
               "price_high": float,
               "currency": str,
             },
             ...
          ],
        }
    """
    result = {
        "name": None,
        "rating": None,
        "n_reviews": 0,
    }

    page = browser.new_page()
    page.goto(url, wait_until="domcontentloaded")

    # --- Pull ld+json product block for structured fields (name/offers) ---
    prod = get_product_ldjson(page)
    if not prod:
        page.close()
        return result

    # --- Product name ---
    name = (prod.get("name") or "").strip()
    result["name"] = name if name else None

    # --- Overall rating (DOM) ---
    # Example selector: ".tt-c-reviews-summary__rating-number" -> "4.6"
    try:
        rtxt = page.inner_text(".tt-c-reviews-summary__rating-number").strip()
        # Be tolerant of "4.6" or "4,6" (just in case of localization)
        rtxt = rtxt.replace(",", ".")
        result["rating"] = float(rtxt)
    except Exception:
        # leave as None if not present
        pass

    # --- Total number of reviews (DOM) ---
    # Example heading: "50 Ratings"
    try:
        heading = page.inner_text(".tt-c-ratings-breakdown__heading")
        m = re.search(r"(\d+)", heading or "")
        if m:
            result["n_reviews"] = int(m.group(1))
    except Exception:
        # leave default 0 if not present
        pass

    # --- Offers (size/color/price) from ld+json ---
    offers_obj = prod.get("offers", [])
    offers_list = [offers_obj] if isinstance(offers_obj, dict) else (offers_obj or [])

    by_size = defaultdict(dict)  # by_size[size][color] -> {"prices": [..], "currency": "..."}
    for offer in offers_list:
        offer_name = (offer.get("name") or "")
        size, color = parse_size_color(offer_name)
        if not size or not color:
            continue

        if target_sizes and size not in target_sizes:
            continue

        # Accept price from either "price" or priceSpecification.price
        price_val = offer.get("price")
        if price_val is None and isinstance(offer.get("priceSpecification"), dict):
            price_val = offer["priceSpecification"].get("price")
        if price_val is None:
            continue

        currency = (
            offer.get("priceCurrency")
            or (offer.get("priceSpecification") or {}).get("priceCurrency")
            or "CAD"
        )

        by_size[size].setdefault(color, {"prices": [], "currency": currency})
        try:
            by_size[size][color]["prices"].append(float(price_val))
        except Exception:
            # Skip malformed price values
            continue

    # We can close the page now; we've read the DOM pieces we needed.
    page.close()

    # --- Summarize per (size, color) ---
    summarized = []
    for size, color_map in by_size.items():
        for color, info in color_map.items():
            prices = info["prices"]
            if not prices:
                continue
            summarized.append({
                "size": size,
                "color": color,
                "price_low": min(prices),
                "price_high": max(prices),
                "currency": info["currency"],
            })

    result["offers"] = summarized
    return result