"""The city of Antwerp: every scraper is limited to these postcodes."""
from typing import Iterable, List, Optional

# The city and its districts (Berchem, Borgerhout, Deurne, Ekeren, Hoboken, Merksem, Wilrijk, ...).
ANTWERP_POSTCODES = (
    "2000", "2018", "2020", "2030", "2040", "2050", "2060",
    "2100", "2140", "2170", "2600", "2610", "2660",
)


def clean_postcode(code) -> str:
    return str(code or "").replace("BE-", "").strip()


def is_antwerp_postcode(code) -> bool:
    return clean_postcode(code) in ANTWERP_POSTCODES


def antwerp_postcodes(requested: Optional[Iterable] = None) -> List[str]:
    """The requested postcodes that are in Antwerp; all of Antwerp when none is left."""
    kept = [clean_postcode(code) for code in (requested or []) if is_antwerp_postcode(code)]
    return list(dict.fromkeys(kept)) or list(ANTWERP_POSTCODES)
