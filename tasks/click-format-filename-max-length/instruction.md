# Add `max_length` option to `click.utils.format_filename`

Add an optional `max_length` parameter to `click.utils.format_filename` so callers can cap the length of the formatted name. When the name is too long, it is cut at the start and prefixed with `...`, so the end of the name (the most informative part) is kept.

- The new signature accepts `max_length` as an integer keyword argument, alongside the existing `shorten` argument. The default behaviour (no `max_length` given) must remain unchanged.
- Truncation applies to the formatted name, i.e. the string `format_filename` would otherwise return.
- If the formatted name is longer than `max_length`, the result is `"..."` followed by the last `max_length - 3` characters of the formatted name. The result is exactly `max_length` characters long.
- If the formatted name's length is less than or equal to `max_length`, it is returned unchanged, with no `...` prefix. This covers both a length equal to `max_length` and a length below it.
- Truncation happens after `shorten` is applied. With `shorten=True`, the path is first reduced to its basename, and the length limit applies to that basename:
  - a basename longer than `max_length` is truncated to `"..."` plus its last `max_length - 3` characters;
  - a basename that fits is returned whole, even if the full path was longer than `max_length`.
- A `max_length` below 4 raises `ValueError`. This applies even when the name is short enough that no truncation would be needed. A `max_length` of 4 is accepted, and the result is at most 4 characters long.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
