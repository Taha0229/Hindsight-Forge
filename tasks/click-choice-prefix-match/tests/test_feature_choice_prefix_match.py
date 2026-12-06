import pytest

import click


@pytest.mark.parametrize(
    ("choices", "given", "expected"),
    [
        (["start", "stop", "run"], "sta", "start"),
        (["start", "stop", "run"], "sto", "stop"),
        (["start", "stop", "run"], "r", "run"),
        (["alpha", "beta"], "al", "alpha"),
    ],
    ids=["sta", "sto", "r", "alpha"],
)
def test_prefix_match_unique_prefix_cli(runner, choices, given, expected):
    @click.command()
    @click.option("--cmd", type=click.Choice(choices, prefix_match=True))
    def cli(cmd):
        click.echo(f"VALUE={cmd}")

    result = runner.invoke(cli, ["--cmd", given])
    assert result.exit_code == 0
    assert f"VALUE={expected}" in result.output


@pytest.mark.parametrize(
    ("choices", "given", "mentioned"),
    [
        (["start", "stop", "run"], "st", ["start", "stop"]),
        (["start", "stop"], "s", ["start", "stop"]),
        (["alpha", "alpine", "beta"], "al", ["alpha", "alpine"]),
    ],
    ids=["st", "s", "al"],
)
def test_prefix_match_ambiguous_cli(runner, choices, given, mentioned):
    @click.command()
    @click.option("--cmd", type=click.Choice(choices, prefix_match=True))
    def cli(cmd):
        click.echo(f"VALUE={cmd}")

    result = runner.invoke(cli, ["--cmd", given])
    assert result.exit_code == 2
    assert "VALUE=" not in result.output
    for name in mentioned:
        assert name in result.output


def test_prefix_match_ambiguous_convert_raises():
    t = click.Choice(["start", "stop", "run"], prefix_match=True)
    with pytest.raises(click.BadParameter) as excinfo:
        t.convert("st", None, None)
    assert "start" in excinfo.value.message
    assert "stop" in excinfo.value.message


@pytest.mark.parametrize(
    ("choices", "given", "expected"),
    [
        (["st", "start"], "st", "st"),
        (["st", "start"], "sta", "start"),
        (["a", "ab", "abc"], "a", "a"),
        (["a", "ab", "abc"], "ab", "ab"),
        (["a", "ab", "abc"], "abc", "abc"),
    ],
    ids=["st-exact", "sta-prefix", "a-exact", "ab-exact", "abc-exact"],
)
def test_prefix_match_exact_match_wins(choices, given, expected):
    t = click.Choice(choices, prefix_match=True)
    assert t.convert(given, None, None) == expected


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("RU", "Run"),
        ("sta", "Start"),
        ("STO", "Stop"),
        ("sToP", "Stop"),
    ],
    ids=["RU", "sta", "STO", "sToP"],
)
def test_prefix_match_case_insensitive(given, expected):
    t = click.Choice(
        ["Start", "Stop", "Run"], case_sensitive=False, prefix_match=True
    )
    assert t.convert(given, None, None) == expected


def test_prefix_match_case_insensitive_ambiguous():
    t = click.Choice(
        ["Start", "Stop", "Run"], case_sensitive=False, prefix_match=True
    )
    with pytest.raises(click.BadParameter):
        t.convert("ST", None, None)


@pytest.mark.parametrize(
    "choices",
    [["start", "stop"], ["a", "b", "c"], ["alpha"]],
    ids=["start-stop", "abc", "single"],
)
def test_prefix_match_empty_string_rejected(choices):
    t = click.Choice(choices, prefix_match=True)
    with pytest.raises(click.BadParameter):
        t.convert("", None, None)


@pytest.mark.parametrize(
    ("choices", "given", "expected"),
    [
        (["start", "stop", "run"], "sta", "start"),
        (["start", "stop", "run"], "r", "run"),
        (["alpha", "beta"], "al", "alpha"),
    ],
    ids=["sta", "r", "al"],
)
def test_prefix_rejected_by_default(runner, choices, given, expected):
    @click.command()
    @click.option("--cmd", type=click.Choice(choices))
    def default_cli(cmd):
        click.echo(f"VALUE={cmd}")

    @click.command()
    @click.option("--cmd", type=click.Choice(choices, prefix_match=True))
    def prefix_cli(cmd):
        click.echo(f"VALUE={cmd}")

    result = runner.invoke(default_cli, ["--cmd", given])
    assert result.exit_code == 2
    assert "VALUE=" not in result.output

    result = runner.invoke(prefix_cli, ["--cmd", given])
    assert result.exit_code == 0
    assert f"VALUE={expected}" in result.output


def test_prefix_rejected_when_explicitly_false():
    t = click.Choice(["start", "stop"], prefix_match=False)
    with pytest.raises(click.BadParameter):
        t.convert("sta", None, None)
    assert t.convert("start", None, None) == "start"


@pytest.mark.parametrize(
    "choices",
    [["start", "stop"], ["a", "b"], ["x", "y", "z"]],
    ids=["start-stop", "ab", "xyz"],
)
def test_info_dict_prefix_match(choices):
    assert click.Choice(choices, prefix_match=True).to_info_dict()[
        "prefix_match"
    ] is True
    assert "prefix_match" not in click.Choice(choices).to_info_dict()
    assert (
        "prefix_match"
        not in click.Choice(choices, prefix_match=False).to_info_dict()
    )
