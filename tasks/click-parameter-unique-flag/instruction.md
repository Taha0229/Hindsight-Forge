# Add a `unique` option to multi-value parameters

Add a `unique` keyword argument to click parameters, accepted by `click.option` / `click.Option` and `click.argument` / `click.Argument`. When `unique=True`, duplicate values are removed from the value the command receives for a multi-value parameter, and the first occurrence of each value is kept.

## Requirements

- **Parameter:** `unique` is a boolean keyword argument on options and arguments. It defaults to `False`, and when it is `False` behaviour is unchanged.
- **Options with `multiple=True`:** with `unique=True`, repeated values are dropped.
  - The callback receives a tuple that keeps the first occurrence of each value in its original order.
  - For example, `click.option('-t', multiple=True, type=int, unique=True)` invoked with `-t 1 -t 2 -t 1` yields `(1, 2)` and exits with code 0.
- **Comparison after type conversion:** duplicates are detected on the converted values, not the raw strings.
  - With `type=int`, values `'2'` and `'02'` convert to the same result and count as duplicates, so only the first is kept.
- **Arguments with `nargs=-1`:** `unique=True` also works here.
  - For example, `click.argument('files', nargs=-1, unique=True)` removes repeated values, keeps first-occurrence order, and passes a tuple to the command.
- **Options with `nargs>1` and `multiple=True`:** each value is a tuple, and whole tuples are compared.
  - With `click.option('-p', nargs=2, multiple=True, type=int, unique=True)`, only identical pairs are removed.
  - Pairs that share one element but differ in the other are both kept, in first-occurrence order.
- **Validation at construction:** creating a parameter with `unique=True` that is neither `multiple=True` nor `nargs=-1` raises `TypeError`.
  - `click.Option(['-t'], unique=True)` raises `TypeError`.
  - `click.Argument(['x'], unique=True)` raises `TypeError`.
  - `click.Option(['-t'], multiple=True, unique=True)` is valid and does not raise.

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
