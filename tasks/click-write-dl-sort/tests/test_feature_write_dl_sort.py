import pytest

from click.formatting import HelpFormatter


def _order(formatter):
    return [line.split()[-1] for line in formatter.getvalue().splitlines() if line.strip()]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([("b", "one"), ("A", "two"), ("c", "three")], ["two", "one", "three"]),
        (
            [("Zeta", "zz"), ("alpha", "aa"), ("Mid", "mm"), ("beta", "bb")],
            ["aa", "bb", "mm", "zz"],
        ),
        ([("B", "bb"), ("a", "aa"), ("C", "cc")], ["aa", "bb", "cc"]),
        ([("--zed", "last"), ("--Alpha", "first")], ["first", "last"]),
    ],
    ids=["mixed", "words", "upper-first", "options"],
)
def test_write_dl_sort_case_insensitive(rows, expected):
    f = HelpFormatter(width=80)
    f.write_dl(rows, sort=True)
    assert _order(f) == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (
            [("c", "three"), ("\x1b[1mB\x1b[0m", "two"), ("a", "one")],
            ["one", "two", "three"],
        ),
        (
            [("\x1b[31mz\x1b[0m", "zed"), ("m", "em"), ("\x1b[1mA\x1b[0m", "ay")],
            ["ay", "em", "zed"],
        ),
        (
            [
                ("b", "bee"),
                ("\x1b[4mc\x1b[0m", "cee"),
                ("A", "ay"),
                ("\x1b[32mD\x1b[0m", "dee"),
            ],
            ["ay", "bee", "cee", "dee"],
        ),
    ],
    ids=["one-styled", "two-styled", "many-styled"],
)
def test_write_dl_sort_ignores_ansi(rows, expected):
    f = HelpFormatter(width=80)
    f.write_dl(rows, sort=True)
    assert _order(f) == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (
            [("a", "first"), ("B", "x"), ("A", "second"), ("b", "y")],
            ["first", "second", "x", "y"],
        ),
        (
            [("B", "b1"), ("a", "a1"), ("b", "b2"), ("A", "a2"), ("B", "b3")],
            ["a1", "a2", "b1", "b2", "b3"],
        ),
        (
            [("x", "x1"), ("X", "x2"), ("a", "a1")],
            ["a1", "x1", "x2"],
        ),
        (
            [("Q", "q1"), ("q", "q2"), ("Q", "q3")],
            ["q1", "q2", "q3"],
        ),
        (
            [("\x1b[1ma\x1b[0m", "s1"), ("A", "s2"), ("a", "s3")],
            ["s1", "s2", "s3"],
        ),
    ],
    ids=["two-groups", "three-b", "x-group", "all-equal", "ansi-equal"],
)
def test_write_dl_sort_is_stable(rows, expected):
    f = HelpFormatter(width=80)
    f.write_dl(rows, sort=True)
    assert _order(f) == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([("a", "zulu"), ("A", "alpha")], ["zulu", "alpha"]),
        (
            [("b", "y"), ("c", "m"), ("B", "x"), ("a", "q"), ("B", "c")],
            ["q", "y", "x", "c", "m"],
        ),
        (
            [("\x1b[1mk\x1b[0m", "second"), ("K", "first"), ("k", "third")],
            ["second", "first", "third"],
        ),
        (
            [("Q", "zz"), ("q", "mm"), ("Q", "aa"), ("p", "yy")],
            ["yy", "zz", "mm", "aa"],
        ),
    ],
    ids=["two-equal", "mixed-groups", "ansi-equal", "three-equal"],
)
def test_write_dl_sort_equal_terms_keep_input_order_not_description_order(
    rows, expected
):
    f = HelpFormatter(width=80)
    f.write_dl(rows, sort=True)
    assert _order(f) == expected


def test_write_dl_sort_generator_equal_terms_keep_input_order():
    data = [("M", "z2"), ("m", "a1"), ("b", "k0")]
    f = HelpFormatter(width=80)
    f.write_dl((r for r in data), sort=True)
    assert _order(f) == ["k0", "z2", "a1"]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ([("z", "last"), ("m", "mid"), ("d", "early")], ["early", "mid", "last"]),
        ([("C", "cc"), ("a", "aa"), ("B", "bb")], ["aa", "bb", "cc"]),
        (
            [("b", "b1"), ("\x1b[1mA\x1b[0m", "a1"), ("B", "b2"), ("a", "a2")],
            ["a1", "a2", "b1", "b2"],
        ),
    ],
    ids=["lowercase", "mixed-case", "ansi-and-ties"],
)
def test_write_dl_sort_accepts_generator(data, expected):
    f = HelpFormatter(width=80)
    f.write_dl((r for r in data), sort=True)
    assert _order(f) == expected


@pytest.mark.parametrize(
    "rows",
    [
        [("b", "one"), ("A", "two"), ("c", "three")],
        [("Zeta", "zz"), ("alpha", "aa"), ("Mid", "mm")],
        [("--verbose", "loud"), ("-a", "all"), ("--Beta", "bee")],
    ],
    ids=["short", "words", "options"],
)
def test_write_dl_sort_only_changes_order(rows):
    sorted_f = HelpFormatter(width=80)
    sorted_f.write_dl(rows, sort=True)

    ordered_rows = sorted(rows, key=lambda r: r[0].lower())
    plain_f = HelpFormatter(width=80)
    plain_f.write_dl(ordered_rows)

    assert sorted_f.getvalue() == plain_f.getvalue()
