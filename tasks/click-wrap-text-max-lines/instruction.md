# Add `max_lines` and `placeholder` to `wrap_text` and `HelpFormatter.write_dl`

Add line-limiting support to `click.wrap_text` and `click.formatting.HelpFormatter.write_dl`. Wrapped text can be cut to a maximum number of lines, with a placeholder marking the cut. The new parameters are optional and must not change existing behaviour when `max_lines` is not given.

## Requirements

- **`wrap_text` signature**: `click.wrap_text(text, width, ..., max_lines=None, placeholder='...')`. `max_lines` is the maximum number of output lines. `placeholder` is the string appended where the text was cut. The default placeholder is `'...'`.

- **Cutting behaviour**: When the wrapped text has more than `max_lines` lines, the result has exactly `max_lines` lines.
  - Earlier lines are unchanged.
  - The last kept line ends with the placeholder.
  - If the placeholder does not fit within `width` on the last kept line, drop trailing words from that line until the line, including the placeholder, is at most `width` characters wide.

- **Paragraph mode** (`preserve_paragraphs=True`): blank lines between paragraphs count toward `max_lines`.
  - If the cut falls right after a blank separator line, drop the trailing blank lines and append the placeholder to the last non-blank line.
  - If the cut falls on a content line, append the placeholder to that line and keep the blank line before it.
  - The placeholder is never placed on a blank line.

- **`wrap_text` validation**: validate `max_lines` up front, before any wrapping, so errors are raised even when the text is short and needs no cutting.
  - A non-int value raises `TypeError`. This includes `bool`, `str` and `float`.
  - An int below 1 (0 or negative) raises `ValueError`.

- **`HelpFormatter.write_dl`**: accept `max_lines=None` and `placeholder='...'` keyword arguments, for example `HelpFormatter(width=50).write_dl(rows, max_lines=N, placeholder='...')`.
  - `max_lines` applies to each row's description separately.
  - A description that wraps to more than `max_lines` lines is cut to `max_lines` lines. The last line ends with the placeholder, which is fitted into the description column by removing trailing words from the cut line as needed. The removed text must not appear in the output.
  - A row whose description fits within `max_lines` is written in full, with no placeholder.

- **`write_dl` validation**: validate `max_lines` up front, even when no row needs cutting. `max_lines=0` (or any int below 1) raises `ValueError`. A non-int value, including `max_lines=True`, raises `TypeError`.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
