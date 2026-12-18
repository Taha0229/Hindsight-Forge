# Add case-insensitive, ANSI-aware sorting to `HelpFormatter.write_dl`

Add a `sort` option to `click.formatting.HelpFormatter.write_dl(rows, sort=True)`. When it is true, the definition-list rows are ordered by their term before being written. The ordering is case-insensitive, ignores ANSI styling, is stable, and works for any iterable of rows, including a one-shot generator.

- `write_dl(rows, sort=True)` orders the rows alphabetically by term, ignoring letter case. An uppercase term sorts among lowercase terms by its letter, not before them. No error is raised.
- Terms are compared by plain character-code order of their lowercased text, so punctuation such as hyphens sorts before letters. Alphabetical ordering does not define how non-letter characters are ordered, so this rule applies to them.
- When sorting, ANSI escape codes in terms are ignored. A term wrapped in ANSI styling is ordered by its visible text (compared case-insensitively) among plain terms, not by the escape character.
- The sort is stable. Rows whose terms are equal when case is ignored keep their original relative input order, and other rows are sorted around them.
- `rows` may be a one-shot generator of `(term, description)` pairs. With `sort=True` it must still be fully consumed and its rows sorted by term in the output.
- Only the order of the rows changes. The term and description content and the rest of the output format stay as they are.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
