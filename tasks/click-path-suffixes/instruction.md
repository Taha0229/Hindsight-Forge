# Add `suffixes` option to `click.Path`

Add a `suffixes` parameter to `click.Path` that restricts accepted paths to those whose file name ends with one of the given suffixes. Validation happens during conversion and failures are reported as usage errors. Behaviour is specified below.

- **Interface**: `click.Path(..., suffixes=...)` accepts either a single string (e.g. `".txt"`) or a sequence of strings (e.g. `[".tar.gz", ".txt"]`). The default is no suffix restriction, and existing behaviour is unchanged when `suffixes` is not set.
- **Matching**:
  - A path is accepted if its file name ends with any of the given suffixes. The comparison is case-insensitive, so `.TXT` matches the suffix `.txt`.
  - Multi-part suffixes such as `.tar.gz` are supported. A name ending in `.tar.gz` matches `[".tar.gz", ".txt"]`, but a name ending only in `.gz` does not.
  - A non-matching path fails with a usage error (exit code 2 under `CliRunner`). The error message contains the phrase `must end with`, along with the suffix requirement.
  - An accepted value is passed through unchanged, with its original case and form.
- **Name must be more than the suffix**: a file name consisting only of a suffix, with nothing before it, is rejected. For example, `.txt` and `dir/.txt` are rejected with `suffixes=".txt"`, while `x.txt` is accepted.
- **Order of checks**:
  - The suffix check runs before the existence, file/directory and other checks.
  - A non-existent path with the wrong suffix fails with the suffix error (message contains `must end with`).
  - With `exists=True`, a non-existent path with a matching suffix fails on existence, and its message does not contain `must end with`.
  - When `allow_dash=True`, a `-` value is accepted and is not suffix-checked.
- **Validation at construction**: `click.Path(...)` raises `ValueError` if `suffixes` is an empty sequence, if any suffix does not start with `.`, or if any suffix is just `.`. Valid suffixes construct without error. For example, `suffixes=[]`, `suffixes="txt"` and `suffixes="."` each raise `ValueError`.
- **`to_info_dict()`**:
  - When `suffixes` is set, the info dict includes a `"suffixes"` key holding a list of the lowercased suffixes. For example, `suffixes=[".TXT", ".md"]` gives `[".txt", ".md"]`.
  - When `suffixes` is not set, the key is absent.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
