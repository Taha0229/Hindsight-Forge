import re

import click
import pytest


@pytest.mark.parametrize(
    ("length", "step", "pos", "pct"),
    [
        (10, 5, "5/10", "50%"),
        (200, 50, "50/200", "25%"),
        (8, 2, "2/8", "25%"),
        (3, 1, "1/3", "33%"),
    ],
    ids=["half", "quarter-large", "quarter-small", "third"],
)
def test_pos_pct_known_length(length, step, pos, pct):
    bar = click.progressbar(length=length, bar_template="%(pos)s|%(pct)s|%(eta)s")
    bar.update(step)
    line = bar.format_progress_line()
    assert line == f"{pos}|{pct}|"


@pytest.mark.parametrize(
    ("length", "step", "pct"),
    [(10, 5, "50%"), (4, 1, "25%"), (20, 10, "50%")],
    ids=["ten", "four", "twenty"],
)
def test_pct_has_no_padding(length, step, pct):
    bar = click.progressbar(length=length, bar_template="[%(pct)s]")
    bar.update(step)
    assert bar.format_progress_line() == f"[{pct}]"


@pytest.mark.parametrize(
    "step", [3, 1, 4], ids=["three", "one", "four"]
)
def test_pos_pct_unknown_length(step):
    bar = click.progressbar(
        (i for i in range(10)), bar_template="%(pos)s|%(pct)s|"
    )
    assert bar.length is None
    bar.update(step)
    assert bar.format_progress_line() == f"{step}||"


@pytest.mark.parametrize("step", [2, 3], ids=["two", "three"])
def test_unknown_length_with_eta_key(step):
    bar = click.progressbar(
        (i for i in range(10)), bar_template="%(pos)s|%(pct)s|%(eta)s"
    )
    bar.update(step)
    assert bar.format_progress_line() == f"{step}||"


@pytest.mark.parametrize("length", [4, 9, 1], ids=["four", "nine", "one"])
def test_finished_pos_pct_eta(length):
    bar = click.progressbar(length=length, bar_template="%(pos)s|%(pct)s|%(eta)s")
    bar.update(length)
    assert bar.finished
    assert bar.format_progress_line() == f"{length}/{length}|100%|"


@pytest.mark.parametrize("length", [4, 9, 1], ids=["four", "nine", "one"])
def test_finished_eta_empty_even_when_eta_known(length):
    bar = click.progressbar(length=length, bar_template="%(pos)s|%(pct)s|%(eta)s")
    bar.update(length)
    bar.eta_known = True
    assert bar.finished
    assert bar.format_progress_line() == f"{length}/{length}|100%|"


@pytest.mark.parametrize(
    ("length", "step", "prefix"),
    [(10, 5, "5/10|50%|"), (4, 1, "1/4|25%|"), (100, 20, "20/100|20%|")],
    ids=["ten", "four", "hundred"],
)
def test_eta_rendered_when_known_and_unfinished(length, step, prefix):
    bar = click.progressbar(length=length, bar_template="%(pos)s|%(pct)s|%(eta)s")
    bar.update(step)
    bar.eta_known = True
    assert not bar.finished
    line = bar.format_progress_line()
    assert line.startswith(prefix)
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2}", line[len(prefix):])


@pytest.mark.parametrize(
    ("length", "step", "expected"),
    [(10, 5, "x 5/10 50% y"), (4, 1, "x 1/4 25% y"), (100, 20, "x 20/100 20% y")],
    ids=["ten", "four", "hundred"],
)
def test_pos_pct_with_literal_text(length, step, expected):
    bar = click.progressbar(length=length, bar_template="x %(pos)s %(pct)s y")
    bar.update(step)
    assert bar.format_progress_line() == expected
