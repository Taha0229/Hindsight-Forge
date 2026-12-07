import click
import pytest


@pytest.mark.parametrize(
    ("min_length", "text", "short", "good"),
    [
        (8, "short\nlongenough\n", "short", "longenough"),
        (5, "abc\nabcdef\n", "abc", "abcdef"),
        (3, "a\nxyz\n", "a", "xyz"),
        (10, "123456789\n1234567890123\n", "123456789", "1234567890123"),
    ],
    ids=["len8", "len5", "len3", "len10"],
)
def test_password_min_length_reprompts(runner, min_length, text, short, good):
    @click.command()
    @click.password_option(min_length=min_length, confirmation_prompt=False)
    def cmd(password):
        click.echo(f"len={len(password)}")

    result = runner.invoke(cmd, input=text)
    assert result.exit_code == 0
    assert f"len={len(good)}" in result.output
    assert f"len={len(short)}" not in result.output
    assert result.output.count("Password:") == 2


@pytest.mark.parametrize(
    ("min_length", "text"),
    [
        (8, "abc\nxy\n"),
        (4, "a\nab\nabc\n"),
        (6, "12345\n"),
    ],
    ids=["two-short", "three-short", "one-short"],
)
def test_password_min_length_all_short_aborts(runner, min_length, text):
    @click.command()
    @click.password_option(min_length=min_length, confirmation_prompt=False)
    def cmd(password):
        click.echo("len=%d" % len(password))

    result = runner.invoke(cmd, input=text)
    assert result.exit_code == 1
    assert "len=" not in result.output


@pytest.mark.parametrize(
    ("min_length", "text", "expected"),
    [
        (8, "short\nlongenough\n", "LONGENOUGH"),
        (4, "ab\nabcd\n", "ABCD"),
        (6, "a\nabc\nabcdefg\n", "ABCDEFG"),
    ],
    ids=["len8", "len4", "len6"],
)
def test_password_min_length_with_callback(runner, min_length, text, expected):
    seen = []

    def cb(ctx, param, value):
        seen.append(value)
        return value.upper()

    @click.command()
    @click.password_option(
        min_length=min_length, confirmation_prompt=False, callback=cb
    )
    def cmd(password):
        click.echo("pw=" + password)

    result = runner.invoke(cmd, input=text)
    assert result.exit_code == 0
    assert len(seen) > 0
    assert all(len(s) >= min_length for s in seen if s is not None)
    assert f"pw={expected}" in result.output


@pytest.mark.parametrize(
    "value",
    [0, -1, -10, True, False, "8", "abc"],
    ids=["zero", "neg1", "neg10", "true", "false", "str8", "strabc"],
)
def test_password_min_length_invalid_raises(value):
    with pytest.raises(ValueError):

        @click.command()
        @click.password_option(min_length=value)
        def cmd(password):
            pass


@pytest.mark.parametrize("min_length", [1, 3, 8, 20], ids=["1", "3", "8", "20"])
def test_password_min_length_none_skips_check(runner, min_length):
    @click.command()
    @click.password_option(
        min_length=min_length, prompt=False, confirmation_prompt=False
    )
    def cmd(password):
        click.echo(f"value={password!r}")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert "value=None" in result.output
