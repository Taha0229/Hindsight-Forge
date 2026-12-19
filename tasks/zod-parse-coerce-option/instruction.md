# Add per-parse `coerce` option to parsing

Add a `coerce` option to the parse params accepted by `schema.parse`, `safeParse`, and their async variants. It enables coercion for the primitive schemas `z.string()`, `z.number()`, `z.boolean()`, `z.bigint()` and `z.date()` for that parse only. Without the option, behaviour is unchanged.

- **Option shape:** `coerce` accepts `true`, `false`, or an array of kinds. The kinds are `"string"`, `"number"`, `"boolean"`, `"bigint"` and `"date"`. Example calls: `schema.parse(data, { coerce: true })` and `schema.safeParse(data, { coerce: ["number"] })`.
- **`coerce: true`:** all five kinds coerce their input. For example:
  - `z.number()` parses the numeric string `"5"` to the number `5`.
  - `z.string()` parses a number to its string form. It also converts non-number inputs, such as booleans, to their string form.
  - `z.boolean()` parses a non-empty string to `true`.
  - `z.bigint()` parses a numeric string to a bigint.
  - `z.date()` parses an ISO date string to a `Date`.
  - Without the option, these inputs fail.
- **Array form:** only the listed kinds coerce. With `coerce: ["number"]`, `z.number()` accepts a numeric string, while `z.string()` given a number and `z.boolean()` given a string still fail.
- **Nothing coerced:** `coerce: []` and `coerce: false` coerce nothing. `z.number()` given a numeric string fails.
- **Values left untouched:** `null`, `undefined`, `NaN`, and values already of the target type are not coerced.
  - `z.number()` given `null` fails (it is not turned into `0`).
  - `z.number()` given `NaN` fails.
  - `z.date()` given an existing `Date` returns that same `Date` object.
- **Unusable results:** if coercion produces a value the schema cannot accept, parsing fails with an `invalid_type` issue. For example, `z.number()` given `"abc"` with `coerce: true`.
- **Unions:** an option that accepts the input as is takes precedence over one that accepts it only after coercion.
  - If no option accepts the input as is, the union is parsed again with coercion enabled.
  - When several options could accept the input only after coercion, the first listed matching option determines the result.
  - With `coerce: true`, `z.union([z.string(), z.number()])` given the number `5` returns the number `5`, not `"5"`. This also holds when that union is nested inside another union.
  - `z.union([z.number(), z.boolean()])` given `"x"` returns `true`, because no option accepts it as is and the coercion fallback applies.
- **Exclusive unions (`z.xor`):** these use the same coercion fallback.
  - `z.xor([z.number(), z.boolean()])` given `"x"` with `coerce: true` returns `true`, because only the boolean option matches after coercion.
  - If several options match the input exactly, it remains a failure. `z.xor([z.string(), z.string()])` given `"a"` still fails.
- **Async parsing:** `safeParseAsync` with `coerce: true` uses the same coercion fallback for unions. `z.union([z.number(), z.boolean()])` given `"x"` succeeds.

Make your changes under `packages/zod/src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
