# Add key-count checks to records and objects

Add methods for constraining how many keys a record has, and for requiring exactly one of a set of keys on an object. The checks should integrate with Zod's existing check system and JSON Schema generation.

- **`minKeys(n, params?)` on records**, e.g. `z.record(z.string(), z.number()).minKeys(n)`:
  - A value with at least `n` own string keys passes.
  - A value with fewer keys fails with one issue: code `too_small`, origin `object`, `minimum` equal to `n`.

- **`maxKeys(n, params?)` on records**:
  - A value with at most `n` own string keys passes.
  - A value with more keys fails with a `too_big` issue whose origin is `object` and whose `maximum` is `n`.

- **`keyCount(n, params?)` on records**, requiring exactly `n` keys:
  - A value with exactly `n` keys passes.
  - More keys fails with `too_big`, origin `object`, `maximum` equal to `n`, and `exact: true`.
  - Fewer keys fails with `too_small`, origin `object`, `minimum` equal to `n`, and `exact: true`.

- **`exactlyOneOf(keys)` on objects**, e.g. `z.object({...}).exactlyOneOf(["a", "b"])`:
  - It requires exactly one of the named keys to hold a value other than `undefined`.
  - A key that is present but set to `undefined` does not count as defined.
  - Exactly one named key defined passes, including when another named key is present but `undefined`.
  - No named key defined fails with `too_small`.
  - More than one named key defined fails with `too_big`.

- **Bound validation**, applied when the check is built (not when parsing), for `minKeys`, `maxKeys` and `keyCount`:
  - A bound that is negative throws a `RangeError`.
  - A bound that is fractional throws a `RangeError`.
  - Bounds must be non-negative integers.
  - If the `among` option contains an entry that is neither a string nor a symbol, a `TypeError` is thrown.
  - A valid bound, with or without a valid `among`, builds without throwing.

- **JSON Schema**: `z.toJSONSchema` emits `minProperties` and `maxProperties` for key-count checks. For example, `z.record(z.string(), z.number()).minKeys(1).maxKeys(3)` produces `minProperties: 1` and `maxProperties: 3`.

Make your changes under `packages/zod/src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
