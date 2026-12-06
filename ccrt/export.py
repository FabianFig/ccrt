"""Research tables with original claims and explicit review state."""

import csv
import io
import json
from dataclasses import asdict
from math import copysign
from pathlib import Path

from ccrt.loaders.base import _validate_csv_lines
from ccrt.merge import Reconciliation
from ccrt.review import Decision, Review
from ccrt.schema import SourceRecord, canonical_json
from ccrt.storage import atomic_write, dataset_dict, dataset_from_dict

_COORDINATE_FIELDS = ("latitude", "longitude")
_INTEGER_COORDINATE_METADATA = b"ccrt.integer_coordinates"


def write_records_csv(dataset, path, *, overwrite=False):
    """Flat normalized table; JSON bundle is the lossless interchange format."""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(SourceRecord.__dataclass_fields__))
    writer.writeheader()
    writer.writerows(r.to_dict() for r in dataset)
    atomic_write(path, stream.getvalue(), overwrite=overwrite, newline="")


def write_parquet(dataset, path, *, overwrite=False):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        raise ImportError('Install Parquet support with: pip install "ccrt[tables]"') from None
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists: {path}")
    integers = {
        "date_precision",
        "geo_precision",
        "total_deaths_low",
        "total_deaths_best",
        "total_deaths_high",
        "civilian_deaths",
    }
    fields = [
        (
            name,
            pa.int64() if name in integers else pa.float64() if name in _COORDINATE_FIELDS else pa.string(),
        )
        for name in SourceRecord.__dataclass_fields__
    ]
    metadata = dataset_dict(dataset)
    records = metadata.pop("records")
    integer_coordinates = []
    for row in records:
        coordinates = [field for field in _COORDINATE_FIELDS if isinstance(row[field], int)]
        if coordinates:
            integer_coordinates.append([row["source_id"], coordinates])
    schema_metadata = {b"ccrt": canonical_json(metadata).encode("utf-8")}
    if integer_coordinates:
        schema_metadata[_INTEGER_COORDINATE_METADATA] = canonical_json(integer_coordinates).encode("utf-8")
    schema = pa.schema(fields, metadata=schema_metadata)
    table = pa.Table.from_pylist(records, schema=schema)
    # Serialize before touching the target; null-only and empty columns keep fixed types.
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink)
    from ccrt.storage import atomic_write_bytes

    atomic_write_bytes(path, sink.getvalue().to_pybytes(), overwrite=overwrite)


def _restore_integer_coordinates(records: list[dict], metadata: bytes) -> None:
    error = "invalid Parquet integer coordinate metadata"
    try:
        entries = json.loads(metadata)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{error}: expected JSON entries") from exc
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{error}: expected a nonempty list of records")
    by_id = {row["source_id"]: row for row in records if isinstance(row.get("source_id"), str)}
    for entry in entries:
        if (
            not isinstance(entry, list)
            or len(entry) != 2
            or not isinstance(entry[0], str)
            or not isinstance(entry[1], list)
            or not entry[1]
        ):
            raise ValueError(f"{error}: expected a record ID and a nonempty list of coordinate fields")
        source_id, fields = entry
        row = by_id.pop(source_id, None)
        if row is None:
            raise ValueError(f"{error}: unknown or duplicate record ID")
        if any(field not in _COORDINATE_FIELDS for field in fields) or len(fields) != len(set(fields)):
            raise ValueError(f"{error}: unknown or duplicate coordinate field")
        for field in fields:
            value = row.get(field)
            # An integer cannot produce a negative zero when stored as float64.
            if type(value) is not float or not value.is_integer() or (value == 0 and copysign(1, value) < 0):
                raise ValueError(f"{error}: {field} cannot represent an integer coordinate")
            row[field] = int(value)


def read_parquet(path):
    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise ImportError('Install Parquet support with: pip install "ccrt[tables]"') from None
    table = pq.read_table(path)
    metadata = table.schema.metadata or {}
    if b"ccrt" not in metadata:
        raise ValueError("Parquet file has no CCRT provenance; import it through a source adapter")
    payload = json.loads(metadata[b"ccrt"])
    records = table.to_pylist()
    if _INTEGER_COORDINATE_METADATA in metadata:
        _restore_integer_coordinates(records, metadata[_INTEGER_COORDINATE_METADATA])
    payload["records"] = records
    return dataset_from_dict(payload)


def write_csv(result, path, *, review=None, overwrite=False):
    """Write candidates and unlinked accounts. Several rows may refer to one record."""
    review = review or Review.create(result)
    review.validate(result)
    decisions = {d.candidate_id: d for d in review.decisions}
    evidence = [
        "candidate_id",
        "status",
        "reviewer",
        "note",
        "reviewed_at",
        "run_id",
        "days_apart",
        "distance_km",
        "match_score",
        "warnings",
        "unlinked_reason",
    ]
    columns = list(SourceRecord.__dataclass_fields__)
    fields = evidence + [f"{side}_{field}" for side in ("left", "right") for field in columns]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    run_id = result.run_id
    for candidate in result.candidates:
        writer.writerow(
            {
                **asdict(decisions[candidate.candidate_id]),
                "run_id": run_id,
                "days_apart": candidate.days_apart,
                "distance_km": round(candidate.distance_km, 3),
                "match_score": round(candidate.score, 6),
                "warnings": ";".join(candidate.warnings),
                **{f"left_{k}": v for k, v in candidate.left.to_dict().items()},
                **{f"right_{k}": v for k, v in candidate.right.to_dict().items()},
            }
        )
    for item in result.unlinked:
        side = "left" if item.record.source == result.left.source else "right"
        writer.writerow(
            {
                "status": "unlinked",
                "run_id": run_id,
                "unlinked_reason": item.reason,
                **{f"{side}_{k}": v for k, v in item.record.to_dict().items()},
            }
        )
    atomic_write(path, stream.getvalue(), overwrite=overwrite, newline="")


def read_review_csv(path: str | Path, result: Reconciliation) -> Review:
    """Read review fields from a candidate CSV, preserving missing timestamps."""
    decisions = []
    required = {"candidate_id", "status", "reviewer", "note", "reviewed_at", "run_id"}
    with open(path, newline="", encoding="utf-8-sig") as stream:
        reader = csv.reader(_validate_csv_lines(stream), strict=True)
        try:
            fields = next(reader, [])
            if not required <= set(fields):
                raise ValueError("review CSV is missing review columns")
            duplicates = sorted(field for field in required if fields.count(field) > 1)
            if duplicates:
                raise ValueError(
                    f"review CSV line {reader.line_num}: duplicate required columns: {', '.join(duplicates)}"
                )
            for values in reader:
                if len(values) != len(fields):
                    raise ValueError(f"review CSV line {reader.line_num}: field count does not match header")
                row = dict(zip(fields, values))
                if row["run_id"] != result.run_id:
                    raise ValueError(f"review CSV line {reader.line_num}: belongs to a different run")
                if row["status"] == "unlinked" and not row["candidate_id"]:
                    continue
                try:
                    decisions.append(
                        Decision(
                            candidate_id=row["candidate_id"],
                            status=row["status"],
                            reviewer=row["reviewer"],
                            note=row["note"],
                            reviewed_at=row["reviewed_at"] or None,
                        )
                    )
                except ValueError as exc:
                    pair = f"{row.get('left_source_id', '?')}/{row.get('right_source_id', '?')}"
                    raise ValueError(f"review CSV line {reader.line_num} ({pair}): {exc}") from exc
        except csv.Error as exc:
            raise ValueError(f"review CSV line {reader.line_num}: {exc}") from exc
    review = Review(result.run_id, tuple(decisions))
    review.validate(result)
    return review
