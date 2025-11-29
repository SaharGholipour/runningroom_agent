
from __future__ import annotations
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, quote
from playwright.sync_api import sync_playwright, Playwright
from typing import Iterable, Optional

# ------------------
# CONFIG
# ------------------

BASE = "https://ca.shop.runningroom.com/en_ca/rr/shoes.html"
PRODUCT_SELECTOR = ".kuProdBottom .kuName a.klevuProductClick.kuTrackRecentView[data-id]"
LOAD_MORE_BTN = "button.kuLoadMoreBtn"

# filters for the listing page
CATEGORY = "Women"
SIZES_FILTER = ["10", "10.5"]   # controls which products show up in listing
ATTRIBUTES = ['Neutral', 'Stability', 'Motion Control', 'Lightweight', 'Plated']
PRICE_MIN = 60
PRICE_MAX = 200
  
# def build_filtered_url(base: str, category: str, sizes: list[str], price_min: int, price_max: int) -> str:
#     sizes_str = ",".join(sizes)
#     filters_str = f"size:{sizes_str};category_hierarchy:{category};klevu_price:{price_min}-{price_max}"
#     encoded = quote(filters_str, safe=":-;")
#     return f"{base}?{urlencode({'Filters': encoded})}"

def build_filtered_url(
    base: str,
    category: str,
    sizes: Iterable[str],
    price_min: int,
    price_max: int,
    attributes: Optional[Iterable[str]] = None,
    attribute_key: str = "app_webattribute_23",
) -> str:
    parts = [f"size:{','.join(sizes)}"]
    if attributes:
        parts.append(f"{attribute_key}:{','.join(attributes)}")
    parts.append(f"category_hierarchy:{category}")
    parts.append(f"klevu_price:{price_min}-{price_max}")
    filters_str = ";".join(parts)

    # Encode the Filters value itself (spaces -> %20, commas -> %2C; keep : ; -)
    once = quote(filters_str, safe=":;-")

    # Encode again as a normal query string key/value (this will turn % into %25)
    query = urlencode({"Filters": once})
    return f"{base}?{query}"

def get_page_number(url: str) -> int:
    qs = parse_qs(urlparse(url).query)
    try:
        return int(qs.get("Page", ["1"])[0])
    except ValueError:
        return 1

def collect_product_urls(page) -> list[str]:
    page.wait_for_selector(PRODUCT_SELECTOR, timeout=10000)
    hrefs = page.eval_on_selector_all(
        PRODUCT_SELECTOR,
        "els => [...new Set(els.map(e => e.getAttribute('href')).filter(Boolean))]"
    )
    return [urljoin(page.url, h) for h in hrefs]

def paginate_and_collect(page) -> list[str]:
    all_urls = []
    seen = set()

    while True:
        current_page = get_page_number(page.url)
        print(f"[INFO] Scraping listing page {current_page} …")

        urls = collect_product_urls(page)
        new_urls = [u for u in urls if u not in seen]
        if new_urls:
            print(f"[INFO] Found {len(new_urls)} new products on page {current_page} "
                  f"(total so far: {len(seen) + len(new_urls)})")
            all_urls.extend(new_urls)
            seen.update(new_urls)

        # check if there's a "Load More"
        btn = page.locator(LOAD_MORE_BTN)
        if btn.count() == 0 or not btn.is_visible():
            print("[INFO] No more pages. Done pagination.")
            break

        next_page = current_page + 1
        with page.expect_navigation():
            btn.click()

        # either URL param changes Page=?, or content loads inline
        try:
            page.wait_for_function(
                """(expected) => {
                    const url = new URL(window.location.href);
                    const p = url.searchParams.get('Page');
                    return (p && Number(p) >= expected);
                }""",
                arg=next_page,
                timeout=8000
            )
        except Exception:
            page.wait_for_timeout(1000)

    return all_urls