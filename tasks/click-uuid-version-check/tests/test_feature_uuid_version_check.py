import uuid

import pytest

import click
from click.types import UUIDParameterType

V1 = "6fa459ea-ee8a-11ea-adc1-0242ac120002"
V3 = "6fa459ea-ee8a-3ca4-894e-db77e160355e"
V4_A = "f47ac10b-58cc-4372-a567-0e02b2c3d479"
V4_B = "9b2f1c5e-3d4a-4f6b-8c7d-1e2f3a4b5c6d"
V4_C = "123e4567-e89b-42d3-a456-426614174000"
V5 = "886313e1-3b8a-5372-9b90-0c9aee199e5d"
V7 = "017f22e2-79b0-7cc3-98c4-dc0c0c07398f"
V8 = "320c3d4d-cc00-875b-8ec9-32d5f69181c0"


@pytest.mark.parametrize(
    ("version", "value"),
    [
        (4, V4_A),
        (4, V4_B),
        (4, V4_C),
        (1, V1),
        (3, V3),
        (5, V5),
        (7, V7),
        (8, V8),
    ],
    ids=["v4-a", "v4-b", "v4-c", "v1", "v3", "v5", "v7", "v8"],
)
def test_uuid_version_accepts_matching(runner, version, value):
    @click.command()
    @click.argument("u", type=UUIDParameterType(version=version))
    def cmd(u):
        assert isinstance(u, uuid.UUID)
        click.echo(f"{u}|{u.version}")

    result = runner.invoke(cmd, [value])
    assert result.exit_code == 0
    assert result.output.strip() == f"{value}|{version}"


@pytest.mark.parametrize(
    ("version", "value"),
    [
        (4, V1),
        (4, V3),
        (4, V5),
        (4, V7),
        (1, V4_A),
        (7, V8),
        (8, V4_B),
    ],
    ids=["4-got-1", "4-got-3", "4-got-5", "4-got-7", "1-got-4", "7-got-8", "8-got-4"],
)
def test_uuid_version_rejects_mismatch_argument(runner, version, value):
    @click.command()
    @click.argument("u", type=UUIDParameterType(version=version))
    def cmd(u):
        click.echo("should not run")

    result = runner.invoke(cmd, [value])
    assert result.exit_code == 2
    assert "should not run" not in result.output


@pytest.mark.parametrize(
    ("version", "value"),
    [(4, V4_A), (4, V4_C), (1, V1), (5, V5)],
    ids=["v4-a", "v4-c", "v1", "v5"],
)
def test_uuid_version_option_accepts(runner, version, value):
    @click.command()
    @click.option("--id", "u", type=UUIDParameterType(version=version))
    def cmd(u):
        click.echo(str(u.version))

    result = runner.invoke(cmd, ["--id", value])
    assert result.exit_code == 0
    assert result.output.strip() == str(version)


@pytest.mark.parametrize(
    ("version", "value"),
    [(4, V1), (4, V5), (3, V4_B)],
    ids=["4-got-1", "4-got-5", "3-got-4"],
)
def test_uuid_version_option_rejects(runner, version, value):
    @click.command()
    @click.option("--id", "u", type=UUIDParameterType(version=version))
    def cmd(u):
        click.echo("should not run")

    result = runner.invoke(cmd, ["--id", value])
    assert result.exit_code == 2
    assert "should not run" not in result.output


@pytest.mark.parametrize("value", [V4_A, V4_B, V4_C], ids=["a", "b", "c"])
def test_uuid_convert_object_matching_version(value):
    t = UUIDParameterType(version=4)
    u = uuid.UUID(value)
    result = t.convert(u, None, None)
    assert isinstance(result, uuid.UUID)
    assert result == u


@pytest.mark.parametrize(
    "value", [V1, V3, V5, V7, V8], ids=["v1", "v3", "v5", "v7", "v8"]
)
def test_uuid_convert_object_mismatched_version(value):
    t = UUIDParameterType(version=4)
    with pytest.raises(click.BadParameter):
        t.convert(uuid.UUID(value), None, None)


@pytest.mark.parametrize(
    "version", [0, 9, -1, 10, 100], ids=["0", "9", "-1", "10", "100"]
)
def test_uuid_version_out_of_range(version):
    with pytest.raises(ValueError):
        UUIDParameterType(version=version)


@pytest.mark.parametrize("version", [1, 2, 4, 8], ids=["1", "2", "4", "8"])
def test_uuid_version_in_range(version):
    UUIDParameterType(version=version)


@pytest.mark.parametrize("version", [1, 4, 7, 8], ids=["1", "4", "7", "8"])
def test_uuid_repr_without_version_differs_from_versioned(version):
    assert repr(UUIDParameterType()) == "UUID"
    assert repr(UUIDParameterType(version=version)) != "UUID"


@pytest.mark.parametrize("version", [1, 4, 7, 8], ids=["1", "4", "7", "8"])
def test_uuid_repr_with_version(version):
    r = repr(UUIDParameterType(version=version))
    assert r.startswith("UUID")
    assert str(version) in r
