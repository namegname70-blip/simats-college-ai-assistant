import requests
import time
import re
from bs4 import BeautifulSoup
from pathlib import Path
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

BASE_URL = "https://www.saveetha.com/"
ALLOWED_HOSTS = {"www.saveetha.com", "saveetha.com"}

OUTPUT_FILE = (
    Path(__file__).parent
    / "knowledge_base"
    / "docs"
    / "website_data.txt"
)

MAX_PAGES = 300
DELAY_SECONDS = 0.5
TIMEOUT = 20

HEADERS = {
    "User-Agent": "SIMATSUniversityInformationBot/1.0"
}

session = requests.Session()
session.headers.update(HEADERS)


def clean_url(url):
    url, _ = urldefrag(url)
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return None

    if parsed.netloc.lower() not in ALLOWED_HOSTS:
        return None

    if parsed.query:
        return None

    return parsed._replace(
        scheme="https",
        netloc="www.saveetha.com",
        path=parsed.path.rstrip("/") or "/"
    ).geturl()


def get_robot_rules():
    robots_url = urljoin(BASE_URL, "robots.txt")

    try:
        response = session.get(robots_url, timeout=TIMEOUT)

        if response.status_code >= 500:
            raise RuntimeError("Website robots.txt is unavailable.")

        parser = RobotFileParser()
        parser.set_url(robots_url)

        if response.status_code == 200:
            parser.parse(response.text.splitlines())
        else:
            parser.parse([])

        return parser

    except requests.RequestException as error:
        raise RuntimeError(
            f"Could not check website crawling rules: {error}"
        )


def get_sitemap_urls():
    sitemap_urls = [urljoin(BASE_URL, "sitemap.xml")]
    discovered = set()
    pages = set()

    while sitemap_urls:
        sitemap_url = sitemap_urls.pop(0)

        if sitemap_url in discovered:
            continue

        discovered.add(sitemap_url)

        try:
            response = session.get(sitemap_url, timeout=TIMEOUT)

            if response.status_code != 200:
                continue

            root = ET.fromstring(response.content)

            for element in root:
                tag = element.tag.split("}")[-1]

                if tag == "loc" and element.text:
                    url = clean_url(element.text.strip())
                    if url:
                        pages.add(url)

                elif tag == "sitemap":
                    for child in element:
                        if child.tag.split("}")[-1] == "loc":
                            if child.text:
                                sitemap_urls.append(child.text.strip())

        except Exception:
            continue

    return pages


def extract_page(url):
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    if "text/html" not in response.headers.get("Content-Type", ""):
        return None, []

    soup = BeautifulSoup(response.text, "html.parser")

    title = soup.title.get_text(" ", strip=True) if soup.title else url

    for tag in soup([
        "script", "style", "nav", "footer",
        "header", "noscript", "iframe"
    ]):
        tag.decompose()

    main = soup.find("main") or soup.find("article") or soup.body

    if main:
        content = main.get_text(separator="\n", strip=True)
    else:
        content = soup.get_text(separator="\n", strip=True)

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in content.splitlines()
    ]

    content = "\n".join(line for line in lines if line)

    links = []

    for link in soup.find_all("a", href=True):
        absolute_url = urljoin(url, link["href"])
        cleaned = clean_url(absolute_url)

        if cleaned:
            links.append(cleaned)

    return {
        "url": url,
        "title": title,
        "content": content
    }, links


def main():
    print("Checking website crawling rules...")

    robots = get_robot_rules()

    start_url = clean_url(BASE_URL)

    if not robots.can_fetch(HEADERS["User-Agent"], start_url):
        print("Website rules do not allow crawling the homepage.")
        return

    print("Finding website pages...")

    sitemap_pages = get_sitemap_urls()

    queue = deque([start_url] + sorted(sitemap_pages))
    visited = set()
    collected_pages = []

    while queue and len(visited) < MAX_PAGES:
        url = queue.popleft()

        if url in visited:
            continue

        visited.add(url)

        if not robots.can_fetch(HEADERS["User-Agent"], url):
            print(f"Skipped by robots.txt: {url}")
            continue

        try:
            page, links = extract_page(url)

            if page and page["content"]:
                collected_pages.append(page)
                print(
                    f"Collected {len(collected_pages)} pages: "
                    f"{page['title']}"
                )

            for link in links:
                if link not in visited:
                    queue.append(link)

        except Exception as error:
            print(f"Could not collect {url}: {error}")

        time.sleep(DELAY_SECONDS)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        for page in collected_pages:
            file.write(f"\n\n{'=' * 70}\n")
            file.write(f"TITLE: {page['title']}\n")
            file.write(f"URL: {page['url']}\n")
            file.write(f"{'=' * 70}\n\n")
            file.write(page["content"])
            file.write("\n")

    total_chars = sum(
        len(page["content"]) for page in collected_pages
    )

    print("\nWebsite collection completed.")
    print(f"Pages collected: {len(collected_pages)}")
    print(f"Characters collected: {total_chars}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()