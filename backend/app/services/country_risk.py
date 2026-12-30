"""Countries on the FATF's two public lists, as published on 30 October 2026.

FATF updates them each February, June and October. When it does, edit these sets and AS_OF.
https://www.fatf-gafi.org/en/countries/black-and-grey-lists.html
"""
AS_OF = "30 October 2026"
CALL_FOR_ACTION = {"north korea", "iran", "myanmar"}
INCREASED_MONITORING = {
    "angola", "bolivia", "bosnia and herzegovina", "cameroon", "haiti", "iraq", "kenya", "kuwait", "laos", "lebanon", "nepal",
    "papua new guinea", "south sudan", "syria", "venezuela", "vietnam", "british virgin islands", "yemen",
}
ALIASES = {
    "kp": "north korea", "prk": "north korea", "dprk": "north korea", "democratic people's republic of korea": "north korea",
    "ir": "iran", "irn": "iran", "islamic republic of iran": "iran", "iran, islamic republic of": "iran", "mm": "myanmar", "mmr": "myanmar", "burma": "myanmar",
    "ao": "angola", "ago": "angola", "bo": "bolivia", "bol": "bolivia", "ba": "bosnia and herzegovina", "bih": "bosnia and herzegovina", "bosnia": "bosnia and herzegovina",
    "cm": "cameroon", "cmr": "cameroon", "ht": "haiti", "hti": "haiti", "iq": "iraq", "irq": "iraq", "ke": "kenya", "ken": "kenya", "kw": "kuwait", "kwt": "kuwait",
    "la": "laos", "lao": "laos", "lao pdr": "laos", "lb": "lebanon", "lbn": "lebanon", "np": "nepal", "npl": "nepal", "pg": "papua new guinea", "png": "papua new guinea",
    "ss": "south sudan", "ssd": "south sudan", "sy": "syria", "syr": "syria", "syrian arab republic": "syria", "ve": "venezuela", "ven": "venezuela",
    "vn": "vietnam", "vnm": "vietnam", "viet nam": "vietnam", "vg": "british virgin islands", "vgb": "british virgin islands", "bvi": "british virgin islands",
    "virgin islands (uk)": "british virgin islands", "virgin islands (british)": "british virgin islands", "virgin islands, british": "british virgin islands",
    "ye": "yemen", "yem": "yemen",
}


def listed(country: str | None) -> tuple[str, str] | None:
    """(country, list name) when the country is on a FATF list"""
    name = " ".join((country or "").lower().replace("’", "'").split())
    name = ALIASES.get(name, name)
    if name in CALL_FOR_ACTION:
        return name, "call for action"
    return (name, "increased monitoring") if name in INCREASED_MONITORING else None
