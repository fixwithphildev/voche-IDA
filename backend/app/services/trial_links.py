"""Where "Contact the trial team" leads."""
from typing import Mapping

REGISTRY_URL = "https://clinicaltrials.gov/study/{nct_id}"
ESPERITY_URL = "https://id-alliance.org/clinical-trial"


def contact_url_for(trial: Mapping) -> str:
    """The trial team's own link, else its ClinicalTrials.gov page, else the Esperity search."""
    if trial["external_contact_url"]:
        return trial["external_contact_url"]
    nct_id = trial["nct_id"] or ""
    return REGISTRY_URL.format(nct_id=nct_id) if nct_id.startswith("NCT") else ESPERITY_URL
