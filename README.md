# Al Jazeera News Scraper

This repository contains a Python script to scrape news articles from Al Jazeera and save them in a simple CSV file.

## Features
- Scrapes the latest news articles from Al Jazeera RSS feed.
- Extracts key information: Title, Article, Author, Date, and Author Gender.
- Generates a CSV file with a simplified structure: `Serial No`, `Article`, `Title`, `Date`, `Gender`.
- Easy to run from command line with options for limit and output file.

## Requirements
- Python 3.9+
- Libraries:
  ```bash
  pip install requests beautifulsoup4 pandas spacy gender-guesser textblob lxml
