"""
Countries and languages as ISO codes (3166-1 and 639-1; XK is the usual code for Kosovo).

COUNTRIES and LANGUAGES are what people can choose. The website has the same lists in utils/places.ts and shows their
names. COUNTRY_CODES turns the name of a country into its code, for the place tag (place_codes).
"""
from typing import Optional

COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF
CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH
GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW
KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG
NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN
SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE
YT ZA ZM ZW
""".split())

LANGUAGES = frozenset("""
aa ab af ak am an ar as av ay az ba be bg bi bm bn bo br bs ca ce ch co cs cv cy da de dv dz ee el en es et eu fa ff fi fj
fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz id ig ii ik is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw
ky lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn nr nv ny oc oj om or os pa pl ps pt qu rm rn
ro ru rw sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi wa
wo xh yi yo za zh zu
""".split())

# The SQL function place_codes_from_countries (migration 009 and schema.sql) holds the same list, and a test checks that
# they agree. A country added here after 009 is on main needs a new migration.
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
