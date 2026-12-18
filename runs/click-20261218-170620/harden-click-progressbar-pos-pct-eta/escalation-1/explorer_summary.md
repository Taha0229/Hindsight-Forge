FEATURE: Progress bar templates can now use `%(pos)s`, `%(pct)s`, `%(eta)s` and `%(item)s`. These place the position, percentage, ETA and current-item text separately. `pct` and `eta` respect `show_percent=False` and `show_eta=False`.

INTERFACE: `click.progressbar(length=10, bar_template="%(label)s [%(bar)s] %(pos)s %(pct)s %(eta)s %(item)s", item_show_func=...)`. The default template is unchanged and still uses `label`, `bar` and `info`.

FILES: src/click/_termui_impl.py, src/click/termui.py

SUMMARY: `ProgressBar.format_progress_line` now passes four extra keys to the template.
- **`pos`:** the position, such as `3/10`, or just `3` when the length is unknown. It is always filled in, whatever `show_pos` is set to.
- **`pct`:** the percentage, such as `50%`. It is empty when the length is unknown or `show_percent=False`.
- **`eta`:** empty when the ETA isn't known yet, when the bar has finished, or when `show_eta=False`. Otherwise it is the formatted ETA.
- **`item`:** the string `item_show_func` returns for the current item. It is empty when there is no function or the function returns `None`. The function is still called only once per render.

The `info` string is built exactly as before. Existing templates are unaffected, because the extra keys only matter if a template names them. I updated the `bar_template` docs in `termui.py` to cover all four keys and the empty-value rules.

I checked this with a temporary test, which I've since deleted. It covered a fresh bar, a mid-way bar with the ETA known and an item set, a finished bar, and `show_eta=False` with `show_percent=False`. All of those passed. I only re-ran `tests/test_termui.py` after the final change, not the full suite. That file passed.