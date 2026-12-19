# Add `args_file_prefix` support to click contexts

Add an opt-in `args_file_prefix` setting to `click.Context`. When set (for example via `context_settings={'args_file_prefix': '@'}`), command-line arguments that start with the prefix are treated as references to argument files and replaced by the lines of those files before parsing. By default the feature is off.

Requirements:

- `click.Context` accepts a keyword argument `args_file_prefix` and exposes it as the attribute `ctx.args_file_prefix`. It can also be supplied through `context_settings` on `click.command` and `click.group`.
- Validation: a non-string prefix raises `TypeError`, and an empty string raises `ValueError`.
- Default and inheritance: a root context created without a prefix has `args_file_prefix` equal to `None`. A child context created without its own prefix inherits the parent's value (e.g. `'@'`).
- Expansion: when a prefix is set, an argument of the form `<prefix><path>` is replaced by the lines of the named file. Each line becomes one argument. Blank lines (including lines containing only whitespace) and lines starting with `#` are skipped. The expanded arguments are then parsed as if they had been typed on the command line, so options contained in the file are received by the command, and the command exits with code 0.
- Nested includes: a file may itself contain `<prefix><path>` lines, which are expanded in turn. A relative path in a nested include is resolved relative to the directory of the file that includes it.
- Literal handling:
  - Everything after a `--` is left literal and not expanded or unescaped. This applies to a `--` on the command line and to a `--` line inside a file. After a `--` line in a file, the remaining lines of that file and the remaining command-line items are passed through unchanged (e.g. `@z` or `@nope` stay as written, `@@y` stays `@@y`). Options appearing in the file before the `--` are still applied.
  - Before any `--`, a doubled prefix at the start of an argument (e.g. `@@lit`) becomes a literal single prefix (`@lit`) and is not treated as a file reference.
  - An argument consisting only of the prefix (a lone `@`) is kept unchanged.
- Errors: a recursive include (e.g. file a includes b, which includes a) or a reference to a file that does not exist causes a usage error with exit code 2.
- Groups: when a group has the prefix enabled, arguments belonging to its subcommand are also expanded. For example, invoking the group with the subcommand name followed by an `@file` argument runs the subcommand with the option values from the file.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
