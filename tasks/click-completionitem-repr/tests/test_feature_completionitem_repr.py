import pytest

from click.shell_completion import CompletionItem


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (
            CompletionItem("a", type="file", help="x", k=1),
            "CompletionItem('a', type='file', help='x', k=1)",
        ),
        (
            CompletionItem("b", type="dir", help="hello", name="n", other=2),
            "CompletionItem('b', type='dir', help='hello', name='n', other=2)",
        ),
        (
            CompletionItem("--opt", type="file", help="y", flag=True),
            "CompletionItem('--opt', type='file', help='y', flag=True)",
        ),
        (
            CompletionItem("it's", help="h", extra=[1, 2]),
            'CompletionItem("it\'s", help=\'h\', extra=[1, 2])',
        ),
    ],
    ids=["basic", "two-extras", "bool-extra", "quote-and-list"],
)
def test_repr_full(item, expected):
    assert repr(item) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a", "CompletionItem('a')"),
        ("hello", "CompletionItem('hello')"),
        ("--flag", "CompletionItem('--flag')"),
        ("", "CompletionItem('')"),
    ],
    ids=["a", "word", "flag", "empty"],
)
def test_repr_defaults_omitted(value, expected):
    r = repr(CompletionItem(value))
    assert r == expected
    assert "type=" not in r
    assert "help=" not in r


def test_repr_plain_type_explicit_omitted():
    assert repr(CompletionItem("a", type="plain")) == "CompletionItem('a')"
    assert (
        repr(CompletionItem("a", type="plain", help="x"))
        == "CompletionItem('a', help='x')"
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a", "CompletionItem('a', help='')"),
        ("bb", "CompletionItem('bb', help='')"),
        ("--x", "CompletionItem('--x', help='')"),
    ],
    ids=["a", "bb", "opt"],
)
def test_repr_empty_help_shown(value, expected):
    r = repr(CompletionItem(value, help=""))
    assert r == expected
    assert "type=" not in r


def test_repr_empty_help_with_type():
    assert (
        repr(CompletionItem("a", type="file", help=""))
        == "CompletionItem('a', type='file', help='')"
    )


def test_repr_subclass_name_and_kwarg_order():
    class MyItem(CompletionItem):
        pass

    class Other(CompletionItem):
        pass

    assert repr(MyItem("b", z=1, y=2)) == "MyItem('b', z=1, y=2)"
    assert repr(MyItem("b", y=2, z=1)) == "MyItem('b', y=2, z=1)"
    assert repr(Other("c", m="q", a=3, k=None)) == "Other('c', m='q', a=3, k=None)"
    assert (
        repr(Other("c", type="file", help="h", b=1))
        == "Other('c', type='file', help='h', b=1)"
    )


def test_repr_type_only():
    assert repr(CompletionItem("a", type="file")) == "CompletionItem('a', type='file')"
    assert repr(CompletionItem("a", type="dir")) == "CompletionItem('a', type='dir')"
    assert (
        repr(CompletionItem("a", type="file", z=1))
        == "CompletionItem('a', type='file', z=1)"
    )
