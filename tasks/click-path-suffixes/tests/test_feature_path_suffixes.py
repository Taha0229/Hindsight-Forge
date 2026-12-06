import click
import pytest


def _make_cmd(**kwargs):
    @click.command()
    @click.argument("p", type=click.Path(**kwargs))
    def cmd(p):
        click.echo("GOT:" + p)

    return cmd


@pytest.mark.parametrize(
    "name",
    ["a.txt", "b.tar.gz", "C.TXT", "Archive.TAR.GZ", "dir/sub/file.txt", "x.Tar.Gz"],
    ids=["txt", "targz", "upper-txt", "upper-targz", "nested", "mixed-case"],
)
def test_suffixes_accepts_matching(runner, name):
    cmd = _make_cmd(suffixes=[".tar.gz", ".txt"])
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 0
    assert "GOT:" + name in result.output


@pytest.mark.parametrize(
    "name",
    ["a.gz", "d.csv", "noext", "file.txt.bak", "tar.gz.old"],
    ids=["gz", "csv", "noext", "txt-bak", "targz-old"],
)
def test_suffixes_rejects_non_matching(runner, name):
    cmd = _make_cmd(suffixes=[".tar.gz", ".txt"])
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 2
    assert "must end with" in result.output


@pytest.mark.parametrize(
    "name",
    ["x.txt", "X.TXT", "some/dir/y.txt"],
    ids=["plain", "upper", "nested"],
)
def test_single_string_suffix_accepts(runner, name):
    cmd = _make_cmd(suffixes=".txt")
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 0
    assert "GOT:" + name in result.output


@pytest.mark.parametrize(
    "name",
    [".txt", "dir/.txt", "a/b/.txt", ".TXT"],
    ids=["bare", "nested-bare", "deep-bare", "upper-bare"],
)
def test_name_must_be_more_than_suffix(runner, name):
    cmd = _make_cmd(suffixes=".txt")
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 2


def test_name_more_than_suffix_accepted(runner):
    cmd = _make_cmd(suffixes=".txt")
    result = runner.invoke(cmd, ["x.txt"])
    assert result.exit_code == 0


@pytest.mark.parametrize(
    "name",
    ["missing_zzz.csv", "nothere.md", "dir/none"],
    ids=["csv", "md", "noext"],
)
def test_suffix_checked_before_existence(runner, name):
    cmd = _make_cmd(exists=True, suffixes=".txt", allow_dash=True)
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 2
    assert "must end with" in result.output


@pytest.mark.parametrize(
    "name",
    ["missing_zzz.txt", "nothere_qq.TXT", "nodir_zz/file.txt"],
    ids=["lower", "upper", "nested"],
)
def test_matching_suffix_missing_fails_on_existence(runner, name):
    cmd = _make_cmd(exists=True, suffixes=".txt", allow_dash=True)
    result = runner.invoke(cmd, [name])
    assert result.exit_code == 2
    assert "must end with" not in result.output


def test_allow_dash_not_suffix_checked(runner):
    cmd = _make_cmd(exists=True, suffixes=".txt", allow_dash=True)
    result = runner.invoke(cmd, ["-"])
    assert result.exit_code == 0


def test_allow_dash_with_other_suffix(runner):
    cmd = _make_cmd(suffixes=[".md", ".rst"], allow_dash=True)
    result = runner.invoke(cmd, ["-"])
    assert result.exit_code == 0
    assert "GOT:-" in result.output


@pytest.mark.parametrize(
    "value",
    [[], "txt", ".", [".txt", "md"], [".txt", "."], [""], ""],
    ids=["empty", "nodot", "dot", "one-nodot", "one-dot", "list-empty-str", "empty-str"],
)
def test_invalid_suffixes_raise(value):
    with pytest.raises(ValueError):
        click.Path(suffixes=value)


@pytest.mark.parametrize(
    "value",
    [".txt", [".txt"], [".tar.gz", ".txt"], (".md", ".rst"), ".TXT"],
    ids=["str", "list", "multi", "tuple", "upper"],
)
def test_valid_suffixes_construct(value):
    click.Path(suffixes=value)


@pytest.mark.parametrize(
    ("suffixes", "expected"),
    [
        ([".TXT", ".md"], [".txt", ".md"]),
        (".TXT", [".txt"]),
        ([".Tar.GZ"], [".tar.gz"]),
        ((".A", ".B"), [".a", ".b"]),
    ],
    ids=["list", "single-str", "multipart", "tuple"],
)
def test_to_info_dict_suffixes(suffixes, expected):
    info = click.Path(suffixes=suffixes).to_info_dict()
    assert info["suffixes"] == expected


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"exists": True}, {"allow_dash": True}],
    ids=["default", "exists", "dash"],
)
def test_to_info_dict_suffixes_only_when_set(kwargs):
    with_suffixes = click.Path(suffixes=[".md"], **kwargs).to_info_dict()
    assert with_suffixes["suffixes"] == [".md"]
    assert "suffixes" not in click.Path(**kwargs).to_info_dict()


@pytest.mark.parametrize(
    "name",
    ["a.txt", "anything", "x.csv"],
    ids=["txt", "noext", "csv"],
)
def test_no_suffixes_means_no_restriction(runner, name):
    restricted = _make_cmd(suffixes=".md")
    result = runner.invoke(restricted, [name])
    assert result.exit_code == 2
    assert "must end with" in result.output

    unrestricted = _make_cmd()
    result = runner.invoke(unrestricted, [name])
    assert result.exit_code == 0
    assert "GOT:" + name in result.output
