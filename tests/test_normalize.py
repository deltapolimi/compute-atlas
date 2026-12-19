from compute_atlas.etl.loaders.epoch_data_centers import timeline_summary
from compute_atlas.etl.normalize import (
    OrgNames,
    country_code,
    org_key,
    parse_tagged_list,
    to_date,
)


def test_country_codes() -> None:
    assert country_code("United States") == "US"
    assert country_code("United States of America") == "US"
    assert country_code("Philippines (the)") == "PH"
    assert country_code("South Korea") == "KR"
    assert country_code("Italy") == "IT"
    assert country_code("it") == "IT"
    assert country_code("") is None
    assert country_code("Atlantis") is None


def test_tagged_list() -> None:
    assert parse_tagged_list("Oracle #confident, Crusoe #likely, Foo") == [
        ("Oracle", "confident"),
        ("Crusoe", "likely"),
        ("Foo", None),
    ]
    assert parse_tagged_list("") == []


def test_org_names_merge_spellings() -> None:
    names = OrgNames({"Azure": "Microsoft", "Nvidia": "NVIDIA"})
    assert names.display("Azure") == "Microsoft"
    assert names.display("NVIDIA") == "NVIDIA"
    assert names.display("nvidia") == "NVIDIA"
    assert names.display("Oracle Corporation") == "Oracle Corporation"
    assert names.display("Oracle") == "Oracle Corporation"
    assert org_key("Microsoft Corp.") == org_key("Microsoft")
    assert names.is_known("oracle")
    assert not names.is_known("Academia")


def test_dates() -> None:
    assert str(to_date("2025-07-22")) == "2025-07-22"
    assert str(to_date("2025-07")) == "2025-07-01"
    assert to_date("soon") is None


def test_timeline_status() -> None:
    from datetime import date

    rows = [
        {"Date": "2024-01-01", "Power (MW)": "0", "Buildings operational": "0"},
        {"Date": "2025-01-01", "Power (MW)": "100", "Buildings operational": "1"},
    ]
    assert timeline_summary(rows, date(2026, 1, 1)) == ("operational", date(2025, 1, 1))
    assert timeline_summary(rows, date(2024, 6, 1)) == ("under_construction", None)
    assert timeline_summary(rows, date(2023, 6, 1)) == ("planned", None)
    assert timeline_summary([], date(2026, 1, 1)) == (None, None)


def test_export_cells_cannot_become_formulas() -> None:
    from compute_atlas.exports import safe_cell

    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell(["-x", "y"]) == "'-x; y"
    assert safe_cell(-90.5) == -90.5
    assert safe_cell("Colossus 2") == "Colossus 2"
