import datetime

import pytest

import click


@pytest.mark.parametrize(
    ("value", "ymd"),
    [
        ("2024-03-05", (2024, 3, 5)),
        ("1999-12-31", (1999, 12, 31)),
        ("2030-07-01", (2030, 7, 1)),
    ],
    ids=["march", "newyears-eve", "july"],
)
def test_datetime_tz_parsed_string_utc(runner, value, ymd):
    seen = []

    @click.command()
    @click.option("--d", type=click.DateTime(tz=datetime.timezone.utc))
    def cmd(d):
        seen.append(d)

    result = runner.invoke(cmd, ["--d", value])
    assert result.exit_code == 0
    d = seen[0]
    assert d.tzinfo is datetime.timezone.utc
    assert d.utcoffset() == datetime.timedelta(0)
    assert (d.year, d.month, d.day) == ymd


@pytest.mark.parametrize(
    ("hours", "value"),
    [
        (2, "2024-03-05"),
        (-5, "2021-11-15"),
        (9, "2000-01-01"),
    ],
    ids=["plus2", "minus5", "plus9"],
)
def test_datetime_tz_parsed_string_custom_tz(runner, hours, value):
    tz = datetime.timezone(datetime.timedelta(hours=hours))
    seen = []

    @click.command()
    @click.option("--d", type=click.DateTime(tz=tz))
    def cmd(d):
        seen.append(d)

    result = runner.invoke(cmd, ["--d", value])
    assert result.exit_code == 0
    assert seen[0].tzinfo == tz
    assert seen[0].utcoffset() == datetime.timedelta(hours=hours)


@pytest.mark.parametrize(
    ("hours", "naive"),
    [
        (2, datetime.datetime(2024, 1, 2, 10, 30)),
        (-7, datetime.datetime(2020, 6, 15, 23, 59)),
        (0, datetime.datetime(1999, 12, 31, 0, 1)),
    ],
    ids=["plus2", "minus7", "utc"],
)
def test_datetime_tz_naive_datetime_gets_tz(hours, naive):
    tz = datetime.timezone(datetime.timedelta(hours=hours))
    t = click.DateTime(tz=tz)
    v = t.convert(naive, None, None)
    assert v.tzinfo == tz
    assert (v.year, v.month, v.day) == (naive.year, naive.month, naive.day)
    assert (v.hour, v.minute) == (naive.hour, naive.minute)


@pytest.mark.parametrize(
    ("value", "hours"),
    [
        ("2024-01-02 10:30:00+0500", 5),
        ("2024-01-02 10:30:00-0300", -3),
        ("2020-06-15 00:00:00+0000", 0),
    ],
    ids=["plus5", "minus3", "zero"],
)
def test_datetime_tz_aware_value_unchanged(value, hours):
    t = click.DateTime(
        formats=["%Y-%m-%d %H:%M:%S%z"],
        tz=datetime.timezone(datetime.timedelta(hours=11)),
    )
    v = t.convert(value, None, None)
    assert v.utcoffset() == datetime.timedelta(hours=hours)


def test_datetime_tz_aware_datetime_object_unchanged():
    original = datetime.timezone(datetime.timedelta(hours=4))
    t = click.DateTime(tz=datetime.timezone.utc)
    v = t.convert(datetime.datetime(2024, 1, 2, 10, 30, tzinfo=original), None, None)
    assert v.utcoffset() == datetime.timedelta(hours=4)


@pytest.mark.parametrize(
    "tz",
    [
        datetime.timezone.utc,
        datetime.timezone(datetime.timedelta(hours=3)),
        datetime.timezone(datetime.timedelta(hours=-8), "X"),
    ],
    ids=["utc", "plus3", "named"],
)
def test_datetime_tz_valid_construction(tz):
    click.DateTime(tz=tz)


@pytest.mark.parametrize(
    "bad",
    ["UTC", 0, 3600, ["UTC"], datetime.timedelta(hours=1)],
    ids=["str", "zero", "int", "list", "timedelta"],
)
def test_datetime_tz_invalid_construction(bad):
    # a valid tz must be accepted, so the TypeError below is about the value
    click.DateTime(tz=datetime.timezone.utc)
    with pytest.raises(TypeError):
        click.DateTime(tz=bad)


@pytest.mark.parametrize(
    "tz",
    [
        datetime.timezone.utc,
        datetime.timezone(datetime.timedelta(hours=2)),
        datetime.timezone(datetime.timedelta(hours=-4)),
    ],
    ids=["utc", "plus2", "minus4"],
)
def test_datetime_tz_info_dict_with_tz(tz):
    info = click.DateTime(tz=tz).to_info_dict()
    assert "tz" in info


@pytest.mark.parametrize(
    "formats",
    [None, ["%Y-%m-%d"], ["%Y-%m-%d", "%H:%M"]],
    ids=["default", "one", "two"],
)
def test_datetime_tz_info_dict_without_tz(formats):
    with_tz = click.DateTime(formats=formats, tz=datetime.timezone.utc)
    assert "tz" in with_tz.to_info_dict()
    info = click.DateTime(formats=formats).to_info_dict()
    assert "tz" not in info
