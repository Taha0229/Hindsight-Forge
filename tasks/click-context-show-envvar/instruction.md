# Add a context-level `show_envvar` setting

Add a `show_envvar` setting to `click.Context` so that a command (or group) can turn on display of environment variables for all of its options at once, instead of setting `show_envvar=True` on each option. An option's own `show_envvar` setting, when given, takes precedence over the context.

- `click.Context` accepts a `show_envvar` keyword argument and exposes it as a readable `ctx.show_envvar` attribute.
- At a root context with no setting, `ctx.show_envvar` is falsy.
- A child context inherits `show_envvar` from its parent context. A child created with an explicit `show_envvar=False` is `False`, even if the parent is `True`. A root context created with `show_envvar=True` reports `True`.
- `show_envvar` can be set through `context_settings`, e.g. `@click.command(context_settings={"show_envvar": True})` or `@click.group(context_settings={"show_envvar": True})`.
- Option help shows the option's environment variable (the `envvar` name) when the option did not set `show_envvar` itself and the context's `show_envvar` is true. With such a command, `--help` exits with code 0 and the help output contains the env var name.
- An option with an explicit `show_envvar=False` does not show its env var in help, even when the context enables `show_envvar`. An option that leaves `show_envvar` unset follows the context.
- A subcommand's context inherits `show_envvar` from its parent group's context, so `group sub --help` shows the env vars of the subcommand's options when the group enables it.
- Error messages for invalid option values include the option's environment variable when the context enables `show_envvar`. For example, an `type=int` option with an `envvar` given an invalid value exits with code 2, and the error output mentions the env var name.
- Existing behaviour is unchanged when neither the option nor the context enables `show_envvar`, and an option that explicitly sets `show_envvar=True` continues to show its env var.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
