# Add a `tz` parameter to `click.DateTime`

Extend `click.DateTime` so it accepts an optional `tz` argument. When set, parsed or converted datetimes that have no time zone are given that time zone. The new constructor signature is `click.DateTime(formats=None, tz=None)`.

- `tz` is optional and defaults to `None`, which keeps the current behaviour. The default `formats` are unchanged.
- `tz` must be a `datetime.tzinfo` instance, for example `datetime.timezone.utc`. Constructing `DateTime(tz=...)` with a valid `tzinfo` succeeds. Constructing it with any other non-`None` value, such as the string `'UTC'`, raises `TypeError` at construction time.
- When `tz` is set and a string is parsed successfully, for example as an option value with `type=click.DateTime(tz=...)`, the resulting datetime's `tzinfo` is the configured `tz`. The year, month and day match the input string. With `datetime.timezone.utc`, the `utcoffset` is zero.
- When `tz` is set and `convert(value, None, None)` receives a naive `datetime` object, it returns that datetime with `tz` attached. The wall-clock fields (hour, minute and so on) stay the same; the time is not shifted or converted.
- A datetime that already has a time zone is left unchanged by `tz`. For example, a value parsed with a format containing `%z` keeps the `utcoffset` from the input string and is not replaced by the configured `tz`.
- `to_info_dict()` includes a `'tz'` key only when `tz` is set. Without `tz`, the info dict has no `'tz'` key.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
