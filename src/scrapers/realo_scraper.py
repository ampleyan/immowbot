"""Realo.be scraper using the site's listing links and structured metadata."""

import json
import re
import time

import requests
from typing import Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..base_scraper import BasePropertyScraper


class RealoScraper(BasePropertyScraper):
    """Scraper for property listings on Realo.be."""

    def __init__(self):
        super().__init__("Realo", "https://www.realo.be")

    def _build_search_url(
        self,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        min_surface: Optional[int] = None,
        epc_scores: Optional[List[str]] = None,
        postal_codes: Optional[List[str]] = None,
        transaction_type="sale",
        rental_category="appartement",
    ) -> str:
        params = {"propertyTypes": "house,apartment"}
        if min_price:
            params["priceMin"] = str(min_price)
        if max_price:
            params["priceMax"] = str(max_price)
        if min_surface:
            params["surfaceMin"] = str(min_surface)
        if epc_scores:
            scores = [str(score).replace("BE-", "").strip().upper() for score in epc_scores]
            scores = [score for score in scores if score in {"A++", "A+", "A", "B", "C", "D", "E", "F", "G"}]
            if scores:
                params["energyClasses"] = ",".join(scores)
        if postal_codes:
            codes = [str(code).replace("BE-", "").strip() for code in postal_codes]
            codes = [code for code in codes if code.isdigit() and len(code) == 4]
            if codes:
                params["postalCodes"] = ",".join(codes)
        codes = [str(code).replace("BE-", "").strip() for code in (postal_codes or [])]
        location = next((f"antwerpen-{code}" for code in codes if code in {"2000", "2018", "2020", "2060"}), "antwerpen-2000")
        if transaction_type == "rent":
            return f"{self.base_url}/nl/search/{rental_category}/te-huur/{location}?{urlencode(params)}"
        return f"{self.base_url}/nl/search/te-koop/{location}?{urlencode(params)}"

    def scrape_with_filters(
        self,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        min_surface: Optional[int] = None,
        epc_scores: Optional[List[str]] = None,
        postal_codes: Optional[List[str]] = None,
        max_pages: int = 5,
        on_listing=None,
        on_checked=None,
        should_cancel=None,
    ) -> List[Dict]:
        search_url = self._build_search_url(min_price, max_price, min_surface, epc_scores, postal_codes)
        print(f"[Realo] search url: {search_url}")
        return self.scrape_from_url(search_url, max_pages, on_listing, on_checked, should_cancel, postal_codes)

    def scrape_from_url(
        self,
        search_url: str,
        max_pages: int = 5,
        on_listing=None,
        on_checked=None,
        should_cancel=None,
        postal_codes=None,
    ) -> List[Dict]:
        properties = []
        driver = None
        self._sale_search = "/te-koop" in urlsplit(search_url).path
        try:
            for page in range(1, max_pages + 1):
                if should_cancel and should_cancel():
                    break
                page_url = search_url if page == 1 else f"{search_url}&page={page}"
                print(f"[Realo] fetch search page {page}: {page_url}")
                html = self._fetch_html(page_url)
                if html is None:
                    driver = driver or self._setup_chrome_driver()
                    html = self._fetch_html(page_url, driver)
                links = self._extract_property_urls(html or "", self.base_url, rental="/te-huur" in urlsplit(search_url).path)
                print(f"[Realo] discovered {len(links)} listing links on page {page}")
                if not links:
                    break
                for property_url in links:
                    if should_cancel and should_cancel():
                        break
                    if not self._postcode_allowed(property_url):
                        print(f"[Realo] skip postcode mismatch: {property_url}")
                        if on_checked:
                            on_checked()
                        continue
                    if postal_codes and not self._url_matches_postal_codes(property_url, postal_codes):
                        print(f"[Realo] skip postcode mismatch: {property_url}")
                        if on_checked:
                            on_checked()
                        continue
                    if self.is_property_already_scraped(property_url):
                        print(f"[Realo] skip already fetched: {property_url}")
                        if on_checked:
                            on_checked()
                        continue
                    raw = self._scrape_property_details(property_url, driver)
                    if raw is None and driver is None:
                        driver = self._setup_chrome_driver()
                        raw = self._scrape_property_details(property_url, driver)
                    print(f"[Realo] {'parsed' if raw else 'no data'}: {property_url}")
                    if raw:
                        property_data = self._normalize_property_data(raw)
                        self.properties.append(property_data)
                        properties.append(property_data)
                        self.existing_properties.add(property_url)
                        if on_listing:
                            on_listing(property_data)
                    if on_checked:
                        on_checked()
                    time.sleep(2)
                time.sleep(3)
        finally:
            if driver:
                driver.quit()
        if properties:
            self.export_to_json()
        print(f"[Realo] completed: {len(properties)} listings")
        return properties

    def _extract_property_urls(self, page_source: str, base_url: str, rental=False) -> List[str]:
        soup = BeautifulSoup(page_source, "html.parser")
        urls = []
        seen = set()
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            absolute = urljoin(base_url, href)
            parts = urlsplit(absolute)
            if parts.netloc not in {"www.realo.be", "realo.be"}:
                continue
            path = parts.path.rstrip("/")
            segments = path.strip("/").split("/")
            if len(segments) >= 2 and segments[1].lower() in {"search", "search-history", "steden", "hoeveel-is-mijn-huis-waard"}:
                continue
            if not re.search(r"/(?:nl|fr|en)/(?:appartement|huis|woning|studio|villa)/[^/]+/\d+$", path, re.I) and not re.search(r"/(?:nl|fr|en)/[^/]+/\d{5,}$", path, re.I):
                continue
            query = ""
            params = parse_qs(parts.query)
            # Search cards link to "?l=<listing id>" (or "?cl=<id>,<id>" when several agents
            # list the same home). Without it Realo shows a generic address page with no price.
            offer_id = params.get("l", [""])[0] or (params.get("cl", [""])[0].split(",")[0])
            if offer_id.isdigit():
                query = urlencode({"l": offer_id})
            elif rental:
                continue
            clean_url = urlunsplit((parts.scheme, parts.netloc, path, query, ""))
            if clean_url not in seen:
                seen.add(clean_url)
                urls.append(clean_url)
        return urls

    @staticmethod
    def _url_matches_postal_codes(property_url: str, postal_codes: List[str]) -> bool:
        allowed = {str(code).replace("BE-", "").strip() for code in postal_codes}
        match = re.search(r"-(\d{4})-", urlsplit(property_url).path)
        return not match or match.group(1) in allowed

    def _fetch_html(self, url: str, driver=None) -> Optional[str]:
        """Realo serves complete pages over plain HTTP, while its headless-browser pages come
        back blank, so ask over HTTP first and only fall back to the browser."""
        try:
            response = requests.get(url, timeout=30, headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
                "Accept-Language": "nl-BE,nl;q=0.9,en;q=0.8",
            })
            if response.status_code == 200 and len(response.text) > 20000:
                return response.text
            print(f"[Realo] HTTP {response.status_code} ({len(response.text)} bytes) for {url}")
        except Exception as exc:
            print(f"[Realo] HTTP fetch failed for {url}: {exc}")
        if driver:
            driver.get(url)
            return driver.page_source
        return None

    def _scrape_property_details(self, property_url: str, driver=None) -> Optional[Dict]:
        try:
            print(f"[Realo] fetch detail: {property_url}")
            html = self._fetch_html(property_url, driver)
            return self._parse_property_html(html, property_url) if html else None
        except Exception as exc:
            print(f"Error scraping Realo property {property_url}: {exc}")
            return None

    def _parse_features_table(self, soup: BeautifulSoup) -> Dict:
        block = soup.select_one('[data-id="componentPropertyFeatures"]')
        if not block:
            return {}
        NL_KEYS = {
            "slaapkamers": "bedrooms",
            "badkamers": "bathrooms",
            "bewoonbaar": "surface_area",
            "verdieping": "floor",
            "verdiepingen": "floors_total",
            "type verwarming": "heating_type",
            "energieclassificatie": "epc_score",
            "epc-waarde": "epc_value",
            "type pand": "property_type_raw",
            "tuin": "outdoor_garden",
            "terras": "outdoor_terrace",
            "garage": "parking",
        }
        result = {}
        for row in block.select("table tr"):
            cells = row.select("td")
            if len(cells) < 2:
                continue
            key = cells[0].get_text(" ", strip=True).lower().rstrip("*")
            val = cells[1].get_text(" ", strip=True)
            mapped = NL_KEYS.get(key)
            if not mapped:
                continue
            if mapped in ("bedrooms", "bathrooms", "floor", "floors_total"):
                try:
                    result[mapped] = int(val)
                except ValueError:
                    pass
            elif mapped == "surface_area":
                m = re.search(r"(\d+)", val)
                if m:
                    result[mapped] = int(m.group(1))
            elif mapped == "epc_score":
                result[mapped] = val.strip("() ")
            elif mapped in ("outdoor_garden", "outdoor_terrace"):
                result[mapped] = val.lower() not in ("neen", "nee", "no", "false", "0", "")
            elif mapped == "parking":
                result[mapped] = val
            else:
                result[mapped] = val
        return result

    def _parse_property_html(self, page_source: str, property_url: str) -> Dict:
        soup = BeautifulSoup(page_source, "html.parser")
        data = self._find_json_ld(soup)
        if not data:
            data = self._find_next_data(soup)
        address = data.get("address") if isinstance(data.get("address"), dict) else {}
        offer = data.get("offers") if isinstance(data.get("offers"), dict) else {}
        floor_size = data.get("floorSize") if isinstance(data.get("floorSize"), dict) else {}
        images = data.get("image", [])
        if isinstance(images, str):
            images = [images]
        images = self._gallery_images(soup) or images
        meta = lambda name: self._meta_content(soup, name)
        price_tag = soup.select_one('[itemprop="price"]')
        itemprop_price = price_tag.get_text(strip=True) if price_tag else None
        price = self._number(offer.get("price") or data.get("price") or meta("price") or itemprop_price)
        if not price:
            # Rentals carry no schema.org offer; the page's own tracking data has the amount.
            tracked = re.search(r'"way":"(?:RENT|SALE)"[^{}]*?"price":(\d+)', page_source)
            price = int(tracked.group(1)) if tracked else price
        location = address.get("addressLocality") or meta("addressLocality") or meta("location")
        postcode = address.get("postalCode") or meta("postalCode")
        if not postcode:
            m = re.search(r"-(\d{4})-", property_url)
            if m:
                postcode = m.group(1)
        name = data.get("name") or meta("og:title") or (soup.title.get_text(" ", strip=True) if soup.title else "")
        description_block = soup.select_one('[data-id="componentPropertyDescription"]')
        block_text = description_block.get_text(" ", strip=True) if description_block else ""
        if block_text.startswith("Omschrijving"):
            block_text = block_text[len("Omschrijving"):].strip()
        description = data.get("description") or block_text or meta("description")
        rooms = data.get("numberOfRooms") or data.get("numberOfBedrooms") or meta("numberOfRooms")
        surface = floor_size.get("value") or data.get("surface_area") or meta("floorSize")
        geo = data.get("geo") if isinstance(data.get("geo"), dict) else {}
        if not geo:
            lat = re.search(r"latitude\W{0,4}(5[01]\.\d+)|\blat\W{0,4}(5[01]\.\d+)", str(soup))
            lng = re.search(r"longitude\W{0,4}([2-6]\.\d+)|\b(?:lng|lon)\W{0,4}([2-6]\.\d+)", str(soup))
            if lat and lng:
                geo = {"latitude": float(lat.group(1) or lat.group(2)), "longitude": float(lng.group(1) or lng.group(2))}
        features = " ".join(str(data.get(key, "")) for key in ("description", "keywords", "amenityFeature", "additionalProperty")).lower()
        terrace = bool(re.search(r"\bterrace\b|\bterras\b|\bterrasse\b", features))
        garden = bool(re.search(r"\bgarden\b|\btuin\b|\bjardin\b", features))
        offer_id = parse_qs(urlsplit(property_url).query).get("l", [""])[0]
        sale = getattr(self, "_sale_search", False)
        identifier = f"rent-{offer_id}" if offer_id.isdigit() and not sale else self._property_id(property_url)
        table = self._parse_features_table(soup)
        property_type = self._property_type(property_url) or table.get("property_type_raw")
        if not property_type and offer_id.isdigit():
            type_match = re.search(r"\b(appartement|huis|woning|studio|villa)\b", name, re.I)
            property_type = type_match.group(1) if type_match else ""
        return {
            "id": identifier,
            "name": name,
            "title": name,
            "url": property_url,
            "price": price,
            "location": location or "",
            "postcode": postcode or "",
            "property_type": property_type,
            "surface_area": table.get("surface_area") or surface,
            "bedrooms": table.get("bedrooms") or rooms,
            "bathrooms": table.get("bathrooms"),
            "epc_score": table.get("epc_score"),
            "description": description or "",
            "latitude": geo.get("latitude"),
            "longitude": geo.get("longitude"),
            "image_url_1": images[0] if images else meta("og:image"),
            "image_url_2": images[1] if len(images) > 1 else None,
            "images": images,
            "outdoor_terrace": table.get("outdoor_terrace", terrace),
            "outdoor_garden": table.get("outdoor_garden", garden),
            "parking": table.get("parking"),
        }

    @staticmethod
    def _gallery_images(soup: BeautifulSoup) -> List[str]:
        """Every photo, from the gallery component's data-images JSON (largest size)."""
        holder = soup.select_one("[data-images]")
        if not holder:
            return []
        try:
            photos = json.loads(holder.get("data-images") or "[]")
        except (TypeError, ValueError):
            return []
        urls: List[str] = []
        for photo in photos if isinstance(photos, list) else []:
            url = photo.get("src") if isinstance(photo, dict) else None
            if isinstance(url, str) and url.startswith("http") and url not in urls:
                urls.append(url)
        return urls

    def _find_json_ld(self, soup: BeautifulSoup) -> Dict:
        for script in soup.select('script[type="application/ld+json"]'):
            try:
                value = json.loads(script.string or script.get_text())
            except (TypeError, ValueError):
                continue
            values = value if isinstance(value, list) else [value]
            for item in values:
                if isinstance(item, dict) and (item.get("offers") or item.get("address") or item.get("@type") == "Residence"):
                    return item
        return {}

    def _find_next_data(self, soup: BeautifulSoup) -> Dict:
        script = soup.select_one("script#__NEXT_DATA__")
        if not script:
            return {}
        try:
            value = json.loads(script.string or script.get_text())
        except (TypeError, ValueError):
            return {}
        props = value.get("props", {}).get("pageProps", {}) if isinstance(value, dict) else {}
        for key in ("property", "listing", "propertyData"):
            if isinstance(props.get(key), dict):
                return props[key]
        return props if isinstance(props, dict) else {}

    @staticmethod
    def _meta_content(soup: BeautifulSoup, name: str) -> str:
        element = soup.select_one(f'meta[property="{name}"], meta[name="{name}"]')
        return element.get("content", "").strip() if element else ""

    @staticmethod
    def _property_id(property_url: str) -> str:
        match = re.search(r"/(\d+)$", urlsplit(property_url).path)
        return match.group(1) if match else property_url

    @staticmethod
    def _number(value):
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, str):
            cleaned = value.replace("€", "").replace(".", "").replace(",", ".").strip()
            try:
                number = float(cleaned)
                return int(number) if number.is_integer() else number
            except ValueError:
                return value
        return value

    @staticmethod
    def _property_type(property_url: str) -> str:
        match = re.search(r"/(?:nl|fr|en)/(appartement|huis|woning|studio|villa)/", urlsplit(property_url).path, re.I)
        return match.group(1).lower() if match else ""
