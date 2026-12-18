# Add `prefix_match` option to `click.Choice`

Add an opt-in `prefix_match` keyword argument to `click.Choice` so that a user may supply an unambiguous prefix of a choice instead of the full value. The default is `False`, which keeps current behaviour: only exact matches (after normalization) are accepted and prefixes are rejected.

- `click.Choice` accepts a new keyword argument `prefix_match`, a boolean defaulting to `False`. Example: `click.Choice(["start", "stop"], prefix_match=True)`.
- With `prefix_match=True`, a value that is a prefix of exactly one choice converts to that full original choice. When used as `type=` on a `click.option`, the command exits with code 0 and the callback receives the full choice.
- With `prefix_match=True`, a value that is a prefix of more than one choice is rejected as ambiguous with a `BadParameter` usage error (exit code 2 when run through a command). The error message mentions the matching choices, e.g. both `start` and `stop`.
- An exact match always takes precedence. If a value equals a choice that is also a prefix of other choices, `convert` returns that exact choice without raising an ambiguity error.
- Prefix matching uses the same normalization as exact matching. With `case_sensitive=False`, a prefix in a different case matches, and the returned value is the choice in its original casing, not the casing the user typed.
- An empty string is never prefix-matched. `convert('', None, None)` raises `BadParameter` even when `prefix_match=True`.
- When `prefix_match` is `False`, prefixes are rejected as invalid choices, as they are today.
- A rejected invalid choice (including a value that matches no choice when `prefix_match=True`) raises `BadParameter` and, when run through a command, exits with code 2 (usage error).
- `Choice.to_info_dict()` includes a `prefix_match` key only when it is enabled (`True`). When it is `False`, the key is absent.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
