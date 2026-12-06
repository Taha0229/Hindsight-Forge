import click
import pytest


@pytest.mark.parametrize(
    ("multiple_of", "value"),
    [(4, 8), (4, 0), (3, 9), (5, 25), (7, -14)],
    ids=["four-eight", "four-zero", "three-nine", "five-twentyfive", "seven-negative"],
)
def test_multiple_of_accepts_multiples(runner, multiple_of, value):
    @click.command()
    @click.option("--n", type=click.IntRange(multiple_of=multiple_of))
    def cmd(n):
        assert isinstance(n, int)
        click.echo(f"VAL={n!r}")

    result = runner.invoke(cmd, ["--n", str(value)])
    assert result.exit_code == 0
    assert f"VAL={value}" in result.output


@pytest.mark.parametrize(
    ("multiple_of", "value"),
    [(4, 6), (4, 1), (3, 10), (5, 26), (7, -3)],
    ids=["four-six", "four-one", "three-ten", "five-twentysix", "seven-negative"],
)
def test_multiple_of_rejects_non_multiples(runner, multiple_of, value):
    @click.command()
    @click.option("--n", type=click.IntRange(multiple_of=multiple_of))
    def cmd(n):
        click.echo("RAN")

    result = runner.invoke(cmd, ["--n", str(value)])
    assert result.exit_code == 2
    assert "RAN" not in result.output


@pytest.mark.parametrize(
    "value",
    [13, 11, 15, 21, -3],
    ids=["13", "11", "15", "21", "negative"],
)
def test_multiple_of_clamp_rejects_non_multiples(runner, value):
    @click.command()
    @click.option("--n", type=click.IntRange(0, 10, clamp=True, multiple_of=4))
    def cmd(n):
        click.echo(f"VAL={n!r}")

    result = runner.invoke(cmd, ["--n", str(value)])
    assert result.exit_code == 2
    assert "VAL=" not in result.output


@pytest.mark.parametrize(
    "value",
    [12, 16, 40, 100],
    ids=["12", "16", "40", "100"],
)
def test_multiple_of_clamp_clamps_multiples_above_max(runner, value):
    @click.command()
    @click.option("--n", type=click.IntRange(0, 10, clamp=True, multiple_of=4))
    def cmd(n):
        click.echo(f"VAL={n!r}")

    result = runner.invoke(cmd, ["--n", str(value)])
    assert result.exit_code == 0
    assert "VAL=10" in result.output


@pytest.mark.parametrize(
    "value",
    [0, -3, True, 2.5, -1, 1.0],
    ids=["zero", "negative", "bool", "float", "minus-one", "float-one"],
)
def test_multiple_of_invalid_argument_raises(value):
    with pytest.raises(ValueError):
        click.IntRange(multiple_of=value)


@pytest.mark.parametrize("value", [1, 3, 4, 100], ids=["1", "3", "4", "100"])
def test_multiple_of_valid_argument_accepted(value):
    click.IntRange(multiple_of=value)


@pytest.mark.parametrize(
    ("min_", "max_", "multiple_of"),
    [(0, 10, 4), (None, None, 3), (1, 100, 7), (-5, 5, 2)],
    ids=["0-10-4", "unbounded-3", "1-100-7", "neg-2"],
)
def test_multiple_of_in_info_dict(min_, max_, multiple_of):
    info = click.IntRange(min_, max_, multiple_of=multiple_of).to_info_dict()
    assert info["multiple_of"] == multiple_of


@pytest.mark.parametrize(
    ("min_", "max_"),
    [(0, 10), (None, None), (1, 100), (-5, 5)],
    ids=["0-10", "unbounded", "1-100", "neg"],
)
def test_multiple_of_absent_from_info_dict_when_unset(min_, max_):
    unset = click.IntRange(min_, max_).to_info_dict()
    assert "multiple_of" not in unset

    # the same range with multiple_of set does report it
    configured = click.IntRange(min_, max_, multiple_of=2).to_info_dict()
    assert configured["multiple_of"] == 2
