"""Versioned JSON bundles and atomic writes for reproducible analysis."""

import errno
import json
import os
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from ccrt._version import __version__
from ccrt.merge import MatchConfig, Reconciliation, reconcile
from ccrt.review import Decision, Review, _decision_dict
from ccrt.schema import SCHEMA_VERSION, Dataset, SourceRecord, ValidationIssue, canonical_json


def _publish_directory(staged: Path, target: Path) -> None:
    # POSIX rename can replace an empty directory. Use the native no-replace operation.
    if os.name == "nt":
        os.rename(staged, target)
        return

    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    source, destination = os.fsencode(staged), os.fsencode(target)
    if sys.platform == "linux" and hasattr(libc, "renameat2"):
        at_fdcwd, rename_noreplace = -100, 1
        status = libc.renameat2(at_fdcwd, source, at_fdcwd, destination, rename_noreplace)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        rename_excl = 4
        status = libc.renamex_np(source, destination, rename_excl)
    else:
        raise OSError(errno.ENOTSUP, "platform does not support atomic exclusive directory rename", target)
    if status != 0:
        error = ctypes.get_errno()
        if error in {errno.EINVAL, errno.ENOSYS, errno.ENOTSUP}:
            raise OSError(error, "platform or filesystem does not support exclusive directory rename", target)
        raise OSError(error, os.strerror(error), target)


@contextmanager
def _staged_directory(target: Path) -> Iterator[Path]:
    """Publish a complete directory atomically and refuse any existing target."""
    if os.path.lexists(target):
        raise FileExistsError(f"output exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ccrt-match-", dir=target.parent) as temporary:
        staged = Path(temporary) / "output"
        staged.mkdir()
        yield staged
        try:
            _publish_directory(staged, target)
        except FileExistsError as exc:
            raise FileExistsError(f"output exists: {target}") from exc


def atomic_write(path, content, *, overwrite=False, newline: str | None = None):
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists: {path}")
    stream = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline=newline, dir=path.parent, delete=False
    )
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            # A hard link fails atomically if another writer created the destination.
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def dataset_dict(dataset):
    return {
        "schema_version": SCHEMA_VERSION,
        "ccrt_version": __version__,
        "kind": "dataset",
        "source": dataset.source,
        "version": dataset.version,
        "input_sha256": dataset.input_sha256,
        "fingerprint": dataset.fingerprint,
        "origin": dataset.origin,
        "metadata_json": dataset.metadata_json,
        "issues": [asdict(i) for i in dataset.issues],
        "records": [r.to_dict() for r in dataset.records],
    }


def _check(payload, kind):
    if (
        not isinstance(payload, dict)
        or type(payload.get("schema_version")) is not int
        or payload.get("schema_version") != SCHEMA_VERSION
        or payload.get("kind") != kind
    ):
        raise ValueError(f"unsupported CCRT {kind} bundle/schema version")


def dataset_from_dict(payload):
    _check(payload, "dataset")
    try:
        source, version = payload["source"], payload["version"]
        if not isinstance(source, str) or not isinstance(version, str):
            raise ValueError("dataset source and version must be strings")
        records, issues = payload["records"], payload["issues"]
        if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
            raise ValueError("dataset records must be an array of objects")
        if not isinstance(issues, list):
            raise ValueError("dataset issues must be an array")
        dataset = Dataset(
            source,
            version,
            tuple(SourceRecord.from_dict(r) for r in records),
            payload["input_sha256"],
            payload["origin"],
            tuple(ValidationIssue(**i) for i in issues),
            payload["metadata_json"],
        )
        if dataset.fingerprint != payload["fingerprint"]:
            raise ValueError("dataset fingerprint mismatch")
        return dataset
    except (KeyError, TypeError) as exc:
        raise ValueError("malformed dataset bundle") from exc


def save_dataset(dataset, path, *, overwrite=False):
    atomic_write(path, canonical_json(dataset_dict(dataset)) + "\n", overwrite=overwrite)


def load_dataset(path):
    return dataset_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def save_run(result, path, *, overwrite=False):
    payload = {
        "kind": "run",
        "schema_version": SCHEMA_VERSION,
        "ccrt_version": __version__,
        "run_id": result.run_id,
        "algorithm": "interval-haversine-v1",
        "left": dataset_dict(result.left),
        "right": dataset_dict(result.right),
        "config": result.config.to_dict(),
        "candidate_ids": [c.candidate_id for c in result.candidates],
    }
    atomic_write(path, canonical_json(payload) + "\n", overwrite=overwrite)


def load_run(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    _check(payload, "run")
    try:
        if payload["algorithm"] != "interval-haversine-v1":
            raise ValueError("unsupported matching algorithm")
        settings = payload["config"]
        if not isinstance(settings, dict):
            raise ValueError("malformed run bundle: config must be an object")
        if not isinstance(settings.get("country_aliases", {}), dict):
            raise ValueError("malformed run bundle: country_aliases must be an object")
        left = dataset_from_dict(payload["left"])
        right = dataset_from_dict(payload["right"])
        config = MatchConfig(**settings)
        try:
            result = reconcile(left, right, config=config)
        except AttributeError as exc:
            raise ValueError("malformed run bundle: input records cannot be reconciled") from exc
        if (
            result.run_id != payload["run_id"]
            or [c.candidate_id for c in result.candidates] != payload["candidate_ids"]
        ):
            raise ValueError("run fingerprint/candidates differ; regenerate the run")
        return result
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("malformed run bundle") from exc


@contextmanager
def _review_lock(path: Path) -> Iterator[None]:
    # Keep the same lock file across replacements and between writers.
    lock = path.with_name(f".{path.name}.lock")
    with lock.open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}:
                raise ValueError(
                    f"another writer is saving {path}. Reload the review before retrying"
                ) from exc
            raise
        # Closing the descriptor releases the lock, including on exceptions.
        yield


def _save_review(
    review: Review,
    result: Reconciliation,
    path: str | Path,
    *,
    overwrite: bool = False,
    expected_revision: str | None = None,
) -> str:
    """Save a review and return the revision of the bytes written."""
    path = Path(path)
    review.validate(result)
    payload = {
        "kind": "review",
        "schema_version": SCHEMA_VERSION,
        "ccrt_version": __version__,
        "run_id": review.run_id,
        "decisions": [_decision_dict(d) for d in review.decisions],
    }
    content = (canonical_json(payload) + os.linesep).encode("utf-8")
    if overwrite or expected_revision is not None:
        with _review_lock(path):
            if expected_revision is not None:
                try:
                    current = sha256(path.read_bytes()).hexdigest()
                except FileNotFoundError:
                    current = None
                if current != expected_revision:
                    raise ValueError(f"review changed on disk at {path}. Reload the review before retrying")
            atomic_write_bytes(path, content, overwrite=True)
    else:
        atomic_write_bytes(path, content)
    return sha256(content).hexdigest()


def save_review(review, result, path, *, overwrite=False):
    _save_review(review, result, path, overwrite=overwrite)


def _load_review_snapshot(path: str | Path, result: Reconciliation) -> tuple[Review, str]:
    content = Path(path).read_bytes()
    payload = json.loads(content.decode("utf-8"))
    _check(payload, "review")
    try:
        decisions = payload["decisions"]
        if not isinstance(decisions, list):
            raise ValueError("review decisions must be an array")
        review = Review(payload["run_id"], tuple(Decision(**d) for d in decisions))
    except (KeyError, TypeError) as exc:
        raise ValueError("malformed review bundle") from exc
    if any(d.reviewed_at is None for d in review.decisions):
        raise ValueError("reviewed_at must be a string in a review bundle")
    review.validate(result)
    return review, sha256(content).hexdigest()


def load_review(path, result):
    review, _ = _load_review_snapshot(path, result)
    return review


def atomic_write_bytes(path, content, *, overwrite=False):
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists: {path}")
    stream = tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
