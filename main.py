from googlesheet import run_batch
from playwright.sync_api import sync_playwright


if __name__ == "__main__":
    with sync_playwright() as pw:
        run_batch(pw)