"""The files of "Mathematics, by area" and "Computer science, by area" (spec.md §8.4)."""

from datetime import date
from pathlib import Path

import pytest

from pipeline import areas
from pipeline.areas import files, load
from pipeline.crossmatch import Entity
from pipeline.tests.factory import utc
from pipeline.tests.test_search import at, sources

END = date(2026, 1, 20)


def test_the_list_covers_every_area() -> None:
    fields = areas.default().fields
    maths, cs = fields["mathematics"], fields["computer_science"]
    assert (len(maths.names), len(cs.names)) == (32, 40)
    assert maths.subject("number theory") == "math.NT"  # same name, case aside
    assert maths.subject("PDEs") == "math.AP"  # through the list
    assert maths.subject("Cooking") is None
    assert cs.subject("Computational Complexity") == "cs.CC"
    assert cs.has_subject("Computer Science") and cs.subject("Computer Science") is None
    assert areas.default().code("math-ph") == "math.MP"


def test_a_listed_subject_must_go_to_a_known_area(tmp_path: Path) -> None:
    path = tmp_path / "areas.yaml"
    path.write_text(
        "fields:\n  mathematics:\n    prefix: math\n    areas:\n      math.NT: Number theory\n"
        "    lefttosolve:\n      Odd: math.XX\n"
    )
    with pytest.raises(ValueError, match="math.XX"):
        load(path)


RECORDS = [
    at("hexagon", "h1", identifiers=["subject: math.NT"], published_at=utc(5)),
    at("hexagon", "h2", identifiers=["subject: math-ph"], published_at=utc(5)),
    at("hexagon", "h3", identifiers=["subject: cs.CC"], published_at=utc(5)),
    at(
        "palomar",
        "p1",
        identifiers=["arXiv class: math.CO", "arXiv class: cs.DS"],
        published_at=utc(6),
    ),
    at("palomar", "p2", identifiers=["arXiv class: cs.DS"], published_at=utc(6)),
    at("aixiv", "a1", field="mathematics", subfield="Number Theory", published_at=utc(7)),
    at("aixiv", "a2", field="computer_science", subfield="Computer science", published_at=utc(7)),
    at("clawxiv", "x1", field="computer_science", subfield="Machine learning", published_at=utc(7)),
    at("clawxiv", "x2", field="biology", subfield="Neurons and cognition", published_at=utc(7)),
    at(
        "clawrxiv", "r1", field="computer_science", subfield="Computer science", published_at=utc(7)
    ),
    at("askully", "k1", subfield="Combinatorics (math.CO)", published_at=utc(7)),
    # Left to Solve: two areas count in each; no subject, or subjects not read yet, are not
    # counted; an unknown subject is reported.
    at("lefttosolve", "l1", subjects=["Number Theory", "PDEs"], published_at=utc(8)),
    at("lefttosolve", "l2", subjects=["Computer Science"], published_at=utc(8)),
    at(
        "lefttosolve",
        "l3",
        subjects=["Computational Complexity", "Combinatorics"],
        published_at=utc(8),
    ),
    at("lefttosolve", "l4", subjects=[], published_at=utc(8)),
    at("lefttosolve", "l5", published_at=utc(8)),
    at("lefttosolve", "l6", subjects=["Cooking"], published_at=utc(8)),
    # Withdrawn, or after the last full day: left out.
    at(
        "hexagon",
        "h4",
        identifiers=["subject: math.NT"],
        status="withdrawn",
        withdrawn_at=utc(9),
        published_at=utc(5),
    ),
    at("hexagon", "h5", identifiers=["subject: math.NT"], published_at=utc(25)),
]


def test_mathematics(tmp_path: Path) -> None:
    out = files(sources(tmp_path), RECORDS, [], END, areas.default())["mathematics.json"]
    # h1, h2, p1 (its first class), a1, k1, l1, l3
    assert out["total"] == 7
    assert out["areas"][:3] == [
        ["math.CO", "Combinatorics", 3, 0],
        ["math.NT", "Number theory", 3, 0],
        ["math.AP", "Analysis of PDEs", 1, 0],
    ]
    assert out["uncategorised"] == 1
    assert out["elsewhere"] == 1  # l2, in computer science only
    assert out["unmatched"] == ["Cooking"]
    assert ["PDEs", "math.AP", "Analysis of PDEs"] in out["list"]


def test_computer_science(tmp_path: Path) -> None:
    out = files(sources(tmp_path), RECORDS, [], END, areas.default())["computer-science.json"]
    # h3, p2, x1, l3
    assert out["total"] == 4
    assert out["areas"] == [
        ["cs.CC", "Computational complexity", 2, 0],
        ["cs.DS", "Data structures and algorithms", 1, 0],
        ["cs.LG", "Machine learning", 1, 0],
    ]
    assert out["known"] == 40
    # Only "Computer science", or Left to Solve's "Computer Science" alone: no area.
    noted = {name: n for name, n in out["noArea"]}
    assert noted == {"aixiv": 1, "clawrxiv": 1, "lefttosolve": 1}


def test_a_copy_counts_once_under_the_first_posting_with_an_area(tmp_path: Path) -> None:
    records = [
        at("aixiv", "a1", field="mathematics", subfield="Combinatorics", published_at=utc(9)),
        at("hexagon", "h1", identifiers=["subject: math.NT"], published_at=utc(6)),
        # The first posting has no area: the next one counts.
        at("palomar", "p1", published_at=utc(3)),
    ]
    work = Entity(
        "work",
        "doi:10.1/x",
        [],
        "",
        "mathematics",
        [r.record_id for r in records],
        "palomar:p1",
        [],
    )
    out = files(sources(tmp_path), records, [work], END, areas.default())["mathematics.json"]
    assert out["total"] == 1
    assert out["areas"] == [["math.NT", "Number theory", 1, 0]]
    assert out["copies"] == 1


def test_the_last_seven_days(tmp_path: Path) -> None:
    records = [
        # Before the 7 days, which end on the last full day (20 January) and start on the 14th.
        at("hexagon", "h1", identifiers=["subject: math.NT"], published_at=utc(13, 23)),
        at("hexagon", "h2", identifiers=["subject: math.NT"], published_at=utc(14, 0)),
        at("hexagon", "h3", identifiers=["subject: math.NT"], published_at=utc(20, 23)),
        # After the last full day: in neither count.
        at("hexagon", "h4", identifiers=["subject: math.NT"], published_at=utc(21, 0)),
        at("askully", "k1", subfield="Combinatorics (math.CO)", published_at=utc(2)),
    ]
    out = files(sources(tmp_path), records, [], END, areas.default())["mathematics.json"]
    assert out["areas"] == [["math.NT", "Number theory", 3, 2], ["math.CO", "Combinatorics", 1, 0]]


def test_build_gives_each_area_its_counted_records(tmp_path: Path) -> None:
    built = areas.build(sources(tmp_path), RECORDS, [], END, areas.default())
    assert sorted(built.members["math.NT"]) == ["aixiv:a1", "hexagon:h1", "lefttosolve:l1"]
    assert built.members["cs.CC"] == ["hexagon:h3", "lefttosolve:l3"]
    assert built.names["cs.LG"] == "Machine learning"
    for name, data in built.files.items():
        counts = {code: n for code, _, n, _ in data["areas"]}
        assert counts == {code: len(built.members[code]) for code in counts}, name
