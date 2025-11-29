
# runningroom

A small Python project for scraping product and review data from Running Room and providing an AI-driven research/chat assistant workflow.

This repository includes Playwright-based scrapers and parsers for product pages, an automated pipeline that updates a Google Sheet on a schedule, and an AI agent that powers a Telegram chatbot which suggests shoes and answers product questions.

---

## Quick summary

- Purpose: scrape product listings and product pages from Running Room, normalize offers (size/color/price), maintain a central Google Sheet of products that is updated weekly, and expose an AI agent as a Telegram chatbot for interactive recommendations and question answering.

## Features

- Playwright-based scrapers for listing pages and product pages
- Parsers to extract structured product data from ld+json and the DOM
- Weekly sync to a Google Sheet (automated) so data is always fresh
- LangChain + Anthropic agent configured to produce structured JSON responses
- Telegram bot interface that uses the agent to answer user queries and suggest shoes
- Optional Streamlit UI for quick inspection and ad-hoc running

## Requirements

- See `pyproject.toml` for the primary dependencies. Key libraries used:
	- beautifulsoup4, lxml
	- playwright
	- pandas, duckdb
	- langchain-anthropic, langchain-openai
	- gspread, google-api-python-client
	- python-dotenv
	- streamlit (for the optional UI)

If you prefer a `requirements.txt`, you can generate one from `pyproject.toml` dependencies or install directly from the list.

## Telegram bot (AI agent)

- The intended bot behavior:
	- Chat interface for recommending shoes (filters: size, budget, category).
	- Answer product-specific questions using the agent (e.g., "How are the reviews for the ZoomX?" or "Which shoe is best for wide feet?").

## Key files (map)

- `main.py` — runner that launches Playwright and invokes the scraping batch.
- `load.py` — listing-page scraping and pagination helpers (collect product URLs from listing pages).
- `parse.py` — parsing utilities for product pages (ld+json extraction, size/color parsing, offer summarization).
- `agent_setup.py` — LangChain + Anthropic agent setup and helper to run research queries and parse structured responses.
- `googlesheet.py` — utilities for reading/writing Google Sheets.
- `credentials.json` — (NOT in VCS) Google service account credentials used for gspread / Google APIs.

## Notes on functionality

- Playwright is used for browser-driven scraping; you must run `playwright install` once after installing the package to fetch browser binaries.
- The parsers in `parse.py` attempt to extract structured `Product` ld+json and to normalize offers by size and color.
- The agent layer (`agent_setup.py`) demonstrates integrating a Pydantic output parser and an LLM (Anthropic Claude) to produce strict JSON responses.
