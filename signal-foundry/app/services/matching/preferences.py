from types import SimpleNamespace

CATEGORIES = {
    "all": "All cleaning contracts",
    "commercial": "Office / commercial",
    "education": "Schools / education",
    "healthcare": "Healthcare",
    "windows": "Window cleaning",
    "specialist": "Deep / specialist cleaning",
    "hospitality": "Hospitality / accommodation",
    "janitorial": "Janitorial",
    "facilities": "Facilities cleaning",
}
CATEGORY_TERMS = {
    "commercial": ["office", "offices", "commercial"],
    "education": [
        "school",
        "schools",
        "education",
        "college",
        "academy",
        "academies",
        "university",
    ],
    "healthcare": ["hospital", "healthcare", "nhs", "clinical", "medical"],
    "windows": ["window cleaning", "window-cleaning", "windows"],
    "specialist": ["deep cleaning", "specialist cleaning", "carpet cleaning", "decontamination"],
    "hospitality": ["hotel", "hospitality", "accommodation", "housekeeping"],
    "janitorial": ["janitorial", "janitor"],
    "facilities": [
        "facilities",
        "facility",
        "building cleaning",
        "building-cleaning",
        "janitorial",
    ],
}
CATEGORY_CPVS = {
    "education": {"90919300"},
    "commercial": {"90919200"},
    "windows": {"90911300"},
    "janitorial": {"98341130"},
    "facilities": {"90911200"},
}
VALUE_BANDS = {
    "any": (None, None),
    "under_100k": (None, 99999),
    "100k_500k": (100000, 500000),
    "500k_1m": (500000, 1000000),
    "1m_plus": (1000000, None),
}


def prospect_profile(prospect):
    return SimpleNamespace(
        regions=prospect.coverage_regions or ([prospect.region] if prospect.region else []),
        coverage_postcode_areas=prospect.coverage_postcode_areas or [],
        service_categories=prospect.service_categories or [],
        nuts_codes=[],
        cpv_codes=[],
        include_keywords=[],
        exclude_keywords=[],
        minimum_value=None,
        maximum_value=None,
        minimum_match_score=prospect.minimum_match_score or 75,
    )


def realistic_profiles():
    common = dict(
        active=True,
        vertical="commercial_cleaning",
        digest_enabled=False,
        trial=True,
        minimum_match_score=75,
    )
    return [
        dict(
            common,
            company_name="South Wales Cleaning Ltd",
            email="south-wales@acceptance.invalid",
            regions=["Cardiff", "Newport", "Swansea", "South Wales"],
            minimum_value=20000,
            maximum_value=300000,
            service_categories=["commercial", "education", "windows"],
        ),
        dict(
            common,
            company_name="London Education Cleaning Ltd",
            email="london@acceptance.invalid",
            regions=["Greater London"],
            minimum_value=100000,
            maximum_value=1500000,
            service_categories=["education", "commercial"],
        ),
        dict(
            common,
            company_name="North West Facilities Ltd",
            email="north-west@acceptance.invalid",
            regions=["Greater Manchester", "Liverpool", "North West"],
            minimum_value=250000,
            service_categories=["commercial", "facilities", "janitorial"],
        ),
    ]
