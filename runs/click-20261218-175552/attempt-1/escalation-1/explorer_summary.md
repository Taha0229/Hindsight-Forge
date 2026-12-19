FEATURE: Opt-in "arguments file" mode. An argument like `@args.txt` is replaced by the lines of that file. A line that itself starts with `@` includes another file.

INTERFACE: Pass `click.Context(..., args_file_prefix="@")`, or use `@click.command(context_settings={"args_file_prefix": "@"})`. It defaults to `None`, which inherits the parent context's value, so it is disabled at the root. Read it back as `ctx.args_file_prefix`.

FILES: src/click/core.py

SUMMARY: With a prefix set, `Command.parse_args` and `Group.parse_args` first expand the arguments through `Command._expand_args_files`, then parse as usual. An argument that starts with the prefix is replaced by the lines of the file it names. The file is read as UTF-8, and its lines are kept verbatim. Blank or whitespace-only lines and lines starting with `#` are skipped.
- **Nested includes:** a file line that starts with the prefix includes another file, to any depth. Its path is relative to the directory of the file containing it. Paths on the command line are relative to the current directory, and absolute paths are used as they are. A file that includes itself, directly or through other files, is an error. Including the same file twice in a row is fine.
- **`--`:** everything after `--` is left alone. That holds whether the `--` is on the command line or is a line in a file. Once it is seen, the rest of that file and the rest of the command line are literal, so a later `@x` stays `@x`.
- **Escape and lone prefix:** a doubled prefix, `@@x`, becomes the literal `@x`, on the command line or in a file. A lone prefix is kept as is.
- **Subcommands:** expansion happens once for the whole command line, at the outermost context that enables it. Subcommand contexts don't expand it again, and a group expands the subcommand's arguments too.
- **Errors:** a file that is unreadable, undecodable or recursive calls `ctx.fail` (usage error, exit code 2). The message is "Could not read arguments file 'x': …", where `x` is the path as written. With `resilient_parsing` the argument or line is left unchanged instead.
- **Validation:** a prefix that isn't a string raises `TypeError`, and an empty prefix raises `ValueError`.

I checked the nested includes, the cycle error and `--` inside a file with a scratch test, which I then deleted. The full suite passes. I did not rerun the earlier cases (subcommands, missing file, validation) in a scratch test after this change. The existing suite doesn't test the feature either.