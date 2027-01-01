from pathlib import Path

import polars as pl
import pytest

from pipeline.check import check_snapshots, main
from pipeline.records import to_frame
from pipeline.store import write_snapshot
from pipeline.tests.factory import record, utc


def put(root: Path, frame: pl.DataFrame, name: str = "2026-01-10/example.parquet") -> None:
    path = root / "snapshots" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(path)


def good() -> pl.DataFrame:
    return to_frame([record("a"), record("b", kind="follow_up", parent_id="example:a")])


def test_what_the_pipeline_writes_passes(tmp_path: Path) -> None:
    write_snapshot(tmp_path, "example", [record("a"), record("b")], utc(10))
    write_snapshot(tmp_path, "example", [record("a", title="new")], utc(10))
    write_snapshot(tmp_path, "example", [record("c")], utc(11))
    assert check_snapshots(tmp_path) == []
    assert main([str(tmp_path)]) == 0


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (pl.lit("Ada").alias("author"), "unknown column `author`"),
        (pl.col("batch_size").cast(pl.String), "column `batch_size` is String, not Int64"),
        (pl.lit(None, pl.String).alias("title"), "`title` is empty in 2 records"),
        (pl.lit("open").alias("status"), "`status` has unknown values: open"),
        (pl.lit("other").alias("source"), "`source` is not the one in the file's name"),
        (pl.lit("x").alias("source_id"), "`record_id` is not `<source>:<source_id>` in 2 records"),
        (pl.lit(None, pl.String).alias("parent_id"), "example:b: only follow-ups have a parent"),
    ],
)
def test_a_bad_table_is_reported(tmp_path: Path, change: pl.Expr, problem: str) -> None:
    put(tmp_path, good().with_columns(change))
    [found] = check_snapshots(tmp_path)
    assert found.endswith(f"example.parquet: {problem}")
    assert main([str(tmp_path)]) == 1


def test_a_record_stored_twice_or_no_record_is_reported(tmp_path: Path) -> None:
    put(tmp_path, pl.concat([good(), good()]))
    put(tmp_path, good().clear(), "2026-01-11/example.parquet")
    twice, none = check_snapshots(tmp_path)
    assert twice.endswith("2 records are there more than once")
    assert none.endswith("it holds no records")


def test_a_column_may_be_missing_only_before_it_was_added(tmp_path: Path) -> None:
    old = good().drop("position", "objects", "object_names", "subjects")
    put(tmp_path, old, "2026-01-09/example.parquet")
    put(tmp_path, good())
    assert check_snapshots(tmp_path) == []
    put(tmp_path, old, "2026-01-10/example.2.parquet")
    put(tmp_path, old, "2026-01-11/example.parquet")
    assert [p.split(": ", 1)[1] for p in check_snapshots(tmp_path)] == [
        "column `subjects` is missing",
        "column `position` is missing",
        "column `objects` is missing",
        "column `object_names` is missing",
    ] * 2


def test_a_column_there_from_the_start_is_never_missing(tmp_path: Path) -> None:
    put(tmp_path, good().drop("url"))
    [found] = check_snapshots(tmp_path)
    assert found.endswith("column `url` is missing")


@pytest.mark.parametrize(
    "name",
    [
        "2026-01-10/example.1.parquet",
        "20260110/example.parquet",
        "example.parquet",
        "2026-01-10/example.partial",
    ],
)
def test_a_misnamed_file_is_reported(tmp_path: Path, name: str) -> None:
    put(tmp_path, good(), name)
    [found] = check_snapshots(tmp_path)
    assert "not named" in found


def test_a_broken_file_is_reported(tmp_path: Path) -> None:
    put(tmp_path, good())
    (tmp_path / "snapshots/2026-01-10/example.parquet").write_bytes(b"half a file")
    [found] = check_snapshots(tmp_path)
    assert "cannot be read" in found
