#!/usr/bin/env python3
"""
Riverside Local Events Scraper
Fetches upcoming events from local Riverside calendars (static, iCal, and JS-rendered)
and writes them to events.json. Designed to run daily via GitHub Actions.
"""

import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; RiversideEventsAggregator/1.0)"
}
TIMEOUT = 20

# Approximate coordinates for Riverside ZIP codes (used for radius filtering)
ZIP_COORDS = {
    "92501": (33.9806, -117.3755),  # Downtown Riverside
    "92506": (33.9445, -117.3962),  # Magnolia Center / Wood Streets
    "92507": (33.9747, -117.3281),  # University / Canyon Crest
    "92503": (33.9167, -117.4567),  # Arlington / La Sierra
    "92504": (33.9258, -117.4050),  # Casa Blanca / Victoria
    "92505": (33.9025, -117.4847),  # La Sierra
    "92508": (33.8961, -117.3197),  # Orangecrest / Mission Grove
}


def fetch_html(url: str) -> BeautifulSoup | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "html.parser")
    except Exception as exc:
        print(f"[WARN] Failed to fetch {url}: {exc}")
        return None


def scrape_farmhouse_ical() -> list[dict]:
    """Farm House Collective provides a direct iCalendar (.ics) feed."""
    url = "https://farmhousecollective.com/calendar/month/?ical=1"
    events = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        blocks = resp.text.split("BEGIN:VEVENT")[1:]
        for block in blocks:
            block = block.split("END:VEVENT")[0]
            summary = re.search(r"SUMMARY:(.*)", block)
            dtstart = re.search(r"DTSTART[^:]*:(\d{8})", block)
            link = re.search(r"URL:(.*)", block)
            if not summary or not dtstart:
                continue
            raw_date = dtstart.group(1)
            iso_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
            lat, lng = ZIP_COORDS["92507"]
            events.append({
                "title": summary.group(1).strip().replace("\\,", ","),
                "date": iso_date,
                "time": "See event page",
                "location": "Farm House Collective, 1393 University Ave, Riverside, CA 92507",
                "zip": "92507",
                "lat": lat,
                "lng": lng,
                "type": "Entertainment & Community",
                "cost": "Free / Varies",
                "cost_numeric": 0,
                "source": "Farm House Collective",
                "url": link.group(1).strip() if link else "https://farmhousecollective.com/events/",
            })
    except Exception as exc:
        print(f"[WARN] Farm House Collective iCal failed: {exc}")
    return events


def scrape_cellar_door() -> list[dict]:
    """Cellar Door Bookstore events calendar."""
    base_url = "https://cellardoorbookstore.com/events"
    soup = fetch_html(base_url)
    if not soup:
        return []
    events = []
    lat, lng = ZIP_COORDS["92506"]
    for heading in soup.select("h5 a, .views-row a"):
        title = heading.get_text(strip=True)
        href = heading.get("href", "")
        if not title or "/event/" not in href:
            continue
        date_match = re.search(r"/event/(\d{4}-\d{2}-\d{2})/", href)
        iso_date = date_match.group(1) if date_match else datetime.now(timezone.utc).strftime("%Y-%m-%d")
        events.append({
            "title": title,
            "date": iso_date,
            "time": "6:00 PM",
            "location": "Cellar Door Bookstore, 6675 Magnolia Ave, Riverside, CA 92506",
            "zip": "92506",
            "lat": lat,
            "lng": lng,
            "type": "Book Club & Literary",
            "cost": "Free",
            "cost_numeric": 0,
            "source": "Cellar Door Bookstore",
            "url": urljoin(base_url, href),
        })
    return events


def scrape_nacho_anns() -> list[dict]:
    """Nacho Ann's Fabrics monthly calendar."""
    base_url = "https://www.nachoanns.com/module/events.htm?pageComponentId=1840218&month=current"
    soup = fetch_html(base_url)
    if not soup:
        return []
    events = []
    lat, lng = ZIP_COORDS["92501"]
    seen = set()
    for link in soup.select("a[href*='eventId=']"):
        title = link.get_text(" ", strip=True)
        href = urljoin(base_url, link.get("href", ""))
        if not title or href in seen:
            continue
        seen.add(href)
        year_m = re.search(r"year=(\d{4})", href)
        month_m = re.search(r"month=([A-Za-z]+)", href)
        day_m = re.search(r"day=(\d+)", href)
        iso_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if year_m and month_m and day_m:
            try:
                parsed = datetime.strptime(
                    f"{year_m.group(1)}-{month_m.group(1)}-{day_m.group(1)}", "%Y-%b-%d"
                )
                iso_date = parsed.strftime("%Y-%m-%d")
            except ValueError:
                pass
        events.append({
            "title": title,
            "date": iso_date,
            "time": "See event page",
            "location": "Nacho Ann's Fabrics, 3760 12th St, Riverside, CA 92501",
            "zip": "92501",
            "lat": lat,
            "lng": lng,
            "type": "Workshops & Crafts",
            "cost": "Free / Ticketed",
            "cost_numeric": 0,
            "source": "Nacho Ann's Fabrics",
            "url": href,
        })
    return events


def scrape_pets_adoption() -> list[dict]:
    """Mary S. Roberts Pet Adoption Center event calendar."""
    base_url = "https://petsadoption.com/index.php/news/event-calendar"
    soup = fetch_html(base_url)
    if not soup:
        return []
    events = []
    lat, lng = ZIP_COORDS["92501"]
    seen = set()
    for link in soup.select("h4 a[href*='event-calendar/']"):
        title = link.get_text(strip=True)
        href = urljoin(base_url, link.get("href", ""))
        if not title or href in seen:
            continue
        seen.add(href)
        date_m = re.search(r"/(\d{4}-\d{2}-\d{2})-", href)
        iso_date = date_m.group(1) if date_m else datetime.now(timezone.utc).strftime("%Y-%m-%d")
        events.append({
            "title": title,
            "date": iso_date,
            "time": "See event page",
            "location": "Mary S. Roberts Pet Adoption Center, Riverside, CA",
            "zip": "92501",
            "lat": lat,
            "lng": lng,
            "type": "Community & Pets",
            "cost": "Free / Varies",
            "cost_numeric": 0,
            "source": "Mary S. Roberts Pet Adoption Center",
            "url": href,
        })
    return events


def scrape_raincross_gazette(page) -> list[dict]:
    """Raincross Gazette (CitySpark JS-rendered calendar)."""
    url = "https://www.raincrossgazette.com/calendar/"
    events = []
    lat, lng = ZIP_COORDS["92501"]
    seen = set()
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
        page.wait_for_selector("a[href*='#/details/']", timeout=15000)
        links = page.query_selector_all("a[href*='#/details/']")
        for link in links:
            href = link.get_attribute("href") or ""
            text = (link.inner_text() or "").strip()
            if not text or not href:
                continue
            full_url = urljoin(url, href)
            if full_url in seen:
                continue
            seen.add(full_url)

            date_m = re.search(r"/(\d{4}-\d{2}-\d{2})", href)
            iso_date = date_m.group(1) if date_m else datetime.now(timezone.utc).strftime("%Y-%m-%d")

            time_m = re.search(r"(\d{1,2}:\d{2}\s*[ap]m?)", text, re.IGNORECASE)
            time_str = time_m.group(1) if time_m else "See event page"

            clean_title = re.sub(r"^(ENHANCED|FEATURED|Editor's Pick)\s+", "", text, flags=re.IGNORECASE).strip()
            cost = "Free" if "free" in clean_title.lower() else "Free / Varies"

            events.append({
                "title": clean_title,
                "date": iso_date,
                "time": time_str,
                "location": "Riverside, CA",
                "zip": "92501",
                "lat": lat,
                "lng": lng,
                "type": "Community & Culture",
                "cost": cost,
                "cost_numeric": 0,
                "source": "Raincross Gazette",
                "url": full_url,
            })
    except Exception as exc:
        print(f"[WARN] Raincross Gazette failed: {exc}")
    return events


def scrape_visit_riverside(page) -> list[dict]:
    """Visit Riverside events calendar."""
    url = "https://visitriverside.com/riverside-events/"
    events = []
    lat, lng = ZIP_COORDS["92501"]
    seen = set()
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3000)
        soup = BeautifulSoup(page.content(), "html.parser")

        # Try structured event cards first (GeoDirectory / calendar widgets)
        cards = soup.select(".geodir-post, .tribe-events-calendar-list__event, article, .event-item")
        for card in cards:
            title_el = card.select_one("h2 a, h3 a, h4 a, .geodir-entry-title a")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            href = urljoin(url, title_el.get("href", url))
            if not title or href in seen:
                continue
            seen.add(href)

            card_text = card.get_text(" ", strip=True)
            date_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            date_m = re.search(
                r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:,\s*(\d{4}))?",
                card_text,
            )
            if date_m:
                month_name, day_num, year_num = date_m.groups()
                year = int(year_num) if year_num else datetime.now(timezone.utc).year
                try:
                    parsed = datetime.strptime(f"{year}-{month_name}-{day_num}", "%Y-%B-%d")
                    if parsed.date() < datetime.now(timezone.utc).date() and not year_num:
                        parsed = parsed.replace(year=year + 1)
                    date_iso = parsed.strftime("%Y-%m-%d")
                except ValueError:
                    pass

            time_m = re.search(r"(\d{1,2}:\d{2}\s*[AP]M(?:\s*-\s*\d{1,2}:\d{2}\s*[AP]M)?)", card_text, re.IGNORECASE)
            time_str = time_m.group(1) if time_m else "See event page"

            events.append({
                "title": title,
                "date": date_iso,
                "time": time_str,
                "location": "Downtown Riverside, CA",
                "zip": "92501",
                "lat": lat,
                "lng": lng,
                "type": "Outdoors & Tourism",
                "cost": "Free" if "free" in card_text.lower() else "Free / Varies",
                "cost_numeric": 0,
                "source": "Visit Riverside",
                "url": href,
            })
    except Exception as exc:
        print(f"[WARN] Visit Riverside failed: {exc}")
    return events


def scrape_couture_man(page) -> list[dict]:
    """Couture Man Sewing classes & workshops (GoDaddy booking page)."""
    url = "https://couturemansewing.com/classes%7Cservices-%7Cevents"
    events = []
    lat, lng = ZIP_COORDS["92501"]
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    seen = set()
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3000)
        soup = BeautifulSoup(page.content(), "html.parser")

        for heading in soup.select("h6, h4"):
            title = heading.get_text(strip=True)
            if not title or title in seen:
                continue
            parent_text = heading.parent.get_text(" ", strip=True) if heading.parent else ""
            price_m = re.search(r"\$(\d+(?:\.\d{2})?)", parent_text)
            if not price_m:
                continue
            seen.add(title)
            price_val = float(price_m.group(1))
            dur_m = re.search(r"(\d+\s*(?:hrs?|mins?))", parent_text, re.IGNORECASE)
            duration = dur_m.group(1) if dur_m else "By Appointment"

            events.append({
                "title": f"{title} (Couture Man Sewing)",
                "date": today_iso,
                "time": duration,
                "location": "Couture Man Sewing, Riverside, CA",
                "zip": "92501",
                "lat": lat,
                "lng": lng,
                "type": "Workshops & Crafts",
                "cost": f"${int(price_val) if price_val.is_integer() else price_val}",
                "cost_numeric": price_val,
                "source": "Couture Man Sewing",
                "url": url,
            })
    except Exception as exc:
        print(f"[WARN] Couture Man Sewing failed: {exc}")
    return events


def main():
    all_events = []

    # Static & iCal scrapers
    all_events.extend(scrape_farmhouse_ical())
    all_events.extend(scrape_cellar_door())
    all_events.extend(scrape_nacho_anns())
    all_events.extend(scrape_pets_adoption())

    # JavaScript-rendered scrapers via headless Chromium
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent=HEADERS["User-Agent"])
        page = context.new_page()

        all_events.extend(scrape_raincross_gazette(page))
        all_events.extend(scrape_visit_riverside(page))
        all_events.extend(scrape_couture_man(page))

        browser.close()

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    upcoming = [e for e in all_events if e["date"] >= today]
    upcoming.sort(key=lambda e: e["date"])

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_events": len(upcoming),
        "events": upcoming,
    }

    with open("events.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(upcoming)} upcoming events to events.json")


if __name__ == "__main__":
    main()
