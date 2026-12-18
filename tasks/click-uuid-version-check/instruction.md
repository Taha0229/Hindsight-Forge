# Add version validation to `UUIDParameterType`

Extend `click.types.UUIDParameterType` so it can optionally require a specific UUID version. When a version is given, only UUIDs of that version are accepted. Behaviour without a version stays unchanged.

- `UUIDParameterType` accepts an optional `version` argument, e.g. `UUIDParameterType(version=4)`. The default is no version, which means no version restriction.
- Constructing the type with a `version` outside the range 1 to 8 inclusive raises `ValueError`. For example, 0 and 9 raise `ValueError`, while 1 and 8 construct without error.
- When used as `type=` on a click argument or option with a version set, a UUID string of that version is accepted. The command receives a `uuid.UUID` whose `version` equals the configured version, and the exit code is 0.
- When a version is set and the string is a valid UUID of a different version (e.g. a version 1 UUID with `version=4`), the value is rejected as a usage error: a `click.BadParameter`, which gives exit code 2 when run via the CLI.
- The version check also applies when the value passed to `convert` is already a `uuid.UUID` object. With `UUIDParameterType(version=4).convert(value, None, None)`, a version 4 `uuid.UUID` is returned as an equal UUID, and a version 1 `uuid.UUID` raises `click.BadParameter`.
- The `repr` of the type is exactly `'UUID'` when no version is set. When a version is set, the repr starts with `'UUID'` and contains the version number (e.g. for version 4 it contains `'4'`).

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
