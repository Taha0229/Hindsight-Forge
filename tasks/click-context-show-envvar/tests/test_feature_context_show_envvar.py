import click
import pytest


@pytest.mark.parametrize(
    ('opt', 'envvar'),
    [
        ('name', 'MY_UNIQUE_NAME_VAR'),
        ('city', 'APP_CITY_SETTING'),
        ('level', 'LVL_ENV_Q7'),
    ],
    ids=['name', 'city', 'level'],
)
def test_context_settings_show_envvar_in_help(runner, opt, envvar):
    @click.command(context_settings={'show_envvar': True})
    @click.option(f'--{opt}', envvar=envvar, help='some help')
    def cmd(**kwargs):
        pass

    result = runner.invoke(cmd, ['--help'])
    assert result.exit_code == 0
    assert envvar in result.output


@pytest.mark.parametrize(
    ('hidden', 'visible'),
    [
        ('HIDDEN_ENV_AAA', 'VISIBLE_ENV_BBB'),
        ('SECRET_ONE', 'PUBLIC_TWO'),
        ('NOPE_ENV_X1', 'YEP_ENV_Y2'),
    ],
    ids=['aaa-bbb', 'one-two', 'x-y'],
)
def test_option_explicit_false_overrides_context(runner, hidden, visible):
    @click.command(context_settings={'show_envvar': True})
    @click.option('--a', envvar=hidden, show_envvar=False)
    @click.option('--b', envvar=visible)
    def cmd(a, b):
        pass

    result = runner.invoke(cmd, ['--help'])
    assert result.exit_code == 0
    assert hidden not in result.output
    assert visible in result.output


@pytest.mark.parametrize(
    'envvar',
    ['SUB_INHERIT_ENV_XYZ', 'CHILD_OPT_ENV', 'GRP_DOWN_ENV_9'],
    ids=['xyz', 'child', 'down'],
)
def test_subcommand_inherits_show_envvar_from_group(runner, envvar):
    @click.group(context_settings={'show_envvar': True})
    def grp():
        pass

    @grp.command()
    @click.option('--x', envvar=envvar)
    def sub(x):
        pass

    result = runner.invoke(grp, ['sub', '--help'])
    assert result.exit_code == 0
    assert envvar in result.output


def test_context_show_envvar_root_default_is_falsy():
    ctx = click.Context(click.Command('c'))
    assert not ctx.show_envvar


def test_context_show_envvar_root_true():
    ctx = click.Context(click.Command('c'), show_envvar=True)
    assert ctx.show_envvar is True


def test_context_show_envvar_child_inherits():
    cmd = click.Command('c')
    root = click.Context(cmd, show_envvar=True)
    child = click.Context(cmd, parent=root)
    grandchild = click.Context(cmd, parent=child)
    assert child.show_envvar is True
    assert grandchild.show_envvar is True


def test_context_show_envvar_child_override_false():
    cmd = click.Command('c')
    root = click.Context(cmd, show_envvar=True)
    child = click.Context(cmd, parent=root, show_envvar=False)
    assert child.show_envvar is False
    assert root.show_envvar is True


def test_context_show_envvar_child_of_default_root_is_falsy():
    cmd = click.Command('c')
    root = click.Context(cmd)
    child = click.Context(cmd, parent=root)
    assert not child.show_envvar


@pytest.mark.parametrize(
    ('envvar', 'value'),
    [
        ('ERR_HINT_ENV_NUM', 'abc'),
        ('COUNT_FROM_ENV', '1.5'),
        ('BAD_INT_ENV_7', 'x1'),
    ],
    ids=['abc', 'float', 'mixed'],
)
def test_error_message_includes_envvar_when_context_enables(runner, envvar, value):
    @click.command(context_settings={'show_envvar': True})
    @click.option('--num', type=int, envvar=envvar)
    def cmd(num):
        pass

    result = runner.invoke(cmd, ['--num', value])
    assert result.exit_code == 2
    assert envvar in result.output
