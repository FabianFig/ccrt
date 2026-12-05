import csv
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import IO

import pytest

from ccrt import Dataset, MatchConfig, Review, SourceRecord, reconcile, storage
from ccrt.export import read_parquet, read_review_csv, write_csv, write_parquet, write_records_csv
from ccrt.review import Decision
from ccrt.storage import load_dataset, load_review, load_run, save_dataset, save_review, save_run


def test_csv_exports_preserve_v010_posix_bytes_under_crlf_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_temporary = storage.tempfile.NamedTemporaryFile

    def simulate_windows_newline(*, newline: str | None = None, **kwargs: object) -> IO[str]:
        return create_temporary(newline="\r\n" if newline is None else newline, **kwargs)

    monkeypatch.setattr(storage.tempfile, "NamedTemporaryFile", simulate_windows_newline)
    left = Dataset("left", "test", (SourceRecord("left", "1", "test", None, None),), "synthetic")
    right = Dataset("right", "test", (), "synthetic")
    records = tmp_path / "records.csv"
    candidates = tmp_path / "candidates.csv"
    write_records_csv(left, records)
    write_csv(reconcile(left, right), candidates)

    # Full-file byte digests from the v0.1.0 exports on POSIX.
    for path, expected in (
        (records, "98affecf8b1e4b390ab6c7337bb4791a9a66ae8cfe1e896772d69cdc5652050c"),
        (candidates, "1fe0182eda801c196be001285432666a2dd7258031729fbf5b364a3ca1353d4d"),
    ):
        content = path.read_bytes()
        assert content.count(b"\r\n") == 2
        assert b"\r\r\n" not in content
        assert sha256(content).hexdigest() == expected


def test_review_revision_check_and_replace_share_the_writer_lock(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = reconcile(*source_pair)
    path = tmp_path / "review.json"
    initial = Review.create(result)
    candidate = result.candidates[0].candidate_id
    save_review(initial, result, path)
    first, first_revision = storage._load_review_snapshot(path, result)
    second, second_revision = storage._load_review_snapshot(path, result)
    accepted = first.decide(candidate, "accepted", reviewer="First")
    rejected = second.decide(candidate, "rejected", reviewer="Second")
    write = storage.atomic_write_bytes

    def competing_write(target: Path, content: bytes, *, overwrite: bool = False) -> None:
        # The first writer has checked its revision and has yet to replace the file.
        assert load_review(target, result) == initial
        with pytest.raises(ValueError, match="another writer.*Reload"):
            save_review(rejected, result, target, overwrite=True)
        write(target, content, overwrite=overwrite)

    monkeypatch.setattr(storage, "atomic_write_bytes", competing_write)
    storage._save_review(accepted, result, path, expected_revision=first_revision)
    with pytest.raises(ValueError, match="changed on disk.*Reload"):
        storage._save_review(rejected, result, path, expected_revision=second_revision)
    assert load_review(path, result) == accepted


def test_schema_v1_review_with_crlf_loads_and_saves(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path
) -> None:
    result = reconcile(*source_pair)
    path = tmp_path / "review.json"
    decisions = [
        {
            "candidate_id": candidate.candidate_id,
            "status": status,
            "reviewer": "A",
            "note": "Café",
            "reviewed_at": "2026-01-01T00:00:00+00:00",
        }
        for candidate, status in zip(result.candidates, ("accepted", "rejected", "unresolved"), strict=True)
    ]
    legacy = {
        "kind": "review",
        "schema_version": 1,
        "ccrt_version": "0.1.0",
        "run_id": result.run_id,
        "decisions": decisions,
    }
    original = (json.dumps(legacy, indent=2) + "\n").replace("\n", "\r\n").encode()
    path.write_bytes(original)
    review, revision = storage._load_review_snapshot(path, result)
    assert revision == sha256(original).hexdigest()
    assert review.decisions == tuple(Decision(**decision) for decision in decisions)
    storage._save_review(review, result, path, expected_revision=revision)
    assert json.loads(path.read_bytes()) == legacy


def test_json_roundtrip_and_tamper_detection(source_pair, tmp_path):
    path = tmp_path / "dataset.json"
    save_dataset(source_pair[0], path)
    restored = load_dataset(path)
    assert restored == source_pair[0]
    payload = json.loads(path.read_text())
    payload["records"][0]["total_deaths_best"] = 5
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        load_dataset(path)


def test_unknown_schema_rejected(source_pair, tmp_path):
    path = tmp_path / "dataset.json"
    save_dataset(source_pair[0], path)
    payload = json.loads(path.read_text())
    payload["schema_version"] = 999
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="schema version"):
        load_dataset(path)


def test_run_review_roundtrip_and_stale_review(source_pair, tmp_path):
    result = reconcile(*source_pair)
    run_path = tmp_path / "run.json"
    save_run(result, run_path)
    assert load_run(run_path) == result
    review = Review.create(result).decide(
        result.candidates[0].candidate_id, "accepted", reviewer="Fabian", note="Compared accounts"
    )
    path = tmp_path / "review.json"
    save_review(review, result, path)
    assert load_review(path, result) == review
    changed = reconcile(*source_pair, config=MatchConfig(max_days=0))
    with pytest.raises(ValueError, match="different run"):
        load_review(path, changed)
    assert all(d.status == "unresolved" for d in Review.create(result).decisions)


def test_review_requires_reviewer_and_known_id(source_pair):
    result = reconcile(*source_pair)
    review = Review.create(result)
    with pytest.raises(ValueError, match="reviewer"):
        review.decide(result.candidates[0].candidate_id, "accepted", reviewer="")
    with pytest.raises(ValueError, match="unknown candidate"):
        review.decide("unknown", "rejected", reviewer="Fabian")
    duplicated = replace(review, decisions=(*review.decisions, review.decisions[0]))
    with pytest.raises(ValueError, match="duplicate"):
        duplicated.validate(result)


def test_review_csv_roundtrip_and_claims(source_pair, tmp_path):
    result = reconcile(*source_pair)
    path = tmp_path / "review.csv"
    write_csv(result, path)
    assert read_review_csv(path, result) == Review.create(result)
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    match = next(r for r in rows if r["left_source_id"] == "U1" and r["right_source_id"] == "A1")
    assert match["left_civilian_deaths"] == "1"
    assert match["right_civilian_deaths"] == ""
    assert match["left_total_deaths_best"] == "4"
    assert match["right_total_deaths_best"] == "3"
    match.update(status="rejected", reviewer="Fabian", note="Reviewed narrative")
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    assert any(d.status == "rejected" for d in read_review_csv(path, result).decisions)


def test_review_csv_reports_row_and_pair_when_reviewer_missing(source_pair, tmp_path):
    result = reconcile(*source_pair)
    path = tmp_path / "review.csv"
    write_csv(result, path)
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    rows[0]["status"] = "accepted"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(
        ValueError, match=r"review CSV line 2 \(U2/A3\): accepted/rejected decisions need a reviewer"
    ):
        read_review_csv(path, result)


def test_no_overwrite(source_pair, tmp_path):
    path = tmp_path / "data.json"
    save_dataset(source_pair[0], path)
    with pytest.raises(FileExistsError):
        save_dataset(source_pair[1], path)
    assert load_dataset(path) == source_pair[0]


def test_parquet_roundtrip_empty_and_null_columns(source_pair, tmp_path):
    pytest.importorskip("pyarrow")
    for index, data in enumerate([source_pair[0], source_pair[1], replace(source_pair[0], records=())]):
        path = tmp_path / f"{index}.parquet"
        write_parquet(data, path)
        assert read_parquet(path) == data


def test_pandas_nullable_types(source_pair):
    pd = pytest.importorskip("pandas")
    frame = source_pair[1].to_pandas()
    assert frame["total_deaths_best"].dtype == pd.Int64Dtype()
    assert frame["total_deaths_best"].iloc[2] == 0
    assert pd.isna(frame["total_deaths_best"].iloc[4])
