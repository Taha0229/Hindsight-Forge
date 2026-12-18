# Add `multiple_of` to `click.IntRange`

Add an optional `multiple_of` keyword argument to `click.IntRange` so that a command can require its integer value to be divisible by a given number. Existing `IntRange` behaviour is unchanged when `multiple_of` is not given.

## Requirements

- `click.IntRange` accepts a `multiple_of` keyword argument. It defaults to unset, in which case no divisibility check is performed.
- **Validation of the argument:** When `multiple_of` is set, it must be a positive `int`. Constructing `IntRange` with `multiple_of` as `0`, a negative integer (e.g. `-3`), a `bool` (e.g. `True`), or a non-int (e.g. `2.5`) raises `ValueError`. A positive int such as `3` is accepted.
- **Accepting values:** When `multiple_of` is set (e.g. `click.IntRange(multiple_of=4)` used as an option type), a converted value divisible by `multiple_of` is accepted and passed to the command as an `int` (e.g. `8` for `multiple_of=4`). The command exits with code 0.
- **Rejecting values:** A value not divisible by `multiple_of` is rejected as a usage error (`BadParameter`). The command exits with code 2 and the command body does not run.
- **Interaction with clamping:** The divisibility check is applied before clamping. With `clamp=True` (e.g. `click.IntRange(min, max, clamp=True, multiple_of=4)`), a non-multiple is still rejected with exit code 2 and the body does not run, even if it is outside the `min`/`max` range. A multiple that lies above `max` is clamped to `max` and succeeds with exit code 0.
- **Info dict:** `IntRange.to_info_dict()` includes a `multiple_of` key with the configured value only when `multiple_of` is set (e.g. `4` for `multiple_of=4`). When `multiple_of` is not set, the key is absent.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
