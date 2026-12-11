import requests
import time
import re
from io import BytesIO
from pathlib import Path
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from pypdf import PdfReader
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
MAX_PDFS = 100
MAX_PDF_SIZE = 25 * 1024 * 1024
DELAY_SECONDS = 0.5
TIMEOUT = 30

HEADERS = {
    "User-Agent": "SIMATSUniversityInformationBot/1.0"
}

session = requests.Session()
session.headers.update(HEADERS)


def clean_url(url):
    url, _ = urldefrag(url)
    url = url.strip()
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


def is_pdf(url):
    return urlparse(url).path.lower().endswith(".pdf")


def get_robot_rules():
    robots_url = urljoin(BASE_URL, "robots.txt")
    response = session.get(robots_url, timeout=TIMEOUT)

    if response.status_code >= 500:
        raise RuntimeError("Could not check robots.txt")

    parser = RobotFileParser()
    parser.set_url(robots_url)

    if response.status_code == 200:
        parser.parse(response.text.splitlines())
    else:
        parser.parse([])

    return parser


def get_sitemap_urls():
    sitemap_queue = [urljoin(BASE_URL, "sitemap.xml")]
    discovered = set()
    pages = set()

    while sitemap_queue:
        sitemap_url = sitemap_queue.pop(0)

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
                                sitemap_queue.append(
                                    child.text.strip()
                                )

        except Exception as error:
            print(f"Sitemap issue: {error}")

    return pages


def extract_html(url):
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    if "text/html" not in response.headers.get("Content-Type", ""):
        return None, [], []

    soup = BeautifulSoup(response.text, "html.parser")

    title = (
        soup.title.get_text(" ", strip=True)
        if soup.title else url
    )

    for tag in soup([
        "script", "style", "nav", "footer",
        "header", "noscript", "iframe"
    ]):
        tag.decompose()

    main = soup.find("main") or soup.find("article") or soup.body

    content = (
        main.get_text(separator="\n", strip=True)
        if main else soup.get_text(separator="\n", strip=True)
    )

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in content.splitlines()
    ]

    content = "\n".join(line for line in lines if line)

    html_links = []
    pdf_links = []

    for link in soup.find_all("a", href=True):
        absolute = urljoin(url, link["href"].strip())
        cleaned = clean_url(absolute)

        if not cleaned:
            continue

        if is_pdf(cleaned):
            pdf_links.append(cleaned)
        else:
            html_links.append(cleaned)

    return {
        "url": url,
        "title": title,
        "content": content
    }, html_links, pdf_links


def extract_pdf(url):
    response = session.get(
        url,
        timeout=TIMEOUT,
        stream=True
    )
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "").lower()

    if "pdf" not in content_type and not is_pdf(url):
        return None

    content_length = response.headers.get("Content-Length")

    if content_length and int(content_length) > MAX_PDF_SIZE:
        print(f"Skipped large PDF: {url}")
        return None

    data = bytearray()

    for chunk in response.iter_content(chunk_size=65536):
        data.extend(chunk)

        if len(data) > MAX_PDF_SIZE:
            print(f"Skipped large PDF: {url}")
            return None

    reader = PdfReader(BytesIO(data))

    if reader.is_encrypted:
        print(f"Skipped encrypted PDF: {url}")
        return None

    text_pages = []

    for number, page in enumerate(reader.pages[:100], start=1):
        page_text = page.extract_text() or ""

        if page_text.strip():
            text_pages.append(
                f"Page {number}\n{page_text}"
            )

    if not text_pages:
        return None

    return {
        "url": url,
        "title": Path(urlparse(url).path).name,
        "content": "\n\n".join(text_pages)
    }


def main():
    print("Checking website crawling rules...")

    robots = get_robot_rules()
    start_url = clean_url(BASE_URL)

    if not robots.can_fetch(HEADERS["User-Agent"], start_url):
        print("Website rules do not allow crawling the homepage.")
        return

    print("Finding website pages...")

    sitemap_pages = get_sitemap_urls()

    html_queue = deque([start_url] + sorted(sitemap_pages))
    pdf_queue = deque()

    visited_html = set()
    visited_pdf = set()

    collected_pages = []
    collected_pdfs = []

    while html_queue and len(visited_html) < MAX_PAGES:
        url = html_queue.popleft()

        if url in visited_html:
            continue

        visited_html.add(url)

        if not robots.can_fetch(HEADERS["User-Agent"], url):
            print(f"Skipped by robots.txt: {url}")
            continue

        try:
            page, links, pdf_links = extract_html(url)

            if page and page["content"]:
                collected_pages.append(page)
                print(
                    f"Website pages: {len(collected_pages)} "
                    f"- {page['title']}"
                )

            for link in links:
                if link not in visited_html:
                    html_queue.append(link)

            for pdf_url in pdf_links:
                if pdf_url not in visited_pdf:
                    pdf_queue.append(pdf_url)

        except Exception as error:
            print(f"Could not collect {url}: {error}")

        time.sleep(DELAY_SECONDS)

    print("\nCollecting PDF documents...")

    while pdf_queue and len(visited_pdf) < MAX_PDFS:
        url = pdf_queue.popleft()

        if url in visited_pdf:
            continue

        visited_pdf.add(url)

        if not robots.can_fetch(HEADERS["User-Agent"], url):
            print(f"PDF skipped by robots.txt: {url}")
            continue

        try:
            pdf = extract_pdf(url)

            if pdf:
                collected_pdfs.append(pdf)
                print(
                    f"PDF documents: {len(collected_pdfs)} "
                    f"- {pdf['title']}"
                )

        except Exception as error:
            print(f"Could not collect PDF {url}: {error}")

        time.sleep(DELAY_SECONDS)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:

        for page in collected_pages:
            file.write("\n\n" + "=" * 70 + "\n")
            file.write(f"TYPE: WEBSITE PAGE\n")
            file.write(f"TITLE: {page['title']}\n")
            file.write(f"URL: {page['url']}\n")
            file.write("=" * 70 + "\n\n")
            file.write(page["content"] + "\n")

        for pdf in collected_pdfs:
            file.write("\n\n" + "=" * 70 + "\n")
            file.write("TYPE: PDF DOCUMENT\n")
            file.write(f"TITLE: {pdf['title']}\n")
            file.write(f"URL: {pdf['url']}\n")
            file.write("=" * 70 + "\n\n")
            file.write(pdf["content"] + "\n")

    total_chars = sum(
        len(item["content"])
        for item in collected_pages + collected_pdfs
    )

    print("\nCollection completed.")
    print(f"Website pages collected: {len(collected_pages)}")
    print(f"PDF documents collected: {len(collected_pdfs)}")
    print(f"Total characters: {total_chars}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()