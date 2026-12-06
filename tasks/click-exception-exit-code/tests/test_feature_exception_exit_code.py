import click
import pytest


@pytest.mark.parametrize("code", [7, 3, 42, 255], ids=["seven", "three", "forty-two", "max"])
def test_click_exception_custom_exit_code(code):
    e = click.ClickException("boom", exit_code=code)
    assert e.exit_code == code


@pytest.mark.parametrize("message", ["boom", "another", "x y z"], ids=["boom", "another", "spaces"])
def test_click_exception_default_exit_code_kept(message):
    assert click.ClickException(message, exit_code=7).exit_code == 7
    assert click.ClickException(message).exit_code == 1


def test_click_exception_exit_code_keyword_only():
    assert click.ClickException("boom", exit_code=7).exit_code == 7
    with pytest.raises(TypeError):
        click.ClickException("boom", 7)


@pytest.mark.parametrize("code", [9, 4, 100, 127], ids=["nine", "four", "hundred", "127"])
def test_usage_error_custom_exit_code(code):
    e = click.UsageError("bad", exit_code=code)
    assert e.exit_code == code


@pytest.mark.parametrize("message", ["bad", "worse", "a b"], ids=["bad", "worse", "spaces"])
def test_usage_error_default_exit_code_kept(message):
    assert click.UsageError(message, exit_code=9).exit_code == 9
    assert click.UsageError(message).exit_code == 2


def test_usage_error_exit_code_with_ctx_none():
    e = click.UsageError("bad", ctx=None, exit_code=11)
    assert e.exit_code == 11


@pytest.mark.parametrize(
    ("message", "code"),
    [("boom", 7), ("kaput", 3), ("oh-no", 99)],
    ids=["seven", "three", "ninety-nine"],
)
def test_click_exception_custom_exit_code_in_command(runner, message, code):
    @click.command
    def cmd():
        raise click.ClickException(message, exit_code=code)

    result = runner.invoke(cmd, [])
    assert result.exit_code == code
    assert message in result.output


@pytest.mark.parametrize(
    ("message", "code"),
    [("bad", 9), ("wrong-thing", 5), ("nope", 77)],
    ids=["nine", "five", "seventy-seven"],
)
def test_usage_error_custom_exit_code_in_command(runner, message, code):
    @click.command
    def cmd():
        raise click.UsageError(message, exit_code=code)

    result = runner.invoke(cmd, [])
    assert result.exit_code == code
    assert message in result.output


def test_default_exit_codes_in_command_unchanged(runner):
    @click.command
    def a():
        raise click.ClickException("boom")

    @click.command
    def b():
        raise click.UsageError("bad")

    @click.command
    def c():
        raise click.ClickException("boom", exit_code=7)

    assert runner.invoke(a, []).exit_code == 1
    assert runner.invoke(b, []).exit_code == 2
    assert runner.invoke(c, []).exit_code == 7


def test_zero_exit_code_attribute():
    assert click.ClickException("x", exit_code=0).exit_code == 0
    assert click.UsageError("x", exit_code=0).exit_code == 0


@pytest.mark.parametrize(
    "exc_type",
    [click.ClickException, click.UsageError],
    ids=["click-exception", "usage-error"],
)
def test_zero_exit_code_in_command(runner, exc_type):
    @click.command
    def cmd():
        raise exc_type("x", exit_code=0)

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0


@pytest.mark.parametrize(
    "value",
    ["3", True, 1.5, False, 2.0],
    ids=["str", "true", "float", "false", "float-whole"],
)
def test_click_exception_non_int_exit_code(value):
    assert click.ClickException("x", exit_code=4).exit_code == 4
    with pytest.raises(TypeError):
        click.ClickException("x", exit_code=value)


@pytest.mark.parametrize(
    "value",
    ["3", True, 1.5, False, "abc"],
    ids=["str", "true", "float", "false", "word"],
)
def test_usage_error_non_int_exit_code(value):
    assert click.UsageError("x", exit_code=4).exit_code == 4
    with pytest.raises(TypeError):
        click.UsageError("x", exit_code=value)


@pytest.mark.parametrize("code", [4, 0, 12], ids=["four", "zero", "twelve"])
def test_valid_int_still_works(code):
    assert click.ClickException("x", exit_code=code).exit_code == code
    assert click.UsageError("x", exit_code=code).exit_code == code
