import click
import pytest


@pytest.mark.parametrize(("args", "expected"), [(["--port", "5"], True), (["--port", "0"], True), (["--port", "1"], True), (["--port", "65535"], True)], ids=["five", "zero", "same-as-default", "large"])
def test_explicit_option_given_on_command_line(runner, args, expected):
    res = {}

    @click.command()
    @click.option("--port", default=1, type=int)
    def cmd(port):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert res["explicit"] is expected


def test_explicit_with_pass_context(runner):
    res = {}

    @click.command()
    @click.option("--name", default="x")
    @click.pass_context
    def cmd(ctx, name):
        res["given"] = ctx.is_parameter_explicit("name")

    result = runner.invoke(cmd, ["--name", "bob"])
    assert result.exit_code == 0
    assert res["given"] is True


def test_explicit_short_option_and_argument(runner):
    res = {}

    @click.command()
    @click.option("-n", "--count", default=3, type=int)
    @click.argument("item")
    def cmd(count, item):
        ctx = click.get_current_context()
        res["count"] = ctx.is_parameter_explicit("count")
        res["item"] = ctx.is_parameter_explicit("item")

    result = runner.invoke(cmd, ["-n", "7", "thing"])
    assert result.exit_code == 0
    assert res["count"] is True
    assert res["item"] is True


def test_explicit_flag_given(runner):
    res = {}

    @click.command()
    @click.option("--verbose", is_flag=True)
    def cmd(verbose):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit("verbose")

    result = runner.invoke(cmd, ["--verbose"])
    assert result.exit_code == 0
    assert res["explicit"] is True


@pytest.mark.parametrize(("default", "type_"), [(1, int), ("abc", str), (2.5, float)], ids=["int", "str", "float"])
def test_default_is_not_explicit(runner, default, type_):
    res = {}

    @click.command()
    @click.option("--port", default=default, type=type_)
    def cmd(port):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert res["explicit"] is False


def test_default_is_not_explicit_with_pass_context(runner):
    res = {}

    @click.command()
    @click.option("--port", default=1, type=int)
    @click.pass_context
    def cmd(ctx, port):
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert res["explicit"] is False


def test_no_default_option_not_supplied_is_not_explicit(runner):
    res = {}

    @click.command()
    @click.option("--tag")
    def cmd(tag):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit("tag")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert res["explicit"] is False


@pytest.mark.parametrize(("default_map", "value"), [({"port": 9}, 9), ({"port": 100}, 100), ({"port": 0}, 0)], ids=["nine", "hundred", "zero"])
def test_default_map_is_not_explicit(runner, default_map, value):
    res = {}

    @click.command(context_settings={"default_map": default_map})
    @click.option("--port", default=1, type=int)
    def cmd(port):
        ctx = click.get_current_context()
        res["port"] = port
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert res["port"] == value
    assert res["explicit"] is False


def test_command_line_overrides_default_map_is_explicit(runner):
    res = {}

    @click.command(context_settings={"default_map": {"port": 9}})
    @click.option("--port", default=1, type=int)
    def cmd(port):
        ctx = click.get_current_context()
        res["port"] = port
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, ["--port", "5"])
    assert result.exit_code == 0
    assert res["port"] == 5
    assert res["explicit"] is True


@pytest.mark.parametrize("name", ["nonexistent", "", "PORT", "--port"], ids=["missing", "empty", "wrong-case", "flag-spelling"])
@pytest.mark.parametrize("args", [["--port", "5"], []], ids=["given", "default"])
def test_unknown_name_is_not_explicit(runner, name, args):
    res = {}

    @click.command()
    @click.option("--port", default=1, type=int)
    def cmd(port):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit(name)

    result = runner.invoke(cmd, args)
    assert result.exit_code == 0
    assert res["explicit"] is False


def test_mixed_parameters(runner):
    res = {}

    @click.command()
    @click.option("--a", default=1, type=int)
    @click.option("--b", default=2, type=int)
    @click.pass_context
    def cmd(ctx, a, b):
        res["a"] = ctx.is_parameter_explicit("a")
        res["b"] = ctx.is_parameter_explicit("b")
        res["c"] = ctx.is_parameter_explicit("c")

    result = runner.invoke(cmd, ["--b", "10"])
    assert result.exit_code == 0
    assert res == {"a": False, "b": True, "c": False}


def test_environment_variable_unset_is_not_explicit(runner):
    res = {}

    @click.command()
    @click.option("--port", default=1, type=int, envvar="FEATURE_TEST_PORT_UNSET")
    def cmd(port):
        ctx = click.get_current_context()
        res["explicit"] = ctx.is_parameter_explicit("port")

    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert res["explicit"] is False
