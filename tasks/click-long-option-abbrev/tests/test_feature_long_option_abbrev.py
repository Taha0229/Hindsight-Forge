import click
import pytest


@pytest.mark.parametrize(
    ("prefix", "full"),
    [
        ("--verb", "--verbose"),
        ("--verbo", "--verbose"),
        ("--v", "--verbose"),
        ("--verbose", "--verbose"),
    ],
    ids=["verb", "verbo", "v", "full"],
)
def test_abbrev_unambiguous_prefix_accepted(runner, prefix, full):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--verbose", is_flag=True)
    @click.option("--output")
    def cli(verbose, output):
        click.echo(f"verbose={verbose}")

    result = runner.invoke(cli, [prefix])
    assert result.exit_code == 0
    assert "verbose=True" in result.output


def test_abbrev_prefix_with_value(runner):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--output")
    @click.option("--verbose", is_flag=True)
    def cli(output, verbose):
        click.echo(f"output={output} verbose={verbose}")

    result = runner.invoke(cli, ["--outp", "file.txt"])
    assert result.exit_code == 0
    assert "output=file.txt" in result.output
    assert "verbose=False" in result.output


@pytest.mark.parametrize("prefix", ["--verb", "--verbo", "--v"])
def test_abbrev_explicit_false_rejects_prefix(runner, prefix):
    @click.command(context_settings={"allow_abbrev": False})
    @click.option("--verbose", is_flag=True)
    def cli(verbose):
        click.echo(f"verbose={verbose}")

    result = runner.invoke(cli, [prefix])
    assert result.exit_code == 2
    assert "verbose=True" not in result.output


@pytest.mark.parametrize("prefix", ["--verb", "--verbo", "--v"])
def test_abbrev_opt_in_differs_from_default(runner, prefix):
    def make(settings):
        @click.command(context_settings=settings)
        @click.option("--verbose", is_flag=True)
        def cli(verbose):
            click.echo(f"verbose={verbose}")

        return cli

    default_result = runner.invoke(make({}), [prefix])
    assert default_result.exit_code == 2
    assert "verbose=True" not in default_result.output

    on_result = runner.invoke(make({"allow_abbrev": True}), [prefix])
    assert on_result.exit_code == 0
    assert "verbose=True" in on_result.output


@pytest.mark.parametrize("prefix", ["--ver", "--ve", "--v"])
def test_abbrev_ambiguous_prefix_rejected(runner, prefix):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--verbose", is_flag=True)
    @click.option("--version-info", is_flag=True)
    def cli(verbose, version_info):
        click.echo("ran")

    result = runner.invoke(cli, [prefix])
    assert result.exit_code == 2
    assert "ran" not in result.output
    assert "--verbose" in result.output
    assert "--version-info" in result.output


def test_abbrev_ambiguous_three_candidates(runner):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--alpha", is_flag=True)
    @click.option("--alpine", is_flag=True)
    @click.option("--alto", is_flag=True)
    def cli(alpha, alpine, alto):
        click.echo("ran")

    result = runner.invoke(cli, ["--al"])
    assert result.exit_code == 2
    assert "ran" not in result.output
    assert "--alpha" in result.output
    assert "--alpine" in result.output
    assert "--alto" in result.output

    result = runner.invoke(cli, ["--alph"])
    assert result.exit_code == 0
    assert "ran" in result.output


@pytest.mark.parametrize("prefix", ["--verb", "--verbo", "--verbos"])
def test_abbrev_aliases_of_same_option_not_ambiguous(runner, prefix):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--verbose", "--verbosity", "v", is_flag=True)
    def cli(v):
        click.echo(f"v={v}")

    result = runner.invoke(cli, [prefix])
    assert result.exit_code == 0
    assert "v=True" in result.output


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--out", "x"], "a=x b=none"),
        (["--out", "hello"], "a=hello b=none"),
        (["--output", "y"], "a=none b=y"),
        (["--outp", "z"], "a=none b=z"),
    ],
    ids=["exact_x", "exact_hello", "full_output", "prefix_output"],
)
def test_abbrev_exact_match_wins(runner, args, expected):
    @click.command(context_settings={"allow_abbrev": True})
    @click.option("--out", "a", default="none")
    @click.option("--output", "b", default="none")
    def cli(a, b):
        click.echo(f"a={a} b={b}")

    result = runner.invoke(cli, args)
    assert result.exit_code == 0
    assert expected in result.output


def test_context_allow_abbrev_root_default():
    for name in ("a", "b", "c"):
        ctx = click.Context(click.Command(name))
        assert ctx.allow_abbrev is False


def test_context_allow_abbrev_explicit():
    cmd = click.Command("c")
    assert click.Context(cmd, allow_abbrev=True).allow_abbrev is True
    assert click.Context(cmd, allow_abbrev=False).allow_abbrev is False


def test_context_allow_abbrev_inherited_from_parent():
    cmd = click.Command("c")
    parent = click.Context(cmd, allow_abbrev=True)
    child = click.Context(cmd, parent=parent)
    grandchild = click.Context(cmd, parent=child)
    assert child.allow_abbrev is True
    assert grandchild.allow_abbrev is True

    off_parent = click.Context(cmd)
    assert click.Context(cmd, parent=off_parent).allow_abbrev is False


def test_context_allow_abbrev_child_override():
    cmd = click.Command("c")
    parent = click.Context(cmd, allow_abbrev=True)
    child = click.Context(cmd, parent=parent, allow_abbrev=False)
    assert child.allow_abbrev is False
