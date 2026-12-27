"""The file of the sky map (spec.md §8.4)."""

from pathlib import Path

import pytest

from pipeline import crossmatch
from pipeline.sky import (
    catalogue,
    catalogues_named,
    files,
    gaia,
    galactic,
    label,
    named_positions,
    objects,
    separation,
)
from pipeline.tests.factory import utc
from pipeline.tests.test_search import SOURCES, at, sources

SKYDEX = """
skydex:
  name: Skydex
  adapter: skydex
  field: astronomy
  homepage: https://skydex.org
  enabled: true
"""


def close(a: tuple[float, float], b: tuple[float, float], arcmin: float = 1) -> bool:
    return separation(a, b) < arcmin / 60


def test_gaia_numbers_hold_the_position() -> None:
    # HD 110432 (Gaia DR3 6055103928246312960) is at 190.71, -63.06.
    assert close(gaia(6055103928246312960), (190.7086, -63.0584), 2)


@pytest.mark.parametrize(
    ("name", "position"),
    [
        ("WISEA J012655.02-481723.3", (21.72925, -48.28981)),
        ("2MASS J05082729−2101444", (77.11371, -21.02900)),
        ("PSR J0437-4715", (69.25, -47.25)),
        ("ICRS 10.5 -2.25", (10.5, -2.25)),
        ("field at RA 150.1, Dec 2.2", (150.1, 2.2)),
    ],
)
def test_names_that_carry_their_position(name: str, position: tuple[float, float]) -> None:
    found = named_positions(name)
    assert found is not None and close(found, position)


@pytest.mark.parametrize("name", ["TIC 354605294", "HD 110432", "NGC 1275"])
def test_names_without_a_position(name: str) -> None:
    assert named_positions(name) is None


def test_galactic_centre() -> None:
    longitude, latitude = galactic(266.405, -28.936)
    assert min(longitude, 360 - longitude) < 0.05 and abs(latitude) < 0.05


def test_catalogues() -> None:
    names = ["Gaia DR3 1", "TIC 2", "WISEA J0126", "CWISE J1", "2MASS J0", "M 31", "NGC 1275"]
    names += ["RACS-MID1 J035919.9-482405", "1eRASS J063153.4-471955"]
    assert [catalogue(n) for n in names] == [
        "Gaia", "TIC", "WISE", "WISE", "2MASS", "Other", "NGC / IC", "RACS", "eRASS",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("identifier", "name"),
    [
        ("K2-18 b", "K2-18 b"),
        ("[KRL2007b] 324", "[KRL2007b] 324"),
        ("NOVEL_GALAH_S01 (refuted peak RA=243.524 Dec=-25.767)", "NOVEL_GALAH_S01"),
        ("X Persei = 4U 0352+309 = HD 24534", "X Persei"),
        ("Lead: NSC DR2 171097_14937 (Gaia DR3 6083502733038669056)", "NSC DR2 171097_14937"),
        ("Skydex PR 532 (Roman J100000.94+023101.1), PR 533", None),
        (None, None),
    ],
)
def test_names_are_shown_without_remarks(identifier: str | None, name: str | None) -> None:
    assert label(identifier) == name


def test_every_catalogue_named_by_a_contribution() -> None:
    names = [
        "KIC 6448982 = Gaia DR4 2077614911039516928 = 2MASS J19350826+4150345",
        "HD 113770 (Gaia DR4 1527477184355484544)",
        "CD−32 1567",
        "PSO J298.9805+16.8834",
        "AT 2026amvq",
        "ELG-54",
        "Roman WFI program 1084",
        "doi:10.5281/zenodo.25165857",
    ]
    assert catalogues_named(names) == {
        "KIC", "Gaia", "2MASS", "HD", "BD / CD / CPD", "Pan-STARRS", "AT / SN",
    }  # fmt: skip


def test_the_position_given_comes_first() -> None:
    given = at(
        "skydex", "a", position=[10.0, 20.0], identifiers=["TIC 1", "Gaia DR3 123456789012345678"]
    )
    assert objects(given) == [("TIC 1", 10.0, 20.0)]
    by_gaia = at(
        "skydex", "b", identifiers=["WISEA J012655.02-481723.3", "Gaia DR3 6055103928246312960"]
    )
    assert [o[0] for o in objects(by_gaia)] == ["Gaia DR3 6055103928246312960"]
    # Two names of one object are one object.
    by_names = at(
        "skydex", "c", identifiers=["2MASS J01265503-4817220", "WISEA J012655.02-481723.3"]
    )
    assert [o[0] for o in objects(by_names)] == ["2MASS J01265503-4817220"]
    assert objects(at("skydex", "d", identifiers=["TIC 1"])) == []


def test_the_sky_file(tmp_path: Path) -> None:
    records = [
        at("skydex", "star", position=[10.0, 20.0], identifiers=["TIC 1"], subfield="Stars"),
        # Another result on the same star, a few arcseconds away: one object.
        at(
            "skydex",
            "again",
            position=[10.0005, 20.0],
            identifiers=["Gaia DR3 1"],
            subfield="Stars",
            published_at=utc(3),
        ),  # fmt: skip
        at(
            "skydex",
            "audit",
            kind="follow_up",
            parent_id="skydex:star",
            position=[50.0, 5.0],
            published_at=utc(4),
        ),  # fmt: skip
        at(
            "skydex",
            "batch",
            batch_size=2,
            objects=[[1.0, 1.0], [2.0, 2.0]],
            object_names=["TIC 7 (tier A)", None],
            subfield="Galaxies",
            published_at=utc(2),
        ),  # fmt: skip
        at("skydex", "rock", position=[30.0, 0.0], identifiers=["WISE 9"], subfield="Solar System"),
        at("skydex", "survey", identifiers=["TIC 5"], subfield="Stars"),
        at(
            "example",
            "copy",
            identifiers=["original: https://skydex.org/star"],
            published_at=utc(5),
        ),  # fmt: skip
        at("skydex", "late", position=[40.0, 0.0], published_at=utc(25)),
        at("skydex", "maths", position=[40.0, 0.0], field="mathematics"),
    ]
    entities = crossmatch.match(records)
    sky = files(sources(tmp_path, SKYDEX + SOURCES), records, entities, utc(20).date())["sky.json"]
    titles = [row[0] for row in sky["rows"]]
    assert titles == ["audit", "again", "batch", "star"]
    # Of everything but the Solar System, the copy, the late and the other field.
    assert (sky["total"], sky["placed"]) == (5, 4)
    # Results only, the copy under its first posting: star, again, batch, survey, and rock, which
    # is not on the map.
    assert (sky["results"], sky["naming"]) == (5, 4)
    assert sky["named"] == [("TIC", 2), ("Gaia", 1), ("WISE", 1)]
    assert sky["categories"] == ["Galaxies", "Stars", "None"]
    ((name, ra, dec, _, _, category, catalogue_, results, rows),) = sky["objects"]
    assert (name, ra, dec, results) == ("TIC 1", 10.0, 20.0, 2)
    # The follow-up is listed with its result's object, and does not add to its size.
    assert [titles[i] for i in rows] == ["audit", "again", "star"]
    # Each row ends with the row of the result it follows up, or -1 for a result.
    assert [row[4] for row in sky["rows"]] == [3, -1, -1, -1]
    assert sky["categories"][category] == "Stars"
    assert sky["catalogues"][catalogue_] in ("TIC", "Gaia")
    # Each batch object ends with its batch's row and category, its own catalogue and its name.
    tic, none = (sky["catalogues"].index(name) for name in ("TIC", "None"))
    assert [b[:2] + b[4:] for b in sky["batch"]] == [
        [1.0, 1.0, 2, 0, tic, "TIC 7"],
        [2.0, 2.0, 2, 0, none, None],
    ]


def test_a_batch_without_names_and_a_catalogue_only_lists_use(tmp_path: Path) -> None:
    named = {"objects": [[1.0, 1.0]], "object_names": ["FASHI J0004"], "batch_size": 1}
    records = [
        at("skydex", "a", **named),
        at("skydex", "b", objects=[[2.0, 2.0]], batch_size=1),
    ]
    sky = files(sources(tmp_path, SKYDEX), records, [], utc(20).date())["sky.json"]
    assert sky["catalogues"] == ["FASHI", "Other", "None"]
    assert sorted((b[0], b[6], b[7]) for b in sky["batch"]) == [
        (1.0, 0, "FASHI J0004"),
        (2.0, 2, None),
    ]


def test_a_follow_up_whose_result_is_missing_is_still_one(tmp_path: Path) -> None:
    records = [at("skydex", "a", position=[1.0, 2.0], kind="follow_up", parent_id="skydex:gone")]
    made = files(sources(tmp_path, SKYDEX + SOURCES), records, [], utc(20).date())
    assert [row[4] for row in made["sky.json"]["rows"]] == [-2]


def test_the_first_posting_of_a_day_is_the_earliest_by_time(tmp_path: Path) -> None:
    records = [
        at("skydex", "star", position=[10.0, 20.0], published_at=utc(3, 9)),
        at(
            "example",
            "copy",
            identifiers=["original: https://skydex.org/star"],
            published_at=utc(3, 18),
        ),  # fmt: skip
    ]
    entities = crossmatch.match(records)
    sky = files(sources(tmp_path, SKYDEX + SOURCES), records, entities, utc(20).date())["sky.json"]
    assert [row[0] for row in sky["rows"]] == ["star"]
