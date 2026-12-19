FEATURE: Key-count checks for objects and records: `minKeys`, `maxKeys` and `keyCount`. They take options for symbol keys, a named subset of keys, and ignoring `undefined` values. There are also "one of these keys" helpers.

INTERFACE:
- Checks usable on any object or record schema, in both classic and mini: `z.minKeys(n, params?)`, `z.maxKeys(n, params?)`, `z.keyCount(n, params?)`.
- Check options: `{ symbols?: boolean, among?: PropertyKey[], defined?: boolean }`.
- Check helpers, in both classic and mini: `z.atLeastOneOf(keys)`, `z.exactlyOneOf(keys)`, `z.atMostOneOf(keys)`.
- Classic `ZodObject` methods: `.minKeys()`, `.maxKeys()`, `.keyCount()`, `.nonempty()`, `.atLeastOneOf(keys)`, `.exactlyOneOf(keys)`, `.atMostOneOf(keys)`.
- Classic `ZodRecord` methods: `.minKeys()`, `.maxKeys()`, `.keyCount()`, `.nonempty()`.

FILES:
- `packages/zod/src/v4/core/checks.ts`
- `packages/zod/src/v4/core/api.ts`
- `packages/zod/src/v4/core/util.ts`
- `packages/zod/src/v4/core/compile.ts`
- `packages/zod/src/v4/core/errors.ts`
- `packages/zod/src/v4/core/json-schema-processors.ts`
- `packages/zod/src/v4/classic/checks.ts`
- `packages/zod/src/v4/classic/schemas.ts`
- `packages/zod/src/v4/mini/checks.ts`
- `packages/zod/src/v4/locales/en.ts`
- 30 other locale files (`ca`, `de`, `it`, `nl`, `pl`, `ja`, and others) with an `object` key unit.

SUMMARY:
- **Behaviour:**
  - The checks count own enumerable string keys on the parsed output, so defaults and stripping apply first. Arrays, maps, sets, dates and primitives are skipped.
  - Failures raise `too_small` or `too_big` with `origin: "object"`. `keyCount` sets `exact: true`.
  - Bounds must be non-negative integers, otherwise `RangeError`. `among` must be an array of strings and symbols, otherwise `TypeError`. `among` is copied when the check is built, and duplicates count once.
  - Inherited keys never count.
- **Options:** `symbols` adds symbol keys. `among` restricts the count to the named keys. `defined` skips keys whose value is `undefined`. The one-of helpers use `among` with `defined`.
- **Compile and JSON Schema:** `z.compile` uses the same counting function as the runtime check. `toJSONSchema` emits `minProperties` and `maxProperties`, and emits `anyOf`/`oneOf`/`not`/`required` clauses for `among` groups. On the input side it drops bounds that defaults or stripping could invalidate.
- **Test fix:** the first run failed `locales/parity.test.ts` because I had added `object` to the `Sizable` table in `en.ts`, which every locale must then translate. I moved the English wording into a separate `KeyCountable` entry in `en.ts`; the other locales fall back to the plain "to be" wording. The 30 locale files with an `object` entry are an optional extra.
- **Result:** the full suite then passed (394 files, 5504 tests, no type errors). `measure_scope` reports 40 files, 405 lines and depth 3.