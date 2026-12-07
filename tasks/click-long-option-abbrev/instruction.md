# Add opt-in long-option abbreviation (`allow_abbrev`) to click

Add an `allow_abbrev` setting to click's `Context` that lets users abbreviate long options to an unambiguous prefix. It is off by default, so existing behaviour is unchanged. A command opts in through `context_settings`.

- `click.Context` accepts a new `allow_abbrev` keyword argument and exposes it as an `allow_abbrev` attribute.
  - A root context (no parent) defaults to `False`.
  - An explicit value is used as given, so `True` gives `True`.
  - A context created with a parent and no explicit `allow_abbrev` inherits the parent's value, so a child of a context with `True` has `True`.
- A command can enable it with `@click.command(context_settings={"allow_abbrev": True})`.
- When `allow_abbrev` is enabled, an unambiguous prefix of a long option (e.g. `--verb` for `--verbose`) is accepted. It is expanded to the full option and sets it as if the full name had been given. The command exits with code 0.
- When `allow_abbrev` is not set, or is explicitly `False`, prefixes of long options are rejected with the usual "no such option" usage error and exit code 2. The option is not set. This is the same as the current behaviour.
- When `allow_abbrev` is enabled and a prefix matches more than one distinct option (e.g. `--ver` with `--verbose` and `--version-info`), it is rejected as ambiguous with a usage error and exit code 2.
  - The error output mentions all candidate options.
  - The command body does not run.
- Aliases of the same option are not ambiguous with each other. A prefix that matches several names of a single option (e.g. `--verb` with `--verbose` and `--verbosity` declared on one option) is accepted and sets that option.
- An exact match always takes precedence over longer options it prefixes. With `--out` and `--output` both defined, passing `--out` sets only the `--out` option and leaves `--output` unset.

Make your changes under `src/`; changes elsewhere are not graded.
