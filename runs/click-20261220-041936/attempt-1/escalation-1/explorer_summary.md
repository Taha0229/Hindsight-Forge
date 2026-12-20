FEATURE: `click.wrap_text` can cap its output at a number of lines and mark the cut with a placeholder. `HelpFormatter.write_text` and `HelpFormatter.write_dl` take the same limit.

INTERFACE:
- `wrap_text(text, width=78, initial_indent="", subsequent_indent="", preserve_paragraphs=False, max_lines=None, placeholder="...")`
- `HelpFormatter.write_text(text, max_lines=None, placeholder="...")`
- `HelpFormatter.write_dl(rows, col_max=30, col_spacing=2, max_lines=None, placeholder="...")`

FILES: src/click/formatting.py, src/click/_textwrap.py

SUMMARY:
- **Default:** With `max_lines=None`, output is unchanged.
- **Cutting:** With `max_lines` set, text that wraps to more lines than that is cut to `max_lines`. Blank lines between paragraphs count towards the limit.
- **Placeholder:** Trailing blank lines are dropped, and `placeholder` goes on the last line that has content. If the placeholder doesn't fit in `width`, trailing words are dropped from that line first. ANSI codes inside dropped words are kept after the placeholder, so styles still close.
- **`write_text`:** It passes `max_lines` and `placeholder` straight through to `wrap_text`.
- **`write_dl` (new):** `max_lines` applies to each row's description separately. It counts lines in the description column, so a term on its own line doesn't use up the budget. The placeholder has to fit in that column's width, which is the available width minus the term column. Rows that fit are untouched. Rows with no description are skipped.
- **Errors:** A `max_lines` that isn't an `int`, including a `bool`, raises `TypeError`, and one below 1 raises `ValueError`. Both are checked up front, so `write_dl` raises even when no row needs cutting. A `ValueError` is also raised when the indent plus the placeholder is wider than the width and the text actually has to be cut.

The full suite passes. For the new `write_dl` option I only ran a scratch test and then deleted it. It covered cutting one row, leaving a short row alone, and the `TypeError` and `ValueError` cases. I added no permanent tests, and ANSI styling in `write_dl` and paragraph-mode `write_dl` descriptions weren't tested.