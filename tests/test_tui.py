from conftest import EXAMPLES, dataset, record

from ccrt import tui
from ccrt.loaders import load_acled_csv, load_ucdp_csv
from ccrt.merge import reconcile
from ccrt.review import Review
from ccrt.tui import ReviewDashboard, detail_lines


def test_dashboard_navigation_decision_and_detail():
    left = load_ucdp_csv(EXAMPLES / "ucdp_synthetic.csv", version="26.1")
    right = load_acled_csv(EXAMPLES / "acled_synthetic.csv", version="snapshot")
    result = reconcile(left, right)
    saved = []
    dashboard = ReviewDashboard(
        result, Review.create(result), reviewer="Fabian", save=saved.append, left_id="U1"
    )
    assert dashboard.candidate.left.source_id == "U1"
    lines = detail_lines(dashboard, 60)
    assert any("Coordinates:" in line for line in lines)
    assert any("Distance:" in line for line in lines)
    candidate_id = dashboard.candidate.candidate_id
    dashboard.decide("accepted")
    assert next(d for d in saved[-1].decisions if d.candidate_id == candidate_id).status == "accepted"
    assert dashboard.decisions[candidate_id].status == "accepted"
    dashboard.set_note("Narratives describe the same attack")
    assert dashboard.decisions[candidate_id].note == "Narratives describe the same attack"
    assert len(saved) == 2
    dashboard.move_group(1)
    assert dashboard.candidate.left.source_id == "U2"
    dashboard.jump("U1")
    assert dashboard.candidate.left.source_id == "U1"
    dashboard.toggle_filter()
    assert dashboard.show_all


def test_dashboard_uses_dataset_source_names_in_headers() -> None:
    class Screen:
        def __init__(self) -> None:
            self.headers: dict[int, str] = {}

        def erase(self) -> None:
            pass

        def getmaxyx(self) -> tuple[int, int]:
            return 25, 120

        def addnstr(self, y: int, x: int, label: str, width: int, attr: int) -> None:
            if y == 3 and label != "|":
                self.headers[x] = label[:width]

        def refresh(self) -> None:
            pass

    class Curses:
        A_BOLD = 1
        A_REVERSE = 2

        def has_colors(self) -> bool:
            return False

    left = dataset("Archive A", [record("Archive A")])
    right = dataset("Archive B", [record("Archive B")])
    result = reconcile(left, right)
    saved: list[Review] = []
    dashboard = ReviewDashboard(result, Review.create(result), reviewer="A", save=saved.append)
    screen = Screen()
    tui._draw(screen, dashboard, Curses())
    assert list(screen.headers.values()) == ["ARCHIVE A EVENTS", "ARCHIVE B CANDIDATES", "SOURCE ACCOUNTS"]
