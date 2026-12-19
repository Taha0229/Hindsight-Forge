# Add deep unknown-key policies, allowed keys and parse/config controls

Add a way to control how object schemas treat undeclared keys across a whole schema tree. Policies are set with `deepStrict`, `deepLoose` and `deepStrip` and can be refined with `allowKeys`. They can also be set per parse call through parse options, or globally through `z.config`. The policy is reflected in `unknownKeysPolicy()` and in JSON Schema output, and the same functionality is available in `zod/mini`.

## Requirements

- **`schema.deepStrict()`**
  - Every object in the schema, root and nested alike, reports undeclared keys as `unrecognized_keys` issues.
  - Input containing only declared keys still succeeds.
  - On failure, every issue has code `unrecognized_keys`. The issue paths are those of the root object and the nested object where the keys were found.
  - Each `unrecognized_keys` issue carries a `keys` field listing exactly the offending undeclared keys, leaving out allowed ones.

- **`schema.deepLoose()`**
  - Every object in the schema, nested ones included, copies undeclared keys through to the output.
  - Declared keys are unchanged.
  - `unknownKeysPolicy()` on a `deepLoose` schema reports `mode` as `'loose'`.

- **`schema.deepStrip()`**
  - Objects drop undeclared keys.
  - The nearest policy wins for a subtree. A child marked `deepStrip` inside a `deepStrict` parent drops its own undeclared keys and the parse succeeds there. An undeclared key on the strict parent itself still fails, and objects outside the `deepStrip` subtree stay strict.

- **`object.strip()`**
  - Pins that object to dropping undeclared keys, even under an inherited `deepStrict`.
  - An identical child that is not pinned still fails under `deepStrict`.
  - The strict parent still reports its own undeclared keys.

- **`schema.allowKeys([...])` and `schema.deepStrict({ allow })`**
  - Entries can be exact key names, regular expressions, or predicate functions.
  - Undeclared keys matching an entry pass through unchanged, are kept in the output, and cause no error.
  - Undeclared keys matching no entry still fail under a strict policy.
  - A regex with the `g` flag must match identically on every parse. Two consecutive parses give the same result keys.

- **Allowed-key rules with value validation**
  - Forms: `schema.allowKeys([{ key, schema }])` and `schema.allowKeys(keys, valueSchema)`.
  - The value of an allowed key is validated with the given schema.
  - A valid value is accepted and kept.
  - An invalid value fails with an `invalid_type` issue whose path is that key.
  - The schema's output, including any transformation, is what appears in the result.

- **Parse options `unknownKeys` and `allowedKeys`**
  - Usage: `schema.safeParse(data, { unknownKeys, allowedKeys })` and `schema.parse(data, { unknownKeys })`.
  - They set the policy for that single parse call on a plain object schema.
  - `unknownKeys: 'strict'` makes an undeclared key fail with `unrecognized_keys`, and `parse` throws.
  - `unknownKeys: 'loose'` keeps the undeclared key in the output.
  - `'strict'` together with `allowedKeys` naming the key makes the parse succeed.

- **Validation of parse options**
  - An unrecognized `unknownKeys` mode string throws a `TypeError`.
  - An `allowedKeys` value that is not an array, or that contains an invalid entry, throws a `TypeError`.
  - These errors are thrown out of `safeParse` itself rather than returned as a failed result.

- **`z.config({ unknownKeys, allowedKeys })`**
  - Sets a global default policy and allowed keys for objects that inherit no other policy.
  - With `unknownKeys: 'strict'`, an undeclared key fails the parse. Adding `allowedKeys` naming the key makes it succeed.
  - With `unknownKeys: 'loose'`, the undeclared key is kept in the output.
  - Successive `z.config` calls merge: setting only `allowedKeys` leaves a previously set `unknownKeys` in effect.
  - Passing `undefined` for `unknownKeys` or `allowedKeys` clears that global setting and restores the default stripping behaviour.

- **`schema.unknownKeysPolicy()`**
  - Reports only what the schema itself sets, in an object with the fields `mode`, `allowed`, `stripped` and `catchall`.
  - For a `deepStrict` schema with allow `['x']`: `mode` is `'strict'`, `allowed` lists `'x'`, and `stripped` is `false`.
  - A `strictObject` reports `catchall` as `'strict'`.
  - A `looseObject` reports `catchall` as `'loose'`.
  - An object pinned with `.strip()` reports `stripped: true`.

- **JSON Schema output (`z.toJSONSchema`)**
  - A `deepStrict` schema produces `additionalProperties: false`.
  - Allowed keys appear under `patternProperties`. An exact name becomes an anchored pattern, and a regex uses its source as the key.
  - A `deepLoose` object produces an empty-schema `additionalProperties`.

- **`zod/mini`**
  - Standalone functions provide the same behaviour as the methods above: `z.deepStrict(s, opts)`, `z.deepLoose(s)`, `z.strip(obj)`, `z.allowKeys(...)` and `z.unknownKeysPolicy(s)`.
  - The standalone `z.allowKeys` takes the schema as its first argument and the list of allowed entries as its second, and returns the new schema.
  - A mini schema wrapped in `deepStrict` reports nested undeclared keys and lets allowed keys through. `unknownKeysPolicy` on it reads back `mode: 'strict'`.
  - `deepLoose` keeps undeclared keys.
  - An object pinned with `strip` drops undeclared keys under `deepStrict`.

Make your changes under `packages/zod/src/`; changes elsewhere are not graded. The repository's existing tests must still pass.
