#!/usr/bin/env python3
import requests
from bs4 import BeautifulSoup
import pandas as pd
import argparse
import logging
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional
import re
from datetime import datetime

# Optional: gender-guesser
try:
    from gender_guesser.detector import Detector as GenderDetector
except ImportError:
    GenderDetector = None

# Defaults
DEFAULT_LIMIT = 10
DEFAULT_OUTPUT = "aljazeera_news_simple.csv"
RSS_URL = "https://www.aljazeera.com/xml/rss/all.xml"
REQUEST_TIMEOUT = 10
HEADERS = {"User-Agent": "Mozilla/5.0"}

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scrape recent Al Jazeera English articles into a CSV dataset.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help="Minimum number of articles to scrape (default: %(default)s).")
    parser.add_argument("--output", type=Path, default=Path(DEFAULT_OUTPUT),
                        help="CSV file path to write (default: %(default)s).")
    parser.add_argument("--rss", type=str, default=RSS_URL,
                        help="Feed URL to pull article links from (default: %(default)s).")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Delay (in seconds) between article requests to stay polite (default: %(default)s).")
    parser.add_argument("--log", type=str, choices=["debug", "info", "warning", "error"], default="info",
                        help="Logging verbosity (default: %(default)s).")
    return parser.parse_args()

def configure_logging(level: str) -> None:
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(level=numeric_level, format="%(asctime)s - %(levelname)s - %(message)s")

def build_http_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    return session

def get_gender_detector() -> Optional[GenderDetector]:
    if GenderDetector is None:
        return None
    return GenderDetector(case_sensitive=False)

def fetch_rss(session: requests.Session, rss_url: str) -> BeautifulSoup:
    logging.debug("Fetching RSS feed %s", rss_url)
    response = session.get(rss_url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return BeautifulSoup(response.content, "xml")

def extract_article_links(feed: BeautifulSoup, limit: int) -> List[str]:
    links: List[str] = []
    for item in feed.find_all("item"):
        link_tag = item.find("link")
        if link_tag and link_tag.text.strip() not in links:
            links.append(link_tag.text.strip())
        if len(links) >= limit:
            break
    logging.info("Collected %d candidate article URLs from RSS.", len(links))
    return links

def extract_article_text(soup: BeautifulSoup) -> str:
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p") if len(p.get_text().split()) >= 3]
    return "\n\n".join(paragraphs)

def extract_title(soup: BeautifulSoup) -> str:
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    heading = soup.find("h1")
    if heading:
        return heading.get_text(" ", strip=True)
    return "Untitled"

def extract_author(soup: BeautifulSoup) -> str:
    meta_author = soup.find("meta", attrs={"name": "author"})
    if meta_author and meta_author.get("content"):
        return meta_author["content"].strip()
    return "Unknown"

def extract_publication_date(soup: BeautifulSoup) -> str:
    meta_time = soup.find("meta", attrs={"property": "article:published_time"})
    if meta_time and meta_time.get("content"):
        try:
            return datetime.fromisoformat(meta_time["content"].replace("Z", "+00:00")).strftime("%Y-%m-%d")
        except ValueError:
            return meta_time["content"]
    return "Unknown"

def predict_gender(name: str, detector: Optional[GenderDetector]) -> str:
    if not name or name == "Unknown":
        return "Unknown"
    if detector:
        guess = detector.get_gender(name.split()[0])
        mapping = {"male": "Male", "mostly_male": "Male", "female": "Female", "mostly_female": "Female",
                   "andy": "Ambiguous", "unknown": "Unknown"}
        return mapping.get(guess, "Unknown")
    # Simple heuristic fallback
    first = name.split()[0].lower()
    if first.endswith(("a", "e", "i")):
        return "Female"
    if first.endswith(("o", "r", "n", "l", "t", "d")):
        return "Male"
    return "Unknown"

def scrape_article(session: requests.Session, url: str, gender_detector: Optional[GenderDetector]) -> Optional[Dict[str, str]]:
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as exc:
        logging.warning("Failed to fetch %s: %s", url, exc)
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    article_text = extract_article_text(soup)
    if not article_text:
        return None
    title = extract_title(soup)
    author = extract_author(soup)
    pub_date = extract_publication_date(soup)
    gender = predict_gender(author, gender_detector)
    return {"Title": title, "Article": article_text, "Date": pub_date, "Gender": gender}

def build_dataframe(rows: List[Dict[str, str]]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df.insert(0, "Serial_No", range(1, len(df) + 1))
    # Keep only desired columns
    df = df[["Serial_No", "Article", "Title", "Date", "Gender"]]
    return df

def main() -> None:
    args = parse_args()
    configure_logging(args.log)
    session = build_http_session()
    gender_detector = get_gender_detector()

    feed = fetch_rss(session, args.rss)
    urls = extract_article_links(feed, max(args.limit, DEFAULT_LIMIT))
    if not urls:
        logging.error("No articles found in RSS feed. Exiting.")
        sys.exit(1)

    rows: List[Dict[str, str]] = []
    for url in urls:
        article_data = scrape_article(session, url, gender_detector)
        if article_data:
            rows.append(article_data)
            logging.info("Scraped article %d: %s", len(rows), article_data["Title"])
        time.sleep(max(args.delay, 0))

    if not rows:
        logging.error("No articles scraped. Exiting.")
        sys.exit(1)

    df = build_dataframe(rows)
    df.to_csv(args.output, index=False)
    logging.info("Saved %d articles to %s", len(df), args.output)

if __name__ == "__main__":
    main()