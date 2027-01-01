"""Searching the records with query.py, as an agent would run it."""

from pathlib import Path

from pipeline.tests.skills.example import run_script


def ids(out: dict) -> list[str]:
    return [r["record_id"] for r in out["results"]]


def test_words_start_words_of_the_title_category_or_ai(cache: Path) -> None:
    code, out = run_script("query.py", "dark", "compan", cache=cache)
    assert code == 0, out
    assert ids(out) == ["skydex:hd-1-companion"]
    assert out["results"][0]["title"] == "A dark companion to HD 1, revised"
    assert ids(run_script("query.py", "binary", cache=cache)[1]) == ["skydex:hd-1-companion"]
    assert ids(run_script("query.py", "opus", cache=cache)[1]) == ["skydex:hd-1-companion"]
    assert run_script("query.py", "the", cache=cache)[0] == 1


def test_identifiers_find_every_record_of_a_problem_or_work(cache: Path) -> None:
    _, out = run_script("query.py", "--id", "erdos 1", cache=cache)
    assert out["identifier_key"] == "erdos:1"
    assert ids(out) == ["lefttosolve:erdos-1"]
    _, out = run_script("query.py", "--id", "2601.00001", cache=cache)
    assert sorted(ids(out)) == ["aixiv:2601.00002", "skydex:hd-1-companion"]
    _, out = run_script("query.py", "--id", "A000045", cache=cache)
    assert ids(out) == ["aixiv:2601.00002"]
    _, out = run_script("query.py", "--id", "HD 1", cache=cache)
    assert ids(out) == ["skydex:hd-1-companion"]


def test_an_identifier_finds_the_copies_matched_by_title(cache: Path) -> None:
    # The disabled source's paper has the title of an aiXiv paper: one work, by the registry.
    _, out = run_script("query.py", "--id", "openaimath:paper-1", cache=cache)
    assert sorted(ids(out)) == ["aixiv:2601.00002", "skydex:hd-1-companion"]
    _, out = run_script("query.py", "--id", "aixiv:2601.00002", "--entities", cache=cache)
    (work,) = [e for e in out["results"][0]["entities"] if e["kind"] == "work"]
    assert sorted(work["record_ids"]) == [
        "aixiv:2601.00002",
        "openaimath:paper-1",
        "skydex:hd-1-companion",
    ]


def test_withdrawn_and_excluded_records(cache: Path) -> None:
    _, out = run_script("query.py", "--source", "aixiv", cache=cache)
    assert ids(out) == ["aixiv:2601.00002"]
    _, out = run_script("query.py", "--source", "aixiv", "--status", "all", cache=cache)
    assert sorted(ids(out)) == ["aixiv:2601.00002", "aixiv:2601.00003"]
    _, out = run_script("query.py", "excluded", "--status", "all", cache=cache)
    assert out["total"] == 0


def test_follow_ups_and_steps(cache: Path) -> None:
    _, out = run_script("query.py", "--id", "skydex:hd-1-companion", "--follow-ups", cache=cache)
    assert out["results"][0]["follow_up_count"] == 1
    assert out["results"][0]["follow_ups"][0]["record_id"] == "skydex:hd-1-check"
    _, out = run_script("query.py", "--parent", "lefttosolve:erdos-2", cache=cache)
    assert ids(out) == ["lefttosolve:erdos-2-step-2", "lefttosolve:erdos-2-step-1"]  # newest first


def test_filters(cache: Path) -> None:
    run = lambda *a: ids(run_script("query.py", *a, cache=cache)[1])  # noqa: E731
    assert run("--field", "astronomy", "--kind", "result") == [
        "skydex:ngc-2-fade",
        "skydex:hd-1-companion",
    ]
    assert run("--since", "2026-01-04", "--until", "2026-01-04") == ["lefttosolve:erdos-2-step-2"]
    assert run("--subject", "number") == ["lefttosolve:erdos-1"]
    assert run("--category", "math.nt") == ["aixiv:2601.00002"]
    assert run("--ai-company", "Anthropic") == ["skydex:hd-1-companion", "lefttosolve:erdos-1"]
    assert run("--ai-model", "GPT-5") == ["lefttosolve:erdos-1"]
    assert run("--sort", "oldest", "--limit", "1", "--offset", "1") == ["skydex:hd-1-companion"]


def test_disabled_sources_and_unknown_ones(cache: Path) -> None:
    assert run_script("query.py", "--source", "nowhere", cache=cache)[0] == 1
    # A disabled source is read only when asked for.
    assert "openaimath:paper-1" not in ids(
        run_script("query.py", "--status", "all", cache=cache)[1]
    )
    assert ids(run_script("query.py", "--source", "openaimath", cache=cache)[1]) == [
        "openaimath:paper-1"
    ]
    assert run_script("query.py", "--limit", "-1", cache=cache)[0] == 2  # refused by argparse


def test_table_and_csv(cache: Path) -> None:
    _, table = run_script("query.py", "dark", "--format", "table", cache=cache)
    assert "A dark companion to HD 1, revised" in table
    assert table.rstrip().endswith("Each record links to its page on its platform.")
    _, text = run_script("query.py", "--id", "erdos 1", "--format", "csv", cache=cache)
    header, row = text.splitlines()[:2]
    assert header.startswith("record_id,source,kind")
    assert "GPT-5; Claude Code" in row


def test_full_rows_add_keys_and_grouped_ai(cache: Path) -> None:
    _, out = run_script("query.py", "--id", "erdos 1", "--full", cache=cache)
    row = out["results"][0]
    assert "erdos:1" in row["canonical_keys"]
    assert row["ai_declared"] == ["GPT-5 (OpenAI, model)", "Claude Code (Anthropic, tool)"]
    assert row["published_at"].startswith("2026-01-01T12:00:00")


def test_errors_are_json_with_exit_code_1(tmp_path: Path) -> None:
    code, out = run_script("query.py", "erdos", cache=tmp_path / "empty")
    assert code == 1
    assert out["status"] == "error" and "run sync.py" in out["error"]
