import pytest

import click


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _rest_cli(seen):
    @click.command(context_settings={"args_file_prefix": "@"})
    @click.option("--name")
    @click.argument("rest", nargs=-1)
    def cli(name, rest):
        seen["name"] = name
        seen["rest"] = list(rest)

    return cli


@pytest.mark.parametrize(
    ("name", "count", "flag"),
    [("bob", 3, True), ("alice", 10, False), ("x", 0, True)],
    ids=["bob", "alice", "zero"],
)
def test_args_file_expansion_with_nested_includes(runner, tmp_path, name, count, flag):
    _write(tmp_path / "a.txt", f"# comment\n\n   \n--name\n{name}\n@sub/b.txt\n")
    _write(tmp_path / "sub" / "b.txt", f"--count\n{count}\n@c.txt\n")
    _write(tmp_path / "sub" / "c.txt", "--flag\n" if flag else "# nothing here\n")

    @click.command(context_settings={"args_file_prefix": "@"})
    @click.option("--name")
    @click.option("--count", type=int)
    @click.option("--flag", is_flag=True)
    def cli(name, count, flag):
        click.echo(f"{name}|{count}|{flag}")

    result = runner.invoke(cli, ["@" + str(tmp_path / "a.txt")])
    assert result.exit_code == 0
    assert result.output == f"{name}|{count}|{flag}\n"


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["@@lit"], ["@lit"]),
        (["@@a", "@@b"], ["@a", "@b"]),
        (["x", "@@y"], ["x", "@y"]),
    ],
    ids=["single", "two", "mixed"],
)
def test_doubled_prefix_becomes_literal(runner, args, expected):
    seen = {}
    result = runner.invoke(_rest_cli(seen), args)
    assert result.exit_code == 0
    assert seen["rest"] == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["@"], ["@"]),
        (["a", "@", "b"], ["a", "@", "b"]),
        (["@", "@"], ["@", "@"]),
    ],
    ids=["only", "between", "twice"],
)
def test_lone_prefix_is_kept(runner, args, expected):
    seen = {}
    result = runner.invoke(_rest_cli(seen), args)
    assert result.exit_code == 0
    assert seen["rest"] == expected


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ([], ["@nope", "@@x"]),
        (["a"], ["@@y"]),
        (["p", "q"], ["@missing", "@", "@@z"]),
    ],
    ids=["nothing-before", "one-before", "two-before"],
)
def test_command_line_double_dash_is_literal(runner, before, after):
    seen = {}
    result = runner.invoke(_rest_cli(seen), before + ["--"] + after)
    assert result.exit_code == 0
    assert seen["rest"] == before + after


def test_existing_file_after_double_dash_not_expanded(runner, tmp_path):
    path = tmp_path / "f.txt"
    _write(path, "--name\nbob\n")
    seen = {}
    result = runner.invoke(_rest_cli(seen), ["--", "@" + str(path)])
    assert result.exit_code == 0
    assert seen["name"] is None
    assert seen["rest"] == ["@" + str(path)]


@pytest.mark.parametrize(
    ("content", "name", "file_rest"),
    [
        ("--name\nbob\n--\n@@y\n@z\n", "bob", ["@@y", "@z"]),
        ("--name\nalice\n--\n@other\n", "alice", ["@other"]),
        ("# c\n--name\ncarol\n\n--\n@@@w\nplain\n", "carol", ["@@@w", "plain"]),
    ],
    ids=["basic", "single-line", "comment-and-blank"],
)
def test_double_dash_line_in_file_is_literal(runner, tmp_path, content, name, file_rest):
    path = tmp_path / "f.txt"
    _write(path, content)
    seen = {}
    result = runner.invoke(_rest_cli(seen), ["@" + str(path), "@nope", "@@w"])
    assert result.exit_code == 0
    assert seen["name"] == name
    assert seen["rest"] == file_rest + ["@nope", "@@w"]


def test_all_literal_handling_together(runner, tmp_path):
    path = tmp_path / "f.txt"
    _write(path, "--name\nbob\n--\n@@y\n@z\n")
    seen = {}
    result = runner.invoke(_rest_cli(seen), ["@", "@@lit", "@" + str(path), "@nope"])
    assert result.exit_code == 0
    assert seen["name"] == "bob"
    assert seen["rest"] == ["@", "@lit", "@@y", "@z", "@nope"]


@pytest.mark.parametrize(
    "files",
    [
        {"a.txt": "@b.txt\n", "b.txt": "@a.txt\n"},
        {"a.txt": "@a.txt\n"},
        {"a.txt": "--x\n@b.txt\n", "b.txt": "@c.txt\n", "c.txt": "@a.txt\n"},
    ],
    ids=["two-cycle", "self", "three-cycle"],
)
def test_recursive_include_is_usage_error(runner, tmp_path, files):
    for fname, text in files.items():
        _write(tmp_path / fname, text)

    @click.command(context_settings={"args_file_prefix": "@"})
    @click.argument("rest", nargs=-1)
    def cli(rest):
        pass

    result = runner.invoke(cli, ["@" + str(tmp_path / "a.txt")])
    assert result.exit_code == 2


@pytest.mark.parametrize(
    "fname", ["missing.txt", "nope.args", "sub/none.txt"], ids=["a", "b", "c"]
)
def test_missing_args_file_is_usage_error(runner, tmp_path, fname):
    @click.command(context_settings={"args_file_prefix": "@"})
    @click.argument("rest", nargs=-1)
    def cli(rest):
        pass

    result = runner.invoke(cli, ["@" + str(tmp_path / fname)])
    assert result.exit_code == 2


@pytest.mark.parametrize(
    "value", [5, 1.5, b"@", ["@"], 0],
    ids=["int", "float", "bytes", "list", "zero"],
)
def test_non_string_prefix_raises_type_error(value):
    cmd = click.Command("x")
    # a valid string prefix is accepted and exposed
    assert click.Context(cmd, args_file_prefix="@").args_file_prefix == "@"
    with pytest.raises(TypeError):
        click.Context(cmd, args_file_prefix=value)


def test_empty_prefix_raises_value_error():
    with pytest.raises(ValueError):
        click.Context(click.Command("x"), args_file_prefix="")


@pytest.mark.parametrize("prefix", ["@", "+", "@@"], ids=["at", "plus", "double"])
def test_prefix_attribute_and_inheritance(prefix):
    cmd = click.Command("x")
    parent = click.Context(cmd, args_file_prefix=prefix)
    assert parent.args_file_prefix == prefix
    child = click.Context(cmd, parent=parent)
    assert child.args_file_prefix == prefix


def test_root_prefix_defaults_to_none():
    assert click.Context(click.Command("x")).args_file_prefix is None


def test_root_without_prefix_child_is_none():
    cmd = click.Command("x")
    parent = click.Context(cmd)
    assert click.Context(cmd, parent=parent).args_file_prefix is None


@pytest.mark.parametrize("value", [7, 0, 42], ids=["seven", "zero", "forty-two"])
def test_group_expands_subcommand_arguments(runner, tmp_path, value):
    path = tmp_path / "n.txt"
    _write(path, f"--n\n{value}\n")

    @click.group(context_settings={"args_file_prefix": "@"})
    def cli():
        pass

    @cli.command()
    @click.option("--n", type=int)
    def sub(n):
        click.echo(f"n={n}")

    result = runner.invoke(cli, ["sub", "@" + str(path)])
    assert result.exit_code == 0
    assert result.output == f"n={value}\n"


def test_group_subcommand_multiple_options_from_file(runner, tmp_path):
    path = tmp_path / "opts.txt"
    _write(path, "# opts\n--n\n3\n\n--tag\nfoo\n")

    @click.group(context_settings={"args_file_prefix": "@"})
    def cli():
        pass

    @cli.command()
    @click.option("--n", type=int)
    @click.option("--tag")
    def sub(n, tag):
        click.echo(f"{n}|{tag}")

    result = runner.invoke(cli, ["sub", "@" + str(path)])
    assert result.exit_code == 0
    assert result.output == "3|foo\n"
