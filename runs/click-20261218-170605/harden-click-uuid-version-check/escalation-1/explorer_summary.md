FEATURE: `UUIDParameterType` now takes an optional `version` argument, so a parameter can accept only UUIDs of one version or of a set of versions. The version restriction also appears in the type's `repr` and in `to_info_dict()`.

INTERFACE: `click.types.UUIDParameterType(version=4)` or `click.types.UUIDParameterType(version=(1, 4))`, used as `type=` on an option or argument. `version` can be an int or any collection of ints. `click.UUID` is unchanged and accepts any version.

FILES: src/click/types.py

SUMMARY:
- **Version check:** With `version` set, the converter parses the value as before. It then fails with a normal `BadParameter` if the UUID's version isn't allowed. The check also applies to values that are already `uuid.UUID` objects.
- **Error messages:** One version gives "'…' is not a version 4 UUID." Several versions are listed in sorted order: "version 1 or 4 UUID", "version 1, 3 or 4 UUID".
- **Validation at construction:** Duplicates are removed and the versions are stored sorted as `self.versions`, a tuple or `None`. `ValueError` is raised at construction for an empty collection, any version outside 1–8, a bool, or a non-int such as `"4"` or `4.0`.
- **`repr`:** It is `UUID` with no version, `UUID(version=4)` with one version, and `UUID(version=(1, 4))` with several.
- **`to_info_dict()`:** It adds a `versions` list (for example `[1, 4]`) only when a version is set, so the output for plain `click.UUID` is unchanged. This uses a new `UUIDInfoDict` TypedDict.
- **Attribute change:** The earlier single `version` attribute is replaced by `versions`. Nothing in the repo reads it.
- **Tests:** The full suite passes (2442 passed). I wrote a scratch test, `tests/test_scratch_uuid.py`, covering multi-version acceptance, the error messages, `repr`, the info dict and the constructor errors. It isn't part of the repository's tests, and I haven't deleted it.