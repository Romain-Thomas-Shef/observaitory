from pathlib import Path

import pytest

from pipeline.crossmatch import (
    Override,
    keys,
    load_overrides,
    match,
    normal_title,
    proposals,
    to_frame,
)
from pipeline.records import Record
from pipeline.store import load_stored
from pipeline.tests.factory import record, utc


def at(source: str, source_id: str, **changes: object) -> Record:
    return record(
        source_id, record_id=f"{source}:{source_id}", source=source, source_id=source_id, **changes
    )


def test_own_id_is_a_work_key() -> None:
    assert ("work", "hex:2609.00001") in keys(at("hexagon", "2609.00001"))
    assert ("work", "palomar:palomar-2026-08-08-000001") in keys(
        at("palomar", "PALOMAR-2026-08-08-000001")
    )


def test_aixiv_originals_give_work_keys() -> None:
    links = {
        "https://hexagonmath.org/2610.00216": "hex:2610.00216",
        "https://hexagonmath.org/abs/2610.00216v2": "hex:2610.00216",
        "https://palomar-registry.org/entry.html?id=PALOMAR-2026-08-20-000005&version=1": (
            "palomar:palomar-2026-08-20-000005"
        ),
        "https://github.com/openai/math/blob/d8a8/preprints/Games-September-23-2026/paper.pdf": (
            "openaimath:games-september-23-2026"
        ),
        "https://arxiv.org/abs/2009.03393v3": "arxiv:2009.03393",
        "https://zenodo.org/records/22702735": "doi:10.5281/zenodo.22702735",
        "https://doi.org/10.5281/zenodo.22164901": "doi:10.5281/zenodo.22164901",
    }
    for link, key in links.items():
        assert ("work", key) in keys(at("aixiv", "1", identifiers=[f"original: {link}"])), link
    assert keys(at("aixiv", "1", identifiers=["original: https://example.org/x"])) == {
        ("work", "aixiv:1")
    }


def test_an_arxiv_id_is_a_problem_only_where_the_problem_comes_from_it() -> None:
    assert ("work", "arxiv:2607.26305") in keys(
        at("hexagon", "1", identifiers=["arXiv: 2607.26305"])
    )
    assert ("problem", "arxiv:0805.3777") in keys(
        at("lefttosolve", "1", identifiers=["arXiv: 0805.3777"])
    )


def test_problem_keys_from_identifiers_and_titles() -> None:
    found = keys(
        at(
            "lefttosolve",
            "1",
            title="Erdős Problem #12 and A000045",
            identifiers=[
                "OEIS: A393858",
                "Erdős problem: 548",
                "MathOverflow: 77",
                "Mathematics Stack Exchange: 9",
            ],
        )
    )
    problems = {k for role, k in found if role == "problem"}
    assert problems == {
        "oeis:a393858",
        "erdos:548",
        "mathoverflow:77",
        "mse:9",
        "erdos:12",
        "oeis:a000045",
    }


@pytest.mark.parametrize(
    "title",
    [
        r"Erdos Problem \#125: Moment Bounds",
        r"Residual-Rank Stability (Erdos \#125)",
        r"A Lean 4 Formalization for Erd\H{o}s Problem \#125",
        r"On Erd{\H o}s problem 125",
        "An exact formula for Erdős' problem 125",
        "An exact formula for Erdős’s problem #125",
        "Erdo\u030bs problem 125",
        "Erdős 125: ternary and quaternary sums",
        "Sums of digits (Erdős 125, uniform variant)",
        "Erdős 125(ii): a uniform bound",
    ],
)
def test_erdos_problems_are_read_however_the_title_writes_them(title: str) -> None:
    assert ("problem", "erdos:125") in keys(at("aixiv", "1", title=title))


def test_years_and_names_are_not_erdos_problems() -> None:
    for title in (
        "An Erdős 1946 conjecture",
        "After Romanov 1934 and Erdős 1950",
        "Erdős (1973)",
        "The Erdős–Szekeres theorem",
        "Joins of odd cycles (Dirac, Erdős 3 | k)",
        "Erdős's 3 conjectures",
    ):
        assert not {k for role, k in keys(at("aixiv", "1", title=title)) if role == "problem"}, (
            title
        )
    assert ("problem", "erdos:548") in keys(at("aixiv", "1", title="Erdos problem 548 revisited"))


def test_a_copy_is_matched_to_its_original_and_named_by_it() -> None:
    original = at("hexagon", "2609.00102", identifiers=["arXiv: 2607.26305"], published_at=utc(5))
    copy = at(
        "aixiv",
        "2609.01184",
        identifiers=["original: https://arxiv.org/abs/2607.26305"],
        published_at=utc(3),
    )
    second = at(
        "aixiv",
        "2610.00001",
        identifiers=["original: https://hexagonmath.org/2609.00102"],
        published_at=utc(8),
    )
    [work] = match([original, copy, second])
    assert work.kind == "work"
    assert work.key == "hex:2609.00102"
    assert work.record_ids == ["aixiv:2609.01184", "hexagon:2609.00102", "aixiv:2610.00001"]
    assert work.first_record_id == "aixiv:2609.01184"
    assert work.aliases == ["arxiv:2607.26305"]


def test_problems_are_one_key_and_never_chained() -> None:
    a = at("lefttosolve", "a", identifiers=["OEIS: A000001"])
    b = at("palomar", "b", title="A000001 and A000002")
    c = at("aixiv", "c", title="On A000002")
    problems = {e.key: e.record_ids for e in match([a, b, c]) if e.kind == "problem"}
    assert problems == {
        "oeis:a000001": ["lefttosolve:a", "palomar:b"],
        "oeis:a000002": ["aixiv:c", "palomar:b"],
    }


def test_only_active_results_on_two_sources_are_kept() -> None:
    one_source = [at("lefttosolve", "a", title="A000001"), at("lefttosolve", "b", title="A000001")]
    assert match(one_source) == []
    withdrawn = at("palomar", "c", title="A000001", status="withdrawn", withdrawn_at=utc(9))
    follow_up = at("palomar", "d", title="A000001", kind="follow_up", parent_id="palomar:x")
    assert match([*one_source, withdrawn, follow_up]) == []
    [problem] = match([*one_source, at("aixiv", "e", title="A000001")])
    assert problem.label == "OEIS A000001"
    assert problem.match_rules == ["exact:oeis"] * 3


def test_a_work_is_never_matched_to_a_problem() -> None:
    paper = at("aixiv", "1", identifiers=["original: https://arxiv.org/abs/0805.3777"])
    problem = at("lefttosolve", "2", identifiers=["arXiv: 0805.3777"])
    assert match([paper, problem]) == []


def test_registry_table() -> None:
    frame = to_frame(
        match([at("lefttosolve", "a", title="A000001"), at("aixiv", "b", title="A000001")])
    )
    assert frame.columns == [
        "kind",
        "key",
        "aliases",
        "label",
        "field",
        "record_ids",
        "first_record_id",
        "match_rules",
    ]
    assert frame.height == 1
    assert to_frame([]).height == 0


LONG = "A linear bound for piercing axis-parallel rectangles"


def test_titles_are_normalised_keeping_tex_content() -> None:
    assert normal_title("Existence of the $q$-Colorability Threshold") == (
        "existence of the q colorability threshold"
    )
    assert normal_title("Counting is $\\#\\mathsf{P}$-complete") == "counting is p complete"


def test_identical_long_titles_are_one_work() -> None:
    a = at("aixiv", "1", title=LONG)
    b = at("palomar", "2", title=LONG.upper() + ".")
    [work] = match([a, b])
    assert work.key == "palomar:2"
    assert work.aliases == []
    assert work.match_rules == ["exact:title", "exact:palomar,title"]


def test_short_titles_and_non_paper_sources_are_not_matched_by_title() -> None:
    title = "Notes on Erdős Problem #254"
    short = [at("aixiv", "1", title=title), at("palomar", "2", title=title)]
    assert [e.kind for e in match(short)] == ["problem"]
    assert match([at("aixiv", "1", title=LONG), at("lefttosolve", "2", title=LONG)]) == []


def test_overrides_match_a_work_and_a_problem() -> None:
    a = at("aixiv", "1", title="One title for this")
    b = at("hexagon", "2", title="Another title for that")
    c = at("lefttosolve", "3", identifiers=["OEIS: A000001"])
    overrides = [
        Override("match", ["aixiv:1", "hexagon:2"]),
        Override("match", ["aixiv:1", "lefttosolve:3"], "oeis:a000001"),
    ]
    entities = {e.kind: e for e in match([a, b, c], overrides)}
    assert entities["work"].record_ids == ["aixiv:1", "hexagon:2"]
    assert entities["work"].match_rules == ["override", "override"]
    assert entities["problem"].key == "oeis:a000001"
    assert dict(
        zip(entities["problem"].record_ids, entities["problem"].match_rules, strict=True)
    ) == {
        "aixiv:1": "override",
        "lefttosolve:3": "exact:oeis",
    }


def test_a_split_takes_records_out_of_a_match() -> None:
    a = at("aixiv", "1", title=LONG)
    b = at("palomar", "2", title=LONG)
    assert match([a, b], [Override("split", ["aixiv:1", "palomar:2"])]) == []


def test_overrides_are_read_from_yaml(tmp_path: Path) -> None:
    assert load_overrides(tmp_path / "missing.yaml") == []
    path = tmp_path / "overrides.yaml"
    path.write_text("- action: match\n  records: [a:1, b:2]\n  key: OEIS:A000001\n  reason: x\n")
    assert load_overrides(path) == [Override("match", ["a:1", "b:2"], "oeis:a000001")]
    path.write_text("- action: merge\n  records: [a:1, b:2]\n")
    with pytest.raises(ValueError, match="match or a split"):
        load_overrides(path)


def test_an_exclusion_has_only_ids_and_a_date(tmp_path: Path) -> None:
    path = tmp_path / "overrides.yaml"
    path.write_text("- action: exclude\n  records: [a:1]\n  date: 2026-01-11\n")
    assert load_overrides(path) == [Override("exclude", ["a:1"])]
    for wrong in ("  reason: x\n  date: 2026-01-11\n", ""):
        path.write_text("- action: exclude\n  records: [a:1]\n" + wrong)
        with pytest.raises(ValueError, match="nothing else"):
            load_overrides(path)


def test_official_overrides_name_records_we_hold() -> None:
    """A mistyped id would silently leave an item on the site after its removal was asked."""
    root = Path("data")
    named = {rid for o in load_overrides(root / "overrides.yaml") for rid in o.records}
    held = {rid for s in {r.split(":")[0] for r in named} for rid in load_stored(root, s)}
    assert named <= held, f"unknown records: {sorted(named - held)}"


def test_close_titles_are_proposed_not_matched() -> None:
    a = at(
        "aixiv", "1", title="Strict Dirichlet Pólya inequality on simply connected planar domains"
    )
    b = at(
        "palomar",
        "2",
        title="Strict Dirichlet Pólya Inequality for Simply Connected Planar Domains",
    )
    c = at(
        "aixiv", "3", title="Strict Dirichlet Pólya inequality for simply connected planar domain"
    )
    records = [a, b, c]
    entities = match(records)
    assert entities == []
    found = proposals(records, entities)
    assert found["record_a"].to_list() == ["aixiv:3", "aixiv:1"]
    assert set(found["record_b"].to_list()) == {"palomar:2"}
    assert found["score"].min() >= 90
    decided = [Override("split", ["aixiv:1", "palomar:2"])]
    assert proposals(records, entities, decided)["record_a"].to_list() == ["aixiv:3"]


def test_skydex_site_pages_are_not_findings() -> None:
    linked = at(
        "askully",
        "ASK-1",
        identifiers=["original: https://skydex.org/t/stars", "original: https://skydex.org/abc"],
    )
    assert {k for _, k in keys(linked) if k.startswith("skydex:")} == {"skydex:abc"}


@pytest.mark.parametrize("dex", ["earthdex", "pastdex"])
def test_a_link_to_a_finding_of_a_sister_of_skydex_is_the_same_work(dex: str) -> None:
    links = [f"original: https://{dex}.org/u/someone", f"original: https://{dex}.org/abc"]
    linked = at("askully", "ASK-1", identifiers=links)
    assert {k for _, k in keys(linked) if k.startswith(f"{dex}:")} == {f"{dex}:abc"}
