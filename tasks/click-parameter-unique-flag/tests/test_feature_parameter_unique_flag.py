import json

import click
import pytest


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["-t", "3", "-t", "1", "-t", "3", "-t", "2", "-t", "1"], [3, 1, 2]),
        (["-t", "5", "-t", "5", "-t", "5"], [5]),
        (["-t", "1", "-t", "2", "-t", "3"], [1, 2, 3]),
        (["-t", "9", "-t", "8", "-t", "9", "-t", "7"], [9, 8, 7]),
        ([], []),
    ],
    ids=["mixed", "all-same", "no-dups", "nine-eight", "empty"],
)
def test_unique_multiple_option(runner, args, expected):
    @click.command()
    @click.option("-t", multiple=True, type=int, unique=True)
    def cmd(t):
        assert isinstance(t, tuple)
        click.echo(json.dumps(list(t)))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["-t", "1", "-t", "1", "-t", "2"], [1, 1, 2]),
        (["-t", "4", "-t", "4", "-t", "4"], [4, 4, 4]),
        (["-t", "7", "-t", "8", "-t", "7"], [7, 8, 7]),
    ],
    ids=["one-one-two", "all-same", "seven-eight-seven"],
)
def test_unique_false_keeps_duplicates_option(runner, args, expected):
    @click.command()
    @click.option("-t", multiple=True, type=int, unique=False)
    def cmd(t):
        click.echo(json.dumps(list(t)))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["a", "a", "b"], ["a", "a", "b"]),
        (["x", "x", "x"], ["x", "x", "x"]),
        (["q", "r", "q"], ["q", "r", "q"]),
    ],
    ids=["aab", "all-same", "qrq"],
)
def test_unique_false_keeps_duplicates_argument(runner, args, expected):
    @click.command()
    @click.argument("files", nargs=-1, unique=False)
    def cmd(files):
        click.echo(json.dumps(list(files)))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["-t", "1", "-t", "01", "-t", "+1", "-t", "2"], [1, 2]),
        (["-t", "2", "-t", "02", "-t", "002"], [2]),
        (["-t", "10", "-t", "1", "-t", "010"], [10, 1]),
    ],
    ids=["one-variants", "two-variants", "ten-variants"],
)
def test_unique_after_type_conversion(runner, args, expected):
    @click.command()
    @click.option("-t", multiple=True, type=int, unique=True)
    def cmd(t):
        click.echo(json.dumps(list(t)))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["b", "a", "b", "c", "a"], ["b", "a", "c"]),
        (["x", "x", "x"], ["x"]),
        (["p", "q", "r"], ["p", "q", "r"]),
        (["z", "y", "z", "y", "w"], ["z", "y", "w"]),
    ],
    ids=["mixed", "all-same", "no-dups", "zyw"],
)
def test_unique_nargs_minus_one_argument(runner, args, expected):
    @click.command()
    @click.argument("files", nargs=-1, unique=True)
    def cmd(files):
        assert isinstance(files, tuple)
        click.echo(json.dumps(list(files)))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["-p", "1", "2", "-p", "1", "3", "-p", "1", "2"], [[1, 2], [1, 3]]),
        (["-p", "1", "2", "-p", "3", "2", "-p", "3", "2"], [[1, 2], [3, 2]]),
        (["-p", "1", "2", "-p", "2", "1"], [[1, 2], [2, 1]]),
        (["-p", "4", "4", "-p", "4", "4"], [[4, 4]]),
    ],
    ids=["shared-first", "shared-second", "swapped", "identical"],
)
def test_unique_nargs_pairs(runner, args, expected):
    @click.command()
    @click.option("-p", nargs=2, multiple=True, type=int, unique=True)
    def cmd(p):
        click.echo(json.dumps([list(x) for x in p]))

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert json.loads(result.output.strip()) == expected


@pytest.mark.parametrize(
    ("invalid", "valid"),
    [
        (
            lambda: click.Option(["-t"], unique=True),
            lambda: click.Option(["-t"], multiple=True, unique=True),
        ),
        (
            lambda: click.Argument(["x"], unique=True),
            lambda: click.Argument(["x"], nargs=-1, unique=True),
        ),
        (
            lambda: click.Option(["-t"], unique=True, type=int),
            lambda: click.Option(["-t"], multiple=True, unique=True, type=int),
        ),
        (
            lambda: click.Argument(["x"], unique=True, nargs=2),
            lambda: click.Argument(["x"], unique=True, nargs=-1),
        ),
    ],
    ids=["option", "argument", "option-int", "argument-nargs2"],
)
def test_unique_invalid_combination_raises(invalid, valid):
    # the valid combination must be accepted, the invalid one rejected
    valid()
    with pytest.raises(TypeError):
        invalid()


@pytest.mark.parametrize(
    "factory",
    [
        lambda: click.Option(["-t"], multiple=True, unique=True),
        lambda: click.Option(["-t"], multiple=True, type=int, unique=True),
        lambda: click.Argument(["x"], nargs=-1, unique=True),
    ],
    ids=["option-multiple", "option-multiple-int", "argument-nargs-minus-one"],
)
def test_unique_valid_combination_ok(factory):
    factory()
