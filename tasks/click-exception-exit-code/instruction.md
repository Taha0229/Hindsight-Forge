# Add `exit_code` argument to `ClickException` and `UsageError`

Allow `ClickException` and `UsageError` to take a keyword-only `exit_code` argument that overrides the class-level default exit code for that instance. This lets a command raise an exception that makes the process exit with a custom code.

- `click.ClickException(message, exit_code=N)` accepts a keyword-only `exit_code`. The instance's `exit_code` attribute equals the given value. Without the argument, the instance keeps the class default (1).
- `click.UsageError(message, ctx=None, exit_code=N)` accepts a keyword-only `exit_code`. The instance's `exit_code` attribute equals the given value. Without the argument, the instance keeps the class default (2).
- When a command run through `click.testing.CliRunner().invoke(command)` raises a `ClickException` or `UsageError` with a custom `exit_code`, `result.exit_code` equals that code, and the error message text still appears in the output.
- An `exit_code` of `0` is accepted and used. It must not be treated as unset, so the instance's `exit_code` is 0 rather than the class default. When such an exception is raised from a command run by `CliRunner`, the result exit code is 0.
- A non-int `exit_code` raises `TypeError` at construction, for both `ClickException` and `UsageError`. This includes `str` and `float` values, and `bool` values such as `True`, even though `bool` is a subclass of `int`. A valid int must still work.
- Not passing `exit_code` leaves existing behaviour unchanged.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
