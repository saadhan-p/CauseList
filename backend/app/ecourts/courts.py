"""Court complex definitions for Bengaluru Urban (state_code=3, dist_code=20)."""

from __future__ import annotations

from dataclasses import dataclass

BENGALURU_STATE_CODE = "3"
BENGALURU_DISTRICT_CODE = "20"


@dataclass(frozen=True)
class CourtComplex:
    key: str
    name: str
    short_name: str
    complex_code: str
    establishment_codes: tuple[str, ...] = ()
    state_code: str = BENGALURU_STATE_CODE
    district_code: str = BENGALURU_DISTRICT_CODE


BENGALURU_COMPLEXES: dict[str, CourtComplex] = {
    "cmm": CourtComplex(
        key="cmm",
        name="CMM Court Complex, Bangalore",
        short_name="CMM",
        complex_code="1030134",
        establishment_codes=(),
    ),
    "city_civil": CourtComplex(
        key="city_civil",
        name="City Civil Court Complex, Bangalore",
        short_name="City Civil",
        complex_code="1030135",
        establishment_codes=(),
    ),
    "nyaya_degula": CourtComplex(
        key="nyaya_degula",
        name="NyayaDegula Court Complex Bangalore",
        short_name="Nyaya Degula",
        complex_code="1030136",
        establishment_codes=(),
    ),
    "small_causes": CourtComplex(
        key="small_causes",
        name="SmallCauses Court Complex,Bangalore",
        short_name="Small Causes",
        complex_code="1030137",
        establishment_codes=(),
    ),
    "mayo_hall": CourtComplex(
        key="mayo_hall",
        name="Mayo Hall Court Complex, Bangalore",
        short_name="Mayo Hall",
        complex_code="1030138",
        establishment_codes=(),
    ),
    "commercial_court": CourtComplex(
        key="commercial_court",
        name="COMMERCIAL COURT COMPLEX",
        short_name="Commercial Court",
        complex_code="1030210",
        establishment_codes=(),
    ),
}

CMM = BENGALURU_COMPLEXES["cmm"]
CITY_CIVIL = BENGALURU_COMPLEXES["city_civil"]
NYAYA_DEGULA = BENGALURU_COMPLEXES["nyaya_degula"]
SMALL_CAUSES = BENGALURU_COMPLEXES["small_causes"]
MAYO_HALL = BENGALURU_COMPLEXES["mayo_hall"]
COMMERCIAL_COURT = BENGALURU_COMPLEXES["commercial_court"]


def list_court_complexes() -> list[CourtComplex]:
    """Return all 6 configured Bengaluru Urban court complexes."""
    return list(BENGALURU_COMPLEXES.values())


def get_court_complex(complex_key: str) -> CourtComplex:
    """Resolve a complex by key, short name, or complex code."""
    raw = complex_key.strip()
    normalized = raw.lower().replace("-", "_").replace(" ", "_")
    if normalized in BENGALURU_COMPLEXES:
        return BENGALURU_COMPLEXES[normalized]

    for complex_cfg in BENGALURU_COMPLEXES.values():
        if raw == complex_cfg.complex_code:
            return complex_cfg
        if normalized == complex_cfg.short_name.lower().replace(" ", "_"):
            return complex_cfg

    valid = ", ".join(BENGALURU_COMPLEXES.keys())
    raise KeyError(f"Unknown Bengaluru complex '{complex_key}'. Expected one of: {valid}")
