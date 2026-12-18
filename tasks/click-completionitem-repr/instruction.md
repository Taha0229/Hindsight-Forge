# Add a `__repr__` to `CompletionItem`

Add a `__repr__` method to `click.shell_completion.CompletionItem` so that its instances have a readable, constructor-style representation. The repr lists the value first, then the non-default `type` and `help`, then any extra keyword metadata, each written as `name=repr(value)`.

## Requirements

- `repr(item)` returns a string of the form `ClassName(<repr of value>, type=<repr>, help=<repr>, key=<repr>, ...)`. Parts are comma-separated, with a comma and a single space between them, inside parentheses.
- The class name is that of the instance's actual class. A subclass named `MyItem` produces `MyItem(...)`, not `CompletionItem(...)`.
- The value always comes first, rendered with `repr()` and without a name. For example, `CompletionItem('a')`.
- After the value, the parts appear in this order: `type`, then `help`, then the extra keyword metadata.
- `type` is omitted when it equals the default `'plain'`. Any other type is shown as `type='file'`, for example.
- `help` is omitted only when it is `None`. An empty string is still shown, so `CompletionItem('a', help='')` includes `help=''`.
- Extra keyword arguments passed to the constructor are each shown as `name=repr(value)`, in the order they were passed.
- Expected examples:
  - `CompletionItem('a', type='file', help='x', k=1)` → `CompletionItem('a', type='file', help='x', k=1)`
  - `CompletionItem('a')` → `CompletionItem('a')`
  - `CompletionItem('a', help='')` → `CompletionItem('a', help='')`
  - `MyItem('b', z=1, y=2)` → `MyItem('b', z=1, y=2)`

Make your changes under `src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
