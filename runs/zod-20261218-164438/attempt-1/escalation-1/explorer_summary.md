FEATURE: A parse-level `coerce` option makes primitive schemas coerce their input for that one parse, as if they were `z.coerce.*`. Unions prefer an option that already accepts the input over one that only accepts it after coercion.

INTERFACE:
- `schema.parse(data, { coerce: true })` works the same on `safeParse`, `parseAsync`, `safeParseAsync` and the core `parse` functions.
- `{ coerce: ["number", "date"] }` limits coercion to the listed kinds. The kinds are `"string" | "number" | "boolean" | "bigint" | "date"`, exported as the type `$ZodCoerceKind`.
- Without the option, nothing changes.

FILES:
- packages/zod/src/v4/core/schemas.ts
- packages/zod/src/v4/core/util.ts

SUMMARY:
- **Coercion rules:**
  - `ParseContext` has an optional `coerce` field, and `util.ctxCoerces(ctx, kind, value)` decides whether to coerce. The string, number, boolean, bigint and date schemas call it alongside their `def.coerce` check.
  - Formats such as `email` and `int` inherit this, and `z.coerce.*` schemas behave as before.
  - `true` coerces all five kinds. An array coerces only the listed kinds, so `[]` and `false` coerce nothing.
  - `null`, `undefined` and values that already have the target type pass through untouched. An existing `Date` keeps its identity, and `NaN` still fails.
  - Nothing is coerced when encoding.
  - Coercion that gives an unusable value, such as `"abc"` to a number, still fails with the normal `invalid_type` issue.
- **Unions (new):**
  - Without this, `z.union([z.string(), z.number()])` would turn `5` into `"5"` under `coerce: true`, because the string option comes first and coerces.
  - `$ZodUnion` and `$ZodXor` (through a shared `exactFirst` wrapper) first try their options without coercion. If that settles the result, it is returned.
  - Otherwise the union is parsed again with coercion on. For example, `"x"` against `union([number, boolean])` becomes `true`.
  - For `xor`, several exact matches are a final failure, so coercion can't turn that into a pass. A union where no option matches the input as-is can still succeed through coercion.
  - Discriminated unions get this for free through their union fallback, and it works in async parsing and in nested unions.
  - Two new helpers in `util.ts` support this: `ctxCanCoerce` and `ctxWithoutCoerce`.
  - `ctxWithoutCoerce` strips the symbol-keyed memoizer cache from the trial context. Otherwise results cached by the non-coercing trial would leak into the coercing parse for recursive or cyclic schemas.
- **Other paths:** `z.compile` schemas fall back to the runtime on invalid input, so the option works there too.

I checked unions, nested unions, `xor`, discriminated-union fallback, async parsing and cyclic data in a scratch test, then deleted it. The full suite passes: 392 files, 5482 tests.