FEATURE: Opt-in "arguments file" mode: an argument like `@args.txt` is replaced by the lines of that file.
INTERFACE: `click.Context(..., args_file_prefix="@")`, or `@click.command(context_settings={"args_file_prefix": "@"})`. It defaults to `None`, which inherits the parent context's value, so it is disabled at the root. Read it back as `ctx.args_file_prefix`.
FILES: src/click/core.py
SUMMARY: With a prefix set, `Command.parse_args` and `Group.parse_args` first expand arguments through the new `Command._expand_args_files`, then parse as usual. Each argument starting with the prefix is replaced by the file's lines, read as UTF-8 and verbatim. Blank or whitespace-only lines and lines starting with `#` are skipped.

- **Not expanded:** everything after `--` is left alone. A lone prefix is kept as is. File contents are not expanded again, so an `@b` line stays `@b`.
- **Escape:** a doubled prefix, `@@x`, becomes the literal `@x`.
- **Subcommands:** expansion happens once for the whole command line, at the outermost context that enables it, so subcommand contexts don't expand it again. That also means a group expands the subcommand's arguments too.
- **Errors:** an unreadable or undecodable file calls `ctx.fail` (usage error, exit code 2) with "Could not read arguments file 'x': …". With `resilient_parsing` the argument is left unchanged instead.
- **Validation:** a prefix that isn't a string raises `TypeError`, and an empty prefix raises `ValueError`.

The full suite passes. I also ran a scratch test of the feature (discarded) covering expansion, subcommands, the escape, `--`, a missing file and the validation errors.