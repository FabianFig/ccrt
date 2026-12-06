import csv
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import EXAMPLES

from ccrt import Dataset, Review, cli, reconcile, tui
from ccrt.merge import Reconciliation
from ccrt.storage import load_review, load_run, save_dataset, save_review, save_run


def run(*args):
    return subprocess.run([sys.executable, "-m", "ccrt", *map(str, args)], capture_output=True, text=True)


def test_complete_workflow(tmp_path):
    left, right = tmp_path / "left.json", tmp_path / "right.json"
    assert run("import", "ucdp", EXAMPLES / "ucdp_synthetic.csv", left, "--version", "26.1").returncode == 0
    assert (
        run("import", "acled", EXAMPLES / "acled_synthetic.csv", right, "--version", "snapshot").returncode
        == 0
    )
    output = tmp_path / "matches"
    response = run("match", left, right, output)
    assert response.returncode == 0, response.stderr
    assert "3 candidate links" in response.stdout
    result = load_run(output / "run.json")
    reviewed = tmp_path / "reviewed.json"
    response = run(
        "review",
        output / "run.json",
        reviewed,
        "--candidate",
        result.candidates[0].candidate_id,
        "--status",
        "accepted",
        "--reviewer",
        "Fabian",
    )
    assert response.returncode == 0, response.stderr
    report = tmp_path / "reviewed.csv"
    assert (
        run("export", output / "run.json", report, "--format", "review-csv", "--review", reviewed).returncode
        == 0
    )
    assert "accepted" in report.read_text()
    assert run("export", left, tmp_path / "records.csv", "--format", "csv").returncode == 0
    assert run("match", left, right, output).returncode == 2


@pytest.mark.parametrize(
    ("writer_name", "failure"),
    [("save_run", OSError), ("save_review", TypeError), ("write_csv", csv.Error)],
)
def test_match_write_failure_never_exposes_output(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    writer_name: str,
    failure: type[Exception],
) -> None:
    left, right = tmp_path / "left.json", tmp_path / "right.json"
    save_dataset(source_pair[0], left)
    save_dataset(source_pair[1], right)
    output = tmp_path / "nested" / "matches"
    original = getattr(cli, writer_name)

    def fail_after_write(*args: object) -> None:
        original(*args)
        assert not output.exists()
        raise failure("synthetic write failure")

    monkeypatch.setattr(cli, writer_name, fail_after_write)
    with pytest.raises(SystemExit) as error:
        cli.main(["match", str(left), str(right), str(output)])
    assert error.value.code == 2
    assert "synthetic write failure" in capsys.readouterr().err
    assert list(output.parent.iterdir()) == []


def test_match_does_not_replace_directory_created_during_staging(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    left, right = tmp_path / "left.json", tmp_path / "right.json"
    save_dataset(source_pair[0], left)
    save_dataset(source_pair[1], right)
    output = tmp_path / "matches"
    original = cli.write_csv

    def create_destination(*args: object) -> None:
        original(*args)
        output.mkdir()

    monkeypatch.setattr(cli, "write_csv", create_destination)
    with pytest.raises(SystemExit) as error:
        cli.main(["match", str(left), str(right), str(output)])
    assert error.value.code == 2
    assert "output exists" in capsys.readouterr().err
    assert list(output.iterdir()) == []
    assert set(tmp_path.iterdir()) == {left, right, output}


def test_errors_without_traceback(tmp_path):
    response = run("import", "ucdp", Path("missing.csv"), tmp_path / "out.json", "--version", "26.1")
    assert response.returncode == 2
    assert "Traceback" not in response.stderr
    assert not (tmp_path / "out.json").exists()


def test_interactive_review_saves_and_resumes(tmp_path):
    left, right = tmp_path / "left.json", tmp_path / "right.json"
    assert run("import", "ucdp", EXAMPLES / "ucdp_synthetic.csv", left, "--version", "26.1").returncode == 0
    assert (
        run("import", "acled", EXAMPLES / "acled_synthetic.csv", right, "--version", "snapshot").returncode
        == 0
    )
    matches = tmp_path / "matches"
    assert run("match", left, right, matches).returncode == 0
    result = load_run(matches / "run.json")
    output = tmp_path / "session.json"
    command = [
        sys.executable,
        "-m",
        "ccrt",
        "review-interactive",
        str(matches / "run.json"),
        str(output),
        "--reviewer",
        "Fabian",
        "--left-id",
        "U1",
    ]
    first = subprocess.run(command, input="1\na\nsame report\nq\n", capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    assert "Candidate account:" in first.stdout
    assert first.stdout.count("Coordinates: lat ") >= 2
    assert "Coordinate separation:" in first.stdout
    assert "proximity score:" in first.stdout
    candidate_id = next(c.candidate_id for c in result.candidates if c.left.source_id == "U1")
    decision = next(d for d in load_review(output, result).decisions if d.candidate_id == candidate_id)
    assert (decision.status, decision.reviewer, decision.note) == ("accepted", "Fabian", "same report")
    second = subprocess.run(command, input="1\nr\nseparate event\nq\n", capture_output=True, text=True)
    assert second.returncode == 0, second.stderr
    decision = next(d for d in load_review(output, result).decisions if d.candidate_id == candidate_id)
    assert (decision.status, decision.note) == ("rejected", "separate event")
    navigation = subprocess.run(command, input="n\nq\n", capture_output=True, text=True)
    assert navigation.returncode == 0, navigation.stderr
    assert navigation.stdout.count("Group ") >= 2
    assert "UCDP U2" in navigation.stdout


@pytest.mark.parametrize("command", ["review-interactive", "review-tui"])
def test_review_session_rejects_stale_save(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    result = reconcile(*source_pair)
    run_path, output = tmp_path / "run.json", tmp_path / "review.json"
    save_run(result, run_path)
    candidate_id = result.candidates[0].candidate_id
    args = [command, str(run_path), str(output), "--reviewer"]
    latest = Review.create(result)
    save_review(latest, result, output)

    def session(
        result: Reconciliation,
        current: Review,
        *,
        reviewer: str,
        save: Callable[[Review], None],
        **kwargs: object,
    ) -> None:
        nonlocal latest
        if reviewer == "First":
            assert cli.main([*args, "Second"]) == 0
            save(current.decide(candidate_id, "rejected", reviewer=reviewer))
        else:
            intermediate = current.decide(candidate_id, "rejected", reviewer=reviewer)
            save(intermediate)
            latest = intermediate.decide(candidate_id, "accepted", reviewer=reviewer)
            save(latest)

    if command == "review-tui":
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
        monkeypatch.setattr(tui, "_curses", object())
        monkeypatch.setattr(tui, "run_tui", session)
    else:
        monkeypatch.setattr(cli, "review_interactive", session)

    with pytest.raises(SystemExit) as error:
        cli.main([*args, "First"])
    assert error.value.code == 2
    assert "Reload the review" in capsys.readouterr().err
    assert load_review(output, result) == latest


def test_tui_requires_terminal_before_creating_review(tmp_path):
    output = tmp_path / "session.json"
    response = run("review-tui", "missing-run.json", output, "--reviewer", "Fabian")
    assert response.returncode == 2
    assert "interactive terminal" in response.stderr
    assert not output.exists()


@pytest.mark.parametrize("command", ["review-interactive", "review-tui"])
@pytest.mark.parametrize(
    ("options", "diagnostic"),
    [
        (["--reviewer", " "], "--reviewer needs a nonempty name"),
        (["--reviewer", "A", "--left-id", "missing"], "no candidate group for left source ID missing"),
    ],
)
def test_invalid_review_options_do_not_seed(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    options: list[str],
    diagnostic: str,
) -> None:
    run_path, output = tmp_path / "run.json", tmp_path / "review.json"
    save_run(reconcile(*source_pair), run_path)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(tui, "_curses", object())
    with pytest.raises(SystemExit) as error:
        cli.main([command, str(run_path), str(output), *options])
    assert error.value.code == 2
    assert diagnostic in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("curses_available", [False, True])
def test_tui_unavailable_or_failed_start_does_not_seed(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    curses_available: bool,
) -> None:
    class FailingCurses:
        class error(Exception):
            pass

        def wrapper(self, callback: Callable[[object], None]) -> None:
            raise self.error("synthetic terminal setup failure")

    run_path, output = tmp_path / "run.json", tmp_path / "review.json"
    save_run(reconcile(*source_pair), run_path)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(tui, "_curses", FailingCurses() if curses_available else None)
    with pytest.raises(SystemExit) as error:
        cli.main(["review-tui", str(run_path), str(output), "--reviewer", "A"])
    assert error.value.code == 2
    diagnostic = "terminal could not start" if curses_available else "requires a terminal with Python curses"
    assert diagnostic in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize("make_decision", [False, True])
def test_tui_creates_review_after_successful_start(
    source_pair: tuple[Dataset, Dataset],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    make_decision: bool,
) -> None:
    result = reconcile(*source_pair)
    run_path, seed_path, output = (tmp_path / name for name in ("run.json", "seed.json", "review.json"))
    save_run(result, run_path)
    candidate_id = result.candidates[0].candidate_id
    initial = Review.create(result).decide(candidate_id, "accepted", reviewer="A")
    latest = initial
    save_review(initial, result, seed_path)

    def session(
        result: Reconciliation, current: Review, *, save: Callable[[Review], None], **kwargs: object
    ) -> None:
        nonlocal latest
        assert current == initial
        assert not output.exists()
        if make_decision:
            latest = current.decide(candidate_id, "rejected", reviewer="B")
            save(latest)
            assert load_review(output, result) == latest

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(tui, "_curses", object())
    monkeypatch.setattr(tui, "run_tui", session)
    assert (
        cli.main(
            ["review-tui", str(run_path), str(output), "--reviewer", "B", "--from-existing", str(seed_path)]
        )
        == 0
    )
    assert load_review(seed_path, result) == initial
    assert load_review(output, result) == latest


def test_review_report_cli(source_pair, tmp_path):
    result = reconcile(*source_pair)
    run_path, review_path, report_path = (
        tmp_path / name for name in ("run.json", "review.json", "report.json")
    )
    save_run(result, run_path)
    review = Review.create(result).decide(result.candidates[0].candidate_id, "accepted", reviewer="Fabian")
    save_review(review, result, review_path)
    response = run("report", run_path, "--review", review_path, "--output", report_path)
    assert response.returncode == 0, response.stderr
    assert "Reviewed 1/3" in response.stdout
    payload = json.loads(report_path.read_text())
    assert (payload["accepted_count"], payload["unresolved_count"]) == (1, 2)
    assert load_review(review_path, result) == review
    assert run("report", run_path, "--review", review_path, "--output", report_path).returncode == 2


@pytest.mark.parametrize("flags", [(), ("--collect-errors",)])
def test_malformed_csv_import_leaves_no_output(tmp_path, flags):
    source = tmp_path / "source.csv"
    source.write_bytes(b'source_id,date,latitude,longitude,note\nx,2020-01-01,0,0,"open\n')
    output = tmp_path / "out.json"

    response = run(
        "import", "generic", source, output, "--source-name", "custom", "--version", "snapshot", *flags
    )

    assert response.returncode == 2
    assert "invalid CSV at line 2: unexpected end of data" in response.stderr
    assert "Traceback" not in response.stderr
    assert list(tmp_path.iterdir()) == [source]


def test_cli_handles_raw_csv_error(tmp_path, monkeypatch, capsys):
    def fail_import(*args, **kwargs):
        raise csv.Error("synthetic parser failure")

    monkeypatch.setattr(cli, "load_csv", fail_import)
    output = tmp_path / "out.json"
    with pytest.raises(SystemExit) as error:
        cli.main(
            [
                "import",
                "generic",
                "source.csv",
                str(output),
                "--source-name",
                "custom",
                "--version",
                "snapshot",
            ]
        )
    assert error.value.code == 2
    assert capsys.readouterr().err.strip() == "ccrt: synthetic parser failure"
    assert not output.exists()


def test_review_csv_cli_rejects_malformed_csv(source_pair: tuple[Dataset, Dataset], tmp_path: Path) -> None:
    run_path, csv_path, output = (tmp_path / name for name in ("run.json", "review.csv", "output.json"))
    save_run(reconcile(*source_pair), run_path)
    csv_path.write_bytes(b'candidate_id,status,reviewer,note,reviewed_at,run_id\r\n1,accepted,A,"open')
    response = run("review", run_path, output, "--csv", csv_path)
    assert response.returncode == 2
    assert "review CSV line 2" in response.stderr
    assert "unexpected end of data" in response.stderr
    assert "Traceback" not in response.stderr
    assert not output.exists()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("country_aliases", None, "country_aliases must be an object"),
        ("country_aliases", [], "country_aliases must be an object"),
        ("max_km", 10**400, "malformed run bundle"),
        ("source", None, "dataset source and version must be strings"),
    ],
)
def test_report_rejects_invalid_saved_run(
    source_pair: tuple[Dataset, Dataset], tmp_path: Path, field: str, value: object, message: str
) -> None:
    path = tmp_path / "run.json"
    save_run(reconcile(*source_pair), path)
    payload = json.loads(path.read_bytes())
    payload["left" if field == "source" else "config"][field] = value
    path.write_text(json.dumps(payload), encoding="utf-8")

    response = run("report", path, "--output", tmp_path / "report.json")
    assert response.returncode == 2
    assert message in response.stderr
    assert "Traceback" not in response.stderr
    assert not (tmp_path / "report.json").exists()
