import sys

import click
import pytest


def test_default_returns_self(runner):
    @click.command
    def cmd():
        click.echo("hi")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert result.assert_exit_code() is result


@pytest.mark.parametrize(
    "expected",
    [0, {0, 1}, [0], (0, 2, 5), frozenset({0})],
    ids=["int", "set", "list", "tuple", "frozenset"],
)
def test_expected_matches_returns_self(runner, expected):
    @click.command
    def cmd():
        click.echo("hi")

    result = runner.invoke(cmd, [])
    assert result.assert_exit_code(expected) is result


@pytest.mark.parametrize(
    "expected",
    [3, [3], {1, 3}, (3, 4)],
    ids=["int", "list", "set", "tuple"],
)
def test_nonzero_expected_matches(runner, expected):
    @click.command
    def cmd():
        sys.exit(3)

    result = runner.invoke(cmd, [])
    assert result.exit_code == 3
    assert result.assert_exit_code(expected) is result


def test_chaining(runner):
    @click.command
    def cmd():
        click.echo("chained")

    result = runner.invoke(cmd, [])
    assert result.assert_exit_code().assert_exit_code(0).output == "chained\n"


@pytest.mark.parametrize(
    ("code", "text", "expected"),
    [
        (3, "hello-output", 0),
        (7, "another-text", 1),
        (42, "third-one", [0, 1]),
        (5, "zzz-out", {0, 2, 3}),
    ],
    ids=["three", "seven", "list", "set"],
)
def test_mismatch_system_exit(runner, code, text, expected):
    @click.command
    def cmd():
        click.echo(text)
        sys.exit(code)

    result = runner.invoke(cmd, [])
    assert result.exit_code == code
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(expected)
    msg = str(exc_info.value)
    assert str(code) in msg
    assert text in msg
    assert exc_info.value.__cause__ is None


def test_mismatch_zero_actual_nonzero_expected(runner):
    @click.command
    def cmd():
        click.echo("fine-output")

    result = runner.invoke(cmd, [])
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(1)
    assert "fine-output" in str(exc_info.value)
    assert exc_info.value.__cause__ is None


@pytest.mark.parametrize(
    ("out_text", "err_text", "code"),
    [
        (None, "only-stderr-text", 2),
        ("some-stdout", "some-stderr", 4),
        (None, "usage-problem-xyz", 9),
    ],
    ids=["stderr-only", "both", "stderr-other"],
)
def test_mismatch_includes_stderr_output(runner, out_text, err_text, code):
    @click.command
    def cmd():
        if out_text is not None:
            click.echo(out_text)
        click.echo(err_text, err=True)
        sys.exit(code)

    result = runner.invoke(cmd, [])
    assert result.exit_code == code
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(0)
    msg = str(exc_info.value)
    assert str(code) in msg
    assert err_text in msg
    if out_text is not None:
        assert out_text in msg


def test_mismatch_exception_includes_stderr_output(runner):
    @click.command
    def cmd():
        click.echo("err-before-crash", err=True)
        raise RuntimeError("crash-with-stderr")

    result = runner.invoke(cmd, [])
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(0)
    msg = str(exc_info.value)
    assert "err-before-crash" in msg
    assert "crash-with-stderr" in msg


@pytest.mark.parametrize(
    ("exc_type", "text"),
    [
        (ValueError, "boom-text"),
        (RuntimeError, "another failure"),
        (KeyError, "missing-key"),
        (ZeroDivisionError, "div-zero-msg"),
    ],
    ids=["value", "runtime", "key", "zerodiv"],
)
def test_mismatch_with_exception(runner, exc_type, text):
    @click.command
    def cmd():
        click.echo("before-crash")
        raise exc_type(text)

    result = runner.invoke(cmd, [])
    assert result.exit_code == 1
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code(0)
    msg = str(exc_info.value)
    assert exc_type.__name__ in msg
    assert text in msg
    assert "before-crash" in msg
    assert exc_info.value.__cause__ is result.exception
    assert type(exc_info.value.__cause__) is exc_type


def test_exception_with_collection_not_containing(runner):
    @click.command
    def cmd():
        raise ValueError("collection-boom")

    result = runner.invoke(cmd, [])
    with pytest.raises(AssertionError) as exc_info:
        result.assert_exit_code([0, 2])
    assert "collection-boom" in str(exc_info.value)
    assert isinstance(exc_info.value.__cause__, ValueError)


def test_exception_exit_code_one_expected(runner):
    @click.command
    def cmd():
        raise ValueError("x")

    result = runner.invoke(cmd, [])
    assert result.assert_exit_code(1) is result
    assert result.assert_exit_code({1, 2}) is result


@pytest.mark.parametrize(
    "empty",
    [[], (), set(), frozenset()],
    ids=["list", "tuple", "set", "frozenset"],
)
def test_empty_collection_raises_value_error(runner, empty):
    @click.command
    def cmd():
        pass

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    with pytest.raises(ValueError):
        result.assert_exit_code(empty)


def test_empty_collection_with_nonzero_exit(runner):
    @click.command
    def cmd():
        sys.exit(2)

    result = runner.invoke(cmd, [])
    with pytest.raises(ValueError):
        result.assert_exit_code([])
