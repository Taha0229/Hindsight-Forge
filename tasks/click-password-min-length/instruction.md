# Add `min_length` to `click.password_option`

Add an optional `min_length` parameter to `click.password_option`. When set, a password that is too short is rejected. At an interactive prompt, the user is asked again until a long-enough password is given.

- `click.password_option` accepts a new keyword argument `min_length`, which defaults to no minimum. It can be combined with the existing options, such as `confirmation_prompt` and `prompt`, and with a user-supplied `callback`.
- `min_length` must be a positive `int`. If it is `0`, a negative number, a `bool` (including `True`), or a string, `click.password_option(min_length=...)` raises `ValueError` when the decorator is built, not when the command runs.
- When `min_length` is set and the password typed at the prompt has fewer than `min_length` characters, it is rejected and the password prompt is shown again. This repeats until a password of at least `min_length` characters is given. For example, with `min_length=8`, input of a too-short line followed by a valid-length line makes the command run with the valid password. The command exits with code 0, and the password prompt appears exactly twice.
- If every supplied password is too short and the input runs out, the command aborts with exit code 1 and the command body never runs.
- A user-supplied `callback` still runs, but only after the length check. It never receives a value shorter than `min_length`. Its return value replaces the parameter value passed to the command.
- When no value is provided (the value is `None`), the length check is skipped. For example, with `prompt=False, min_length=3` and no `--password` given, the command runs with exit code 0 and receives `None`.
- The default password prompt text is the label `Password` followed by a colon (`Password:`). A re-prompt after a rejected password uses the same text as the first prompt, so each prompt can be counted by searching the output for that string.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
