# Add `Result.assert_exit_code` to `click.testing`

Add a method `assert_exit_code(expected=0)` to the `Result` object returned by `click.testing.CliRunner().invoke(...)`. It checks that the invocation exited with an expected exit code and returns the `Result`, so calls can be chained. On a mismatch it raises an `AssertionError` that describes the actual exit code and the captured output.

- Signature: `Result.assert_exit_code(expected=0)`. `expected` is either a single int or a collection of ints. The default is `0`.
- If the result's exit code equals `expected` (single int) or is a member of `expected` (collection), return the same `Result` object (`self`) and raise nothing. This holds for the default call with exit code 0 and for a collection that contains the exit code.
- If the exit code is not expected, raise `AssertionError`. The message must include:
  - the actual exit code;
  - the captured output text of the invocation, covering text written to stderr as well as stdout.
- If the invocation ended with an exception other than `SystemExit`, such as an unhandled exception raised by the command (exit code 1):
  - the `AssertionError` message must also include that exception, so both its type and its text appear;
  - the original exception instance must be set as the error's `__cause__`.
- If the invocation ended with a plain `SystemExit`, or otherwise did not end with a non-`SystemExit` exception, the `AssertionError` must have `__cause__` set to `None`.
- If `expected` is an empty collection, raise `ValueError` rather than `AssertionError`. This applies even when the actual exit code is 0, and the method must not return normally in that case.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
