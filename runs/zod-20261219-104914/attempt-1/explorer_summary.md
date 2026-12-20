FEATURE: Opt-in `unit` for string length checks, so `min`, `max` and `length` can count UTF-8 bytes, grapheme clusters or UTF-16 code units instead of code points. Convenience methods and checks are added for bytes and graphemes.

INTERFACE:
- Option: `z.string().min(n, { unit })`, `.max(n, { unit })` and `.length(n, { unit })`, with `unit: "codepoint" | "utf16" | "grapheme" | "byte"`. This also works on `z.minLength`, `z.maxLength` and `z.length` in classic and mini.
- Classic `ZodString` methods: `.minBytes(n)`, `.maxBytes(n)`, `.bytes(n)`, `.minGraphemes(n)`, `.maxGraphemes(n)`, `.graphemes(n)`.
- Check factories in classic and mini: `z.minBytes`, `z.maxBytes`, `z.bytes`, `z.minGraphemes`, `z.maxGraphemes`, `z.graphemes`.

FILES: packages/zod/src/v4/core/util.ts, core/checks.ts, core/api.ts, core/errors.ts, core/compile.ts, core/json-schema-processors.ts, classic/checks.ts, classic/schemas.ts, mini/checks.ts, and the locale files under packages/zod/src/v4/locales/ (all those that size strings via `getSizing`, including en.ts).

SUMMARY: The three length checks measure strings in the chosen unit. Bytes are UTF-8, and a lone surrogate counts as 3 bytes. Graphemes use `Intl.Segmenter` and fall back to code points where it is missing. An invalid `unit` throws when the check is built, and arrays ignore `unit`. Issues carry a `unit` field only when a unit was set on a string check, and the English message then says "bytes", "graphemes" or "UTF-16 code units". The other locales reuse their own "file" size word for byte checks and keep their usual word for the other units.

The compiled parser (`z.compile`) measures through `measureLength` when a unit is set. JSON Schema output only gets code-point bounds that are implied by the check:
- `maxBytes(4)` emits `maxLength: 4`.
- `minBytes(5)` emits `minLength: 2`.
- `maxGraphemes` emits no `maxLength`.

Because of this, `.minLength` and `.maxLength` on such a schema return `null`.

I checked it with a scratch test (not part of the repo): bytes, graphemes, UTF-16, compiled vs interpreted, JSON Schema and mini all behave as above. The full suite passes (394 files, 5494 tests, no type errors), and `measure_scope` reports 503 changed lines across 68 files at depth 3.

I did not test any non-English locale message, and the 53 locale edits were mechanical.