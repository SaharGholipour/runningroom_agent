from __future__ import annotations
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, quote
from playwright.sync_api import sync_playwright, Playwright
from typing import Optional, Set, List

import gspread
from google.oauth2.service_account import Credentials

from parse import scrape_product_with_browser
from load import *

# sizes you actually care to write into sheets
# NOTE: Optional[Set[str]] should be a set or None
TARGET_SIZES: Optional[Set[str]] = {"10", "10.5"}  # None => keep all sizes from that product

# google sheets config
sheet_id = "1BD3LM2vohfdrZpXwPVhdOK9kLGQoyr0pJuXaKq6vVfI"
creds_file = "credentials.json"  # service account file


# ------------------
# MAIN BATCH LOGIC
# ------------------

def run_batch(playwright: Playwright):
    # 1. open browser once
    browser = playwright.chromium.launch(headless=True)

    # go to filtered listing page and collect product URLs
    listing_page = browser.new_page()
    filtered_url = build_filtered_url(
        BASE,
        category=CATEGORY,
        sizes=SIZES_FILTER,
        price_min=PRICE_MIN,
        price_max=PRICE_MAX,
        attributes=ATTRIBUTES
    )
    
    listing_page.goto(filtered_url, wait_until="load")
    all_product_urls = paginate_and_collect(listing_page)
    listing_page.close()

    print(f"[INFO] Total unique product URLs collected: {len(all_product_urls)}")

    # scrape each product page, build rows for sheets
    sheet_rows: List[List[str]] = []

    for idx, prod_url in enumerate(all_product_urls, start=1):
        print(f"[INFO] Scraping product {idx}/{len(all_product_urls)}: {prod_url}")

        product_data = scrape_product_with_browser(browser, prod_url, TARGET_SIZES)
        product_name = product_data.get("name")
        offers = product_data.get("offers", [])
        rating = product_data.get("rating")
        n_reviews = product_data.get("n_reviews")

        if not product_name or not offers:
            print(f"[WARN] Skipping {prod_url} (no data)")
            continue

        rows_for_this_product = product_to_sheet_rows(
            product_name,
            prod_url,
            offers,
            n_reviews=n_reviews,
            rating=rating,
        )
        sheet_rows.extend(rows_for_this_product)

    # write all rows in one go to Google Sheets
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_file(creds_file, scopes=scopes)
    client = gspread.authorize(creds)
    workbook = client.open_by_key(sheet_id)
    worksheet = workbook.sheet1  # or workbook.worksheet("Sheet1")

    # Optional: add a header if the sheet is empty
    existing = worksheet.get_all_values()
    if not existing:
        header = ["Product Name", "URL", "Size", "Colors", "Price", "Number of Reviews", "Rating"]
        worksheet.append_row(header, value_input_option="USER_ENTERED")

    if sheet_rows:
        worksheet.append_rows(sheet_rows, value_input_option="USER_ENTERED")

    print(f"[INFO] Appended {len(sheet_rows)} rows to sheet.")

    browser.close()
    
    

def _fmt_price_range(lo_price: float, hi_price: float) -> str:
    if abs(lo_price - hi_price) < 1e-9:
        return str(int(lo_price)) if float(lo_price).is_integer() else f"{lo_price:.2f}"
    if float(lo_price).is_integer() and float(hi_price).is_integer():
        return f"{int(lo_price)}-{int(hi_price)}"
    return f"{lo_price:.2f}-{hi_price:.2f}"

def product_to_sheet_rows(
    product_name: str,
    product_url: str,
    offers: list[dict],
    *,
    n_reviews: Optional[int] = 0,
    rating: Optional[float] = None,
) -> list[list[str]]:
    """
    Build rows:
    [Name, Url, Size, ColorsCSV, PriceRange, Rating, NumReviews]

    First row of a product repeats name+url (+ rating, n_reviews);
    subsequent rows for the same product leave those "".
    """

    # group by size
    size_summary: Dict[str, Dict[str, object]] = {}
    # {
    #   "10": {
    #      "colors": set([...]),
    #      "prices": [259.99, 259.99, ...],
    #   },
    #   ...
    # }

    for offer in offers:
        size = offer["size"]
        color = offer["color"]
        lo = offer["price_low"]
        hi = offer["price_high"]

        if size not in size_summary:
            size_summary[size] = {"colors": set(), "prices": []}

        size_summary[size]["colors"].add(color)
        size_summary[size]["prices"].append(lo)
        size_summary[size]["prices"].append(hi)

    # sort sizes numerically if possible
    def _size_key(s: str):
        try:
            return float(s)
        except ValueError:
            return s

    sorted_sizes = sorted(size_summary.keys(), key=_size_key)

    # build rows
    rows: List[List[str]] = []
    first_row = True
    for size in sorted_sizes:
        colors_sorted = sorted(size_summary[size]["colors"])
        colors_csv = ", ".join(colors_sorted)

        prices_list = size_summary[size]["prices"]
        lo_price = min(prices_list)
        hi_price = max(prices_list)
        price_display = _fmt_price_range(lo_price, hi_price)

        if first_row:
            row_name = product_name
            row_url = product_url
            row_rating = "" if rating is None else f"{rating:.2f}"
            row_n_reviews = str(n_reviews or 0)
            first_row = False
        else:
            row_name = ""
            row_url = ""
            row_rating = ""
            row_n_reviews = ""

        rows.append([
            row_name,       # Name
            row_url,        # Url
            size,           # Size
            colors_csv,     # Colors
            price_display,  # Price
            row_n_reviews,  # Num Reviews (first row only)
            row_rating,     # Rating (first row only)
        ])

    return rows