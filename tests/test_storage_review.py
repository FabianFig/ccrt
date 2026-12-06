import csv
import json
from dataclasses import replace
from hashlib import sha256
from math import copysign
from pathlib import Path
from typing import IO

import pytest

from ccrt import Dataset, MatchConfig, Review, SourceRecord, __version__, reconcile, storage, summarize_review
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
    assert json.loads(path.read_bytes()) == (legacy | {"ccrt_version": __version__})

    decisions[0]["reviewed_at"] = None
    path.write_bytes(json.dumps(legacy).encode())
    with pytest.raises(ValueError, match="reviewed_at must be a string"):
        load_review(path, result)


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


def test_load_run_rejects_unreconcilable_source_record(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path
) -> None:
    result = reconcile(*source_pair)
    path = tmp_path / "run.json"
    save_run(result, path)
    payload = json.loads(path.read_bytes())
    left = result.left
    source_id = result.candidates[0].left.source_id
    records = tuple(
        replace(record, country=None) if record.source_id == source_id else record for record in left
    )
    payload["left"] = storage.dataset_dict(replace(left, records=records))
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="input records cannot be reconciled"):
        load_run(path)


@pytest.mark.parametrize(("field", "value"), [("run_id", "wrong"), ("candidate_ids", [])])
def test_load_run_rejects_changed_identifiers(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path, field: str, value: object
) -> None:
    path = tmp_path / "run.json"
    save_run(reconcile(*source_pair), path)
    payload = json.loads(path.read_bytes())
    payload[field] = value
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="run fingerprint/candidates differ"):
        load_run(path)


@pytest.mark.parametrize("version", [True, 1.0, 2])
def test_load_run_rejects_invalid_schema_versions(tmp_path: Path, version: object) -> None:
    result = reconcile(Dataset("left", "test", (), "synthetic"), Dataset("right", "test", (), "synthetic"))
    path = tmp_path / "run.json"
    save_run(result, path)
    payload = json.loads(path.read_bytes())
    payload["schema_version"] = version
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported CCRT run bundle/schema version"):
        load_run(path)


@pytest.mark.parametrize(("field", "value"), [("records", {}), ("issues", "")])
def test_load_run_rejects_non_array_dataset_fields(tmp_path: Path, field: str, value: object) -> None:
    result = reconcile(Dataset("left", "test", (), "synthetic"), Dataset("right", "test", (), "synthetic"))
    path = tmp_path / "run.json"
    save_run(result, path)
    payload = json.loads(path.read_bytes())
    payload["left"][field] = value
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match=rf"dataset {field} must be an array"):
        load_run(path)


def test_load_run_rejects_dataset_record_encoded_as_pairs(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path
) -> None:
    path = tmp_path / "run.json"
    save_run(reconcile(*source_pair), path)
    payload = json.loads(path.read_bytes())
    records = payload["left"]["records"]
    records[0] = list(records[0].items())
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="dataset records must be an array of objects"):
        load_run(path)


def test_load_review_rejects_non_array_decisions(tmp_path: Path) -> None:
    result = reconcile(Dataset("left", "test", (), "synthetic"), Dataset("right", "test", (), "synthetic"))
    path = tmp_path / "review.json"
    save_review(Review.create(result), result, path)
    payload = json.loads(path.read_bytes())
    payload["decisions"] = {}
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="review decisions must be an array"):
        load_review(path, result)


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
    initial = read_review_csv(path, result)
    assert [d.candidate_id for d in initial.decisions] == [c.candidate_id for c in result.candidates]
    assert all(d.status == "unresolved" and d.reviewed_at is None for d in initial.decisions)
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
    rejected = next(d for d in read_review_csv(path, result).decisions if d.status == "rejected")
    assert rejected.reviewed_at is None


@pytest.mark.parametrize(
    ("suffix", "diagnostic"),
    [
        (',"open\r\nnext', "line 3.*unexpected end of data"),
        (',bare"quote', "line 2.*unexpected quote in unquoted field"),
        (',"closed"suffix', "line 2.*expected after"),
        ("", "line 2.*field count does not match header"),
        (",surplus,cell", "line 2.*field count does not match header"),
    ],
)
def test_review_csv_rejects_malformed_rows(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path, suffix: str, diagnostic: str
) -> None:
    result = reconcile(*source_pair)
    path = tmp_path / "review.csv"
    path.write_bytes(
        (
            "run_id,candidate_id,status,reviewer,reviewed_at,note\r\n"
            f"{result.run_id},{result.candidates[0].candidate_id},accepted,A,{suffix}"
        ).encode()
    )
    with pytest.raises(ValueError, match=diagnostic):
        read_review_csv(path, result)


def test_review_csv_rejects_duplicate_required_header(tmp_path: Path) -> None:
    result = reconcile(Dataset("left", "test", (), "synthetic"), Dataset("right", "test", (), "synthetic"))
    path = tmp_path / "review.csv"
    path.write_bytes(b"candidate_id,status,reviewer,note,reviewed_at,run_id,status\r\n")
    with pytest.raises(ValueError, match="line 1.*duplicate required.*status"):
        read_review_csv(path, result)


def test_review_csv_accepts_header_only_for_empty_run(tmp_path: Path) -> None:
    result = reconcile(Dataset("left", "test", (), "synthetic"), Dataset("right", "test", (), "synthetic"))
    path = tmp_path / "review.csv"
    write_csv(result, path)
    assert read_review_csv(path, result) == Review.create(result)


@pytest.mark.parametrize("timestamp", [None, "2026-01-01T12:30:00.120Z", "2026-01-01 12:30:00+03:30"])
def test_review_csv_preserves_timestamps_and_ignores_extra_columns(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path, timestamp: str | None
) -> None:
    result = reconcile(*source_pair)
    path = tmp_path / "review.csv"
    statuses = ("accepted", "rejected", "unresolved")
    note = 'Café "quoted"\r\ncontinued'
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["candidate_id", "status", "reviewer", "note", "reviewed_at", "run_id", "extra"])
        for candidate, status in zip(result.candidates, statuses, strict=True):
            writer.writerow([candidate.candidate_id, status, "A", note, timestamp, result.run_id, "ignored"])
    review = read_review_csv(path, result)
    assert tuple(d.status for d in review.decisions) == statuses
    assert all(d.reviewed_at == timestamp and d.note == note for d in review.decisions)

    saved = tmp_path / "review.json"
    save_review(review, result, saved)
    reloaded = load_review(saved, result)
    assert all(d.reviewed_at == (timestamp or "") for d in reloaded.decisions)
    assert all(d["reviewed_at"] == (timestamp or "") for d in json.loads(saved.read_bytes())["decisions"])
    assert (
        summarize_review(result, review).review_fingerprint
        == summarize_review(result, reloaded).review_fingerprint
    )

    exported = tmp_path / "exported.csv"
    write_csv(result, exported, review=review)
    assert read_review_csv(exported, result) == review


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


def test_parquet_preserves_coordinate_types_and_fingerprint(tmp_path: Path) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    coordinates = [(0, -12), (0.0, -0.0), (2, 4.5), (3.0, 0)]
    records = tuple(
        SourceRecord("test", str(index), "test", None, None, latitude, longitude)
        for index, (latitude, longitude) in enumerate(coordinates)
    )
    original = Dataset("test", "test", records, "synthetic")
    path = tmp_path / "data.parquet"

    write_parquet(original, path)
    schema = pq.read_schema(path)
    assert schema.field("latitude").type == schema.field("longitude").type == pa.float64()

    restored = read_parquet(path)
    assert restored.records == records
    assert restored.fingerprint == original.fingerprint
    for record, (latitude, longitude) in zip(restored.records, coordinates, strict=True):
        assert type(record.latitude) is type(latitude)
        assert type(record.longitude) is type(longitude)
        assert copysign(1, record.latitude) == copysign(1, latitude)
        assert copysign(1, record.longitude) == copysign(1, longitude)

    table = pq.read_table(path)
    pq.write_table(table.replace_schema_metadata({b"ccrt": schema.metadata[b"ccrt"]}), path)
    with pytest.raises(ValueError, match="dataset fingerprint mismatch"):
        read_parquet(path)


def test_parquet_reads_float_dataset_without_integer_metadata(tmp_path: Path) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    original = Dataset(
        "test", "test", (SourceRecord("test", "a", "test", None, None, 0.0, -0.0),), "synthetic"
    )
    path = tmp_path / "data.parquet"
    write_parquet(original, path)

    # All-float exports use the same metadata layout as v0.1.0.
    assert set(pq.read_schema(path).metadata) == {b"ccrt"}
    restored = read_parquet(path)
    assert restored == original
    assert restored.fingerprint == original.fingerprint


@pytest.mark.parametrize(
    ("markers", "diagnostic"),
    [
        (b"not JSON", "integer coordinate metadata"),
        (b"null", "integer coordinate metadata"),
        (b"[]", "integer coordinate metadata"),
        (b'[["a", []]]', "integer coordinate metadata"),
        (b'[[1, ["latitude"]]]', "integer coordinate metadata"),
        (b'[["missing", ["latitude"]]]', "unknown or duplicate record ID"),
        (b'[["a", ["latitude"]], ["a", ["longitude"]]]', "unknown or duplicate record ID"),
        (b'[["a", ["latitude", "latitude"]]]', "unknown or duplicate coordinate field"),
        (b'[["a", ["elevation"]]]', "unknown or duplicate coordinate field"),
        (b'[["a", ["longitude"]]]', "longitude.*integer"),
        (b'[["b", ["latitude"]]]', "latitude.*integer"),
        (b'[["b", ["longitude"]]]', "longitude.*integer"),
        (b'[["a", ["latitude"]]]', "dataset fingerprint mismatch"),
    ],
)
def test_parquet_rejects_invalid_coordinate_metadata(tmp_path: Path, markers: bytes, diagnostic: str) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    records = (
        SourceRecord("test", "a", "test", None, None, 1.0, 2.5),
        SourceRecord("test", "b", "test", None, None, -0.0, None),
    )
    original = Dataset("test", "test", records, "synthetic")
    path = tmp_path / "data.parquet"
    write_parquet(original, path)
    table = pq.read_table(path)
    metadata = table.schema.metadata | {b"ccrt.integer_coordinates": markers}
    pq.write_table(table.replace_schema_metadata(metadata), path)

    with pytest.raises(ValueError, match=diagnostic):
        read_parquet(path)


def test_pandas_nullable_types(source_pair):
    pd = pytest.importorskip("pandas")
    frame = source_pair[1].to_pandas()
    assert frame["total_deaths_best"].dtype == pd.Int64Dtype()
    assert frame["total_deaths_best"].iloc[2] == 0
    assert pd.isna(frame["total_deaths_best"].iloc[4])
