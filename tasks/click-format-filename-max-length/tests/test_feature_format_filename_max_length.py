import pytest

from click.utils import format_filename


@pytest.mark.parametrize(
    ("filename", "max_length", "expected"),
    [
        ("/a/b/c/file.txt", 10, "...ile.txt"),
        ("abcdefghijklmnop", 8, "...lmnop"),
        ("/home/user/documents/report.pdf", 12, "...eport.pdf"),
        ("x" * 20 + "end", 6, "...end"),
    ],
    ids=["path", "plain", "long-path", "repeated"],
)
def test_format_filename_truncates_at_start(filename, max_length, expected):
    result = format_filename(filename, max_length=max_length)
    assert result == expected
    assert result.startswith("...")
    assert len(result) == max_length
    assert result.endswith(filename[-(max_length - 3) :])


@pytest.mark.parametrize(
    ("filename", "max_length", "expected"),
    [
        ("file.txt", 8, "file.txt"),
        ("file.txt", 50, "file.txt"),
        ("/a/b/c", 6, "/a/b/c"),
        ("abc", 4, "abc"),
        ("/tmp/x.txt", 10, "/tmp/x.txt"),
    ],
    ids=["equal", "shorter", "equal-path", "short-min", "equal-path-2"],
)
def test_format_filename_short_name_unchanged(filename, max_length, expected):
    result = format_filename(filename, max_length=max_length)
    assert result == expected
    assert not result.startswith("...")


@pytest.mark.parametrize(
    ("filename", "max_length", "expected"),
    [
        ("/very/long/directory/path/file.txt", 10, "file.txt"),
        ("/a/very/long/path/to/notes.md", 8, "notes.md"),
        ("/d/abcdefghijklmnop.txt", 8, "...p.txt"),
        ("/some/dir/data_file_2024.csv", 12, "..._2024.csv"),
    ],
    ids=["fits", "fits-exact", "cut", "cut-2"],
)
def test_format_filename_truncates_after_shorten(filename, max_length, expected):
    result = format_filename(filename, shorten=True, max_length=max_length)
    assert result == expected
    assert len(result) <= max_length


@pytest.mark.parametrize(
    "max_length",
    [3, 2, 1, 0, -1, -10],
    ids=["3", "2", "1", "0", "neg1", "neg10"],
)
@pytest.mark.parametrize(
    "filename",
    ["file.txt", "a", "/some/very/long/path/to/a/file.txt"],
    ids=["short", "tiny", "long"],
)
def test_format_filename_max_length_below_four_raises(filename, max_length):
    with pytest.raises(ValueError):
        format_filename(filename, max_length=max_length)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("file.txt", "...t"),
        ("abcdefg", "...g"),
        ("/a/b/c/d.py", "...y"),
        ("abc", "abc"),
    ],
    ids=["file", "letters", "path", "short"],
)
def test_format_filename_max_length_four_accepted(filename, expected):
    result = format_filename(filename, max_length=4)
    assert result == expected
    assert len(result) <= 4
