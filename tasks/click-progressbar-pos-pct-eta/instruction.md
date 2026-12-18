# Add `pos` and `pct` keys to progress bar templates

Extend `click.progressbar` so a custom `bar_template` can render the position and the percentage separately, using new `pos` and `pct` keys alongside the existing template keys. Using these keys in a template must no longer raise `KeyError` when the progress line is formatted with `format_progress_line()`.

- `%(pos)s` and `%(pct)s` are valid keys in `bar_template`, and they can be used together with `%(eta)s` and the other existing keys.
- When the bar has a known length, `pos` renders as `position/length`. For example, `5/10` after `bar.update(5)` on a bar with `length=10`.
- When the bar has a known length, `pct` renders the percentage as an integer followed by `%`, with no padding. For example, `50%`, not ` 50%` or any space-padded form.
- When the bar length is unknown (for example, a bar built from a generator with no length), `pct` is an empty string. `pos` is just the current position, with no slash and no total. For example, `3` after `bar.update(3)`.
- Once the bar has finished (the bar's `finished` attribute is true), `pos` shows the full count (for example `4/4`), `pct` shows `100%`, and `eta` is an empty string.
- `eta` is an empty string whenever the estimated time is not yet known. Whether it is known is determined by the bar's `eta_known` attribute, which callers may assign directly to force the state. When it is known, the `eta` key renders the output of the bar's `format_eta()` method.
- For a bar with unknown length, the eta is never considered known, so the `eta` key renders as an empty string.
- For example, with `click.progressbar(length=10, bar_template="%(pos)s|%(pct)s|%(eta)s")` and `bar.update(5)`, `format_progress_line()` yields a line containing `5/10`, then `50%`, then an empty eta, joined by the template's `|` separators.
- Existing template keys and the default template's rendering must continue to behave as before.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
