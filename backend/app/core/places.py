"""
Country names to ISO 3166 alpha-2 codes, for the place tag (place_codes).

The SQL function place_codes_from_countries (migration 009 and schema.sql) holds the same list,
and a test checks they agree. A country added here after 009 is on main needs a new migration.
"""
from typing import Optional

COUNTRY_CODES: dict[str, str] = {
    # Africa
    "Algeria": "DZ", "Angola": "AO", "Benin": "BJ", "Botswana": "BW", "Burkina Faso": "BF",
    "Burundi": "BI", "Cabo Verde": "CV", "Cape Verde": "CV", "Cameroon": "CM",
    "Central African Republic": "CF", "Chad": "TD", "Comoros": "KM", "Congo": "CG",
    "Republic of the Congo": "CG", "Democratic Republic of the Congo": "CD", "DR Congo": "CD",
    "Congo, The Democratic Republic of the": "CD", "Côte d'Ivoire": "CI", "Cote d'Ivoire": "CI",
    "Ivory Coast": "CI", "Djibouti": "DJ", "Egypt": "EG", "Equatorial Guinea": "GQ", "Eritrea": "ER",
    "Eswatini": "SZ", "Swaziland": "SZ", "Ethiopia": "ET", "Gabon": "GA", "Gambia": "GM",
    "The Gambia": "GM", "Ghana": "GH", "Guinea": "GN", "Guinea-Bissau": "GW", "Kenya": "KE",
    "Lesotho": "LS", "Liberia": "LR", "Libya": "LY", "Madagascar": "MG", "Malawi": "MW", "Mali": "ML",
    "Mauritania": "MR", "Mauritius": "MU", "Morocco": "MA", "Mozambique": "MZ", "Namibia": "NA",
    "Niger": "NE", "Nigeria": "NG", "Rwanda": "RW", "Sao Tome and Principe": "ST",
    "São Tomé and Príncipe": "ST", "Senegal": "SN", "Seychelles": "SC", "Sierra Leone": "SL",
    "Somalia": "SO", "South Africa": "ZA", "South Sudan": "SS", "Sudan": "SD", "Tanzania": "TZ",
    "United Republic of Tanzania": "TZ", "Togo": "TG", "Tunisia": "TN", "Uganda": "UG",
    "Zambia": "ZM", "Zimbabwe": "ZW",
    # Elsewhere
    "United States": "US", "United States of America": "US", "USA": "US",
    "United Kingdom": "GB", "UK": "GB", "France": "FR", "Spain": "ES", "Canada": "CA",
    "Germany": "DE", "India": "IN", "Brazil": "BR", "China": "CN", "Australia": "AU",
    "Switzerland": "CH", "Belgium": "BE", "Netherlands": "NL", "Saudi Arabia": "SA",
    "United Arab Emirates": "AE",
}

_BY_NAME = {name.lower(): code for name, code in COUNTRY_CODES.items()}
_CODES = set(COUNTRY_CODES.values())


def place_code_for(country: Optional[str]) -> Optional[str]:
    """The ISO code for a country name or code, in any capitals. None when we don't know it."""
    value = (country or "").strip()
    if value.upper() in _CODES:
        return value.upper()
    return _BY_NAME.get(value.lower())
