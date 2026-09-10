from __future__ import annotations

from app.importers import build_material


def test_json_import_is_structured() -> None:
    material = build_material(
        "",
        [
            (
                "listings.json",
                "application/json",
                b'{"title":"Piso","price":300000,"built_area_m2":75}',
            )
        ],
    )
    assert len(material.structured) == 1
    assert material.structured[0].price == 300000
    assert material.text == ""


def test_csv_import_converts_numeric_fields() -> None:
    material = build_material(
        "",
        [
            (
                "listings.csv",
                "text/csv",
                b"title,price,built_area_m2,neighborhood\nPiso,350000,80,la Sagrera\n",
            )
        ],
    )
    assert material.structured[0].built_area_m2 == 80
    assert material.structured[0].neighborhood == "la Sagrera"


def test_spanish_semicolon_csv_parses_thousands() -> None:
    material = build_material(
        "",
        [
            (
                "listings.csv",
                "text/csv",
                "title;price;built_area_m2\nPiso;350.000;80\n".encode(),
            )
        ],
    )
    assert material.structured[0].price == 350000


def test_pasted_json_does_not_require_ai() -> None:
    material = build_material(
        '{"title":"Piso","price":300000,"built_area_m2":75}',
        [],
    )
    assert len(material.structured) == 1
    assert material.text == ""
