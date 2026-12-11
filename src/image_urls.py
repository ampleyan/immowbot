"""Turn the photo fields scrapers produce into one ordered list of plain URLs."""
import re


def image_url(value):
    if isinstance(value, str):
        return value.strip() or None
    if not isinstance(value, dict):
        return None
    for key in ('url', 'largeUrl', 'mediumUrl', 'src'):
        result = image_url(value.get(key))
        if result:
            return result
    sizes = value.get('sizes')
    if isinstance(sizes, dict):
        for key in ('1536', '1280', '1024', '768', '640', '320'):
            result = image_url(sizes.get(key))
            if result:
                return result
    return None


def image_urls(raw_data):
    candidates = [raw_data.get('image_url_1'), raw_data.get('image_url_2')]
    images = raw_data.get('images')
    if isinstance(images, (list, tuple)):
        candidates.extend(images)
    details = raw_data.get('all_property_details')
    if isinstance(details, dict):
        candidates.extend(value for key, value in details.items() if re.match(r'^Image \d+ URL$', str(key), re.IGNORECASE))
    urls = []
    for candidate in candidates:
        url = image_url(candidate)
        if url and url not in urls:
            urls.append(url)
    return urls
