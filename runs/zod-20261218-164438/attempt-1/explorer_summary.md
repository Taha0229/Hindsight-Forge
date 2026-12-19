FEATURE: A parse-level `coerce` option that makes primitive schemas coerce their input for that one parse, as if they were `z.coerce.*`.

INTERFACE: `schema.parse(data, { coerce: true })` and the same option on `safeParse`, `parseAsync`, `safeParseAsync` and the core `parse` functions. It is also accepted as `{ coerce: ["number", "date"] }` to limit coercion to some kinds. The kinds are `"string" | "number" | "boolean" | "bigint" | "date"`, exported as the type `$ZodCoerceKind`.

FILES:
- packages/zod/src/v4/core/schemas.ts
- packages/zod/src/v4/core/util.ts

SUMMARY: `ParseContext` gains an optional `coerce` field. The new helper `util.ctxCoerces(ctx, kind, value)` decides whether to coerce, and the string, number, boolean, bigint and date schemas call it alongside their existing `def.coerce` check. String and number formats such as `email` and `int` inherit this, and a schema built with `z.coerce.*` behaves as before.

- **Kinds:** `true` coerces all five kinds. An array coerces only the listed kinds, so `[]` and `false` coerce nothing.
- **Skipped values:** `null`, `undefined` and values that already have the target type pass through untouched. That includes an existing `Date`, which keeps its identity, and `NaN`, which still fails.
- **Direction:** nothing is coerced when encoding.
- **Failures:** coercion that produces an unusable value, such as `"abc"` to a number, still fails with the normal `invalid_type` issue.
- **Other paths:** nested schemas and async parsing behave the same way. `z.compile` schemas fall back to the runtime on invalid input, so the option works there too.

I checked these cases in a scratch test that I didn't keep, and the full suite passes.