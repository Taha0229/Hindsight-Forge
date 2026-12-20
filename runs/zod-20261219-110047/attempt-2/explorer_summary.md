FEATURE: An inherited policy for undeclared object keys (`strict`, `strip` or `loose`) with an accumulating list of allowed keys. It can be set per schema subtree, per parse call, or globally.

INTERFACE:
- **Classic, on any schema:**
  - `.deepStrict(opts?)`, `.deepLoose(opts?)` and `.deepStrip(opts?)` set the policy for every object in that schema. `opts` is `{ allow: [...] }`.
  - `.allowKeys(keys, valueSchema?)` adds allowed keys without changing the policy.
  - `.unknownKeysPolicy()` reads back what a schema itself sets.
  - `.strip()` on an object now pins it to dropping undeclared keys, whatever it inherits.
- **Mini:** `z.deepStrict(s, opts?)`, `z.deepLoose`, `z.deepStrip`, `z.allowKeys(s, keys, valueSchema?)`, `z.strip(obj)` and `z.unknownKeysPolicy(s)`.
- **Parse options:** `schema.parse(data, { unknownKeys: "strict" | "strip" | "loose", allowedKeys: [...] })`, and the same on `safeParse`, `parseAsync`, `safeParseAsync`, `validate` and the core functions.
- **Global config:** `z.config({ unknownKeys, allowedKeys })`.
- **Allowed-key entries:** a name, a RegExp (tried with `.test`), a predicate `(key) => boolean`, or a `{ key, schema }` rule that validates the value.

FILES: packages/zod/src/v4/classic/schemas.ts, packages/zod/src/v4/mini/schemas.ts, packages/zod/src/v4/core/schemas.ts, packages/zod/src/v4/core/util.ts, packages/zod/src/v4/core/core.ts, packages/zod/src/v4/core/parse.ts, packages/zod/src/v4/core/compile.ts, packages/zod/src/v4/core/to-json-schema.ts, packages/zod/src/v4/core/json-schema-processors.ts

SUMMARY:
- **How it flows:** a schema that sets a policy lays it over the parse context that its own parse and its children's parses receive. The mode is replaced by the nearest layer; allowed-key lists from each layer are added together. An object with its own catchall, or one pinned with `.strip()`, keeps its own behaviour, though its descendants still follow the policy.
- **Edge cases handled:**
  - Bad modes or lists throw a `TypeError` on parse and on construction.
  - Global-flag regexes get `lastIndex` reset, so the same key matches on every parse.
  - `__proto__` is never copied, and is only reported if it is not allowed.
  - Rules validate values, including async ones, with paths reported.
  - The policy survives `pick`, `extend` and `partial`.
- **Compile and JSON Schema:** `z.compile` and the `zod/compile` global shim fall back to the runtime parser when a policy comes from a schema, the parse option or the config. JSON Schema output follows the policy: `additionalProperties` plus `patternProperties` for allowed keys. Predicates, and regexes with the `i`, `m` or `s` flags, go through the `unrepresentable` setting.
- **Verification:** the full suite passes (394 files, 5522 tests, no type errors). `measure_scope` reports 9 source files, 401 lines and depth 3. My scratch tests exercise the policy, allowed keys, rules, compile, JSON Schema and mini.
- **Known limitations:**
  - JSON Schema conversion caches by schema instance, so one instance shared under two different policies keeps the first policy it was reached under.
  - Where allowed-key rules overlap, JSON Schema applies every matching pattern, while parsing uses the first match.
  - Calling `.deepStrict()` etc. returns the same schema type, because the policy is applied at parse time.