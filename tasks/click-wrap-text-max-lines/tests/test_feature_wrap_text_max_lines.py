import pytest

import click
from click.formatting import HelpFormatter


@pytest.mark.parametrize(
    ("text", "width", "max_lines", "expected"),
    [
        (
            "one two three four five six seven eight nine ten",
            20,
            2,
            "one two three four\nfive six seven...",
        ),
        (
            "aaa bbb ccc ddd eee fff ggg hhh",
            10,
            2,
            "aaa bbb\nccc ddd...",
        ),
        ("alpha beta gamma delta epsilon", 12, 1, "alpha..."),
        (
            "the quick brown fox jumps over the lazy dog",
            16,
            2,
            "the quick brown\nfox jumps...",
        ),
    ],
    ids=["drop-word", "fits-exactly", "single-line", "fox"],
)
def test_wrap_text_max_lines_cuts(text, width, max_lines, expected):
    result = click.wrap_text(text, width=width, max_lines=max_lines)
    assert result == expected
    lines = result.split("\n")
    assert len(lines) == max_lines
    assert all(len(line) <= width for line in lines)


@pytest.mark.parametrize(
    ("placeholder", "expected"),
    [
        ("[..]", "five six seven[..]"),
        ("~", "five six seven~"),
        (">>", "five six seven>>"),
    ],
    ids=["brackets", "tilde", "arrows"],
)
def test_wrap_text_custom_placeholder(placeholder, expected):
    text = "one two three four five six seven eight nine ten"
    result = click.wrap_text(text, width=20, max_lines=2, placeholder=placeholder)
    lines = result.split("\n")
    assert lines == ["one two three four", expected]
    assert all(len(line) <= 20 for line in lines)


@pytest.mark.parametrize(
    ("text", "width", "max_lines"),
    [
        ("one two three four five six seven eight nine ten", 20, 3),
        ("one two three four five six seven eight nine ten", 20, 10),
        ("hello world foo bar baz qux", 15, 2),
        ("hello world foo bar baz qux", 15, 5),
    ],
    ids=["exact-three", "plenty-room", "exact-two", "plenty-room-two"],
)
def test_wrap_text_max_lines_no_cut_when_fits(text, width, max_lines):
    expected = click.wrap_text(text, width=width)
    result = click.wrap_text(text, width=width, max_lines=max_lines)
    assert result == expected
    assert "..." not in result


@pytest.mark.parametrize(
    ("text", "max_lines", "expected"),
    [
        ("aaa bbb\n\nccc ddd\n\neee fff", 2, "aaa bbb..."),
        ("aaa bbb\n\nccc ddd\n\neee fff", 3, "aaa bbb\n\nccc ddd..."),
        ("aaa bbb\n\nccc ddd\n\neee fff", 4, "aaa bbb\n\nccc ddd..."),
        (
            "one two\n\nthree four\n\nfive six\n\nseven eight",
            2,
            "one two...",
        ),
        (
            "one two\n\nthree four\n\nfive six\n\nseven eight",
            3,
            "one two\n\nthree four...",
        ),
        (
            "one two\n\nthree four\n\nfive six\n\nseven eight",
            4,
            "one two\n\nthree four...",
        ),
        (
            "one two\n\nthree four\n\nfive six\n\nseven eight",
            5,
            "one two\n\nthree four\n\nfive six...",
        ),
    ],
    ids=[
        "abc-2",
        "abc-3",
        "abc-4",
        "four-paras-2",
        "four-paras-3",
        "four-paras-4",
        "four-paras-5",
    ],
)
def test_wrap_text_paragraphs_max_lines(text, max_lines, expected):
    result = click.wrap_text(
        text, width=40, preserve_paragraphs=True, max_lines=max_lines
    )
    assert result == expected


def test_wrap_text_paragraphs_wrapped_paragraph():
    text = "aaa bbb ccc ddd\n\neee fff"
    cut_on_blank = click.wrap_text(
        text, width=10, preserve_paragraphs=True, max_lines=3
    )
    assert cut_on_blank == "aaa bbb\nccc ddd..."
    cut_on_content = click.wrap_text(
        text, width=10, preserve_paragraphs=True, max_lines=2
    )
    assert cut_on_content == "aaa bbb\nccc ddd..."


def test_wrap_text_paragraphs_no_cut_when_fits():
    text = "aaa bbb\n\nccc ddd\n\neee fff"
    expected = click.wrap_text(text, width=40, preserve_paragraphs=True)
    result = click.wrap_text(text, width=40, preserve_paragraphs=True, max_lines=5)
    assert result == expected
    assert "..." not in result


@pytest.mark.parametrize(
    ("value", "error"),
    [
        (0, ValueError),
        (-1, ValueError),
        (-5, ValueError),
        ("3", TypeError),
        ("", TypeError),
        (True, TypeError),
        (False, TypeError),
        (2.0, TypeError),
        (1.5, TypeError),
    ],
    ids=[
        "zero",
        "minus-one",
        "minus-five",
        "str",
        "empty-str",
        "true",
        "false",
        "float-whole",
        "float-frac",
    ],
)
def test_wrap_text_max_lines_validation(value, error):
    assert click.wrap_text("a b c", width=10, max_lines=5) == "a b c"
    with pytest.raises(error):
        click.wrap_text("a b c", width=10, max_lines=value)


@pytest.mark.parametrize(
    ("text", "width"),
    [("a b c", 10), ("", 10), ("short", 40)],
    ids=["tiny", "empty", "one-word"],
)
def test_wrap_text_max_lines_validation_with_short_text(text, width):
    assert click.wrap_text(text, width=width, max_lines=5) == click.wrap_text(
        text, width=width
    )
    with pytest.raises(ValueError):
        click.wrap_text(text, width=width, max_lines=0)
    with pytest.raises(TypeError):
        click.wrap_text(text, width=width, max_lines=True)


def test_write_dl_max_lines_cuts_long_row_only():
    f = HelpFormatter(width=50)
    long = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
    f.write_dl([("--opt", long), ("-x", "short")], max_lines=1)
    s = f.getvalue()
    lines = s.splitlines()
    assert len(lines) == 2
    assert "zeta..." in s
    assert "theta" not in s
    assert "lambda" not in s
    short_lines = [line for line in lines if "short" in line]
    assert len(short_lines) == 1
    assert "..." not in short_lines[0]


def test_write_dl_max_lines_drops_words_to_fit():
    f = HelpFormatter(width=50)
    desc = "one two three four five six seven eight nine ten eleven twelve"
    f.write_dl([("--flag", desc)], max_lines=1)
    s = f.getvalue()
    assert len(s.splitlines()) == 1
    assert "seven..." in s
    assert "eight" not in s
    assert "nine" not in s
    assert "twelve" not in s
    assert all(len(line) <= 50 for line in s.splitlines())


def test_write_dl_max_lines_custom_placeholder():
    f = HelpFormatter(width=50)
    desc = "one two three four five six seven eight nine ten eleven twelve"
    f.write_dl([("--flag", desc)], max_lines=1, placeholder="[more]")
    s = f.getvalue()
    assert len(s.splitlines()) == 1
    assert "seven[more]" in s
    assert "eight" not in s
    assert "..." not in s
    assert all(len(line) <= 50 for line in s.splitlines())


def test_write_dl_max_lines_multiple_lines_kept():
    f = HelpFormatter(width=50)
    desc = (
        "one two three four five six seven eight nine ten eleven twelve "
        "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
    )
    f.write_dl([("--flag", desc)], max_lines=3)
    s = f.getvalue()
    assert len(s.splitlines()) == 3
    assert "fourteen" in s
    assert "eighteen..." in s
    assert "nineteen" not in s
    assert "twenty" not in s


def test_write_dl_max_lines_row_that_fits_is_untouched():
    f = HelpFormatter(width=50)
    long = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
    f.write_dl([("--opt", long)], max_lines=2)
    s = f.getvalue()
    assert len(s.splitlines()) == 2
    assert "..." not in s
    assert "lambda mu" in s


def test_write_dl_max_lines_each_row_separately():
    f = HelpFormatter(width=50)
    long = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu"
    f.write_dl([("--one", long), ("--two", long)], max_lines=1)
    s = f.getvalue()
    assert len(s.splitlines()) == 2
    assert s.count("zeta...") == 2
    assert "theta" not in s


@pytest.mark.parametrize(
    ("value", "error"),
    [
        (0, ValueError),
        (-1, ValueError),
        (-10, ValueError),
        (True, TypeError),
        ("2", TypeError),
        (1.5, TypeError),
    ],
    ids=["zero", "minus-one", "minus-ten", "bool", "str", "float"],
)
def test_write_dl_max_lines_validation(value, error):
    ok = HelpFormatter(width=50)
    ok.write_dl([("a", "b")], max_lines=3)
    assert "b" in ok.getvalue()
    f = HelpFormatter(width=50)
    with pytest.raises(error):
        f.write_dl([("a", "b")], max_lines=value)
