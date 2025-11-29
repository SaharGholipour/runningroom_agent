from langchain_community.tools import WikipediaQueryRun, DuckDuckGoSearchRun
from langchain_community.utilities import WikipediaAPIWrapper
from langchain.tools import Tool
from datetime import datetime
from dotenv import load_dotenv
import gspread
from typing import List, Dict, Tuple
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

load_dotenv()

def save_to_txt(data: str, filename: str = "research_output.txt"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    formatted_text = f"--- Research Output ---\nTimestamp: {timestamp}\n\n{data}\n\n"

    with open(filename, "a", encoding="utf-8") as f:
        f.write(formatted_text)
    
    return f"Data successfully saved to {filename}"

save_tool = Tool(
    name="save_text_to_file",
    func=save_to_txt,
    description="Saves structured research data to a text file.",
)

search = DuckDuckGoSearchRun()
search_tool = Tool(
    name="search",
    func=search.run,
    description="Search the web for information",
)

api_wrapper = WikipediaAPIWrapper(top_k_results=1, doc_content_chars_max=100)
wiki_tool = WikipediaQueryRun(api_wrapper=api_wrapper)


# Sheet access
CREDS_FILE = "credentials.json"
SHEET_ID = "1BD3LM2vohfdrZpXwPVhdOK9kLGQoyr0pJuXaKq6vVfI"

gc = gspread.service_account(filename=CREDS_FILE)
sh = gc.open_by_key(SHEET_ID)
ws = sh.worksheet("top") 


def get_all_shoes() -> List[Dict]:
    """
    Returns all shoes as a list of dicts.
    Keys: Name, Url, Price, Number of Reviews, Rating
    (assuming your header row is exactly these names)
    """
    return ws.get_all_records()