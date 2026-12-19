import { expect, test } from "vitest";
import * as z from "zod/v4";
import * as zm from "zod/mini";

const paths = (r: any) => r.error.issues.map((i: any) => i.path.join(".")).sort();
const codes = (r: any) => r.error.issues.map((i: any) => i.code);

test("deepStrict reports undeclared keys at root and nested level", () => {
  const s: any = z.object({ a: z.object({ b: z.string() }) }).deepStrict();
  const r = s.safeParse({ a: { b: "x", c: 1 }, d: 2 });
  expect(r.success).toBe(false);
  expect(codes(r)).toEqual(["unrecognized_keys", "unrecognized_keys"]);
  expect(paths(r)).toEqual(["", "a"]);
  expect(s.safeParse({ a: { b: "x" } }).success).toBe(true);
});

test("deepStrict reaches deeply nested objects and array elements", () => {
  const deep: any = z.object({ a: z.object({ b: z.object({ c: z.string() }) }) }).deepStrict();
  const r1 = deep.safeParse({ a: { b: { c: "x", e: 1 } } });
  expect(r1.success).toBe(false);
  expect(codes(r1)).toEqual(["unrecognized_keys"]);
  expect(paths(r1)).toEqual(["a.b"]);
  expect(deep.safeParse({ a: { b: { c: "x" } } }).success).toBe(true);

  const arr: any = z.object({ list: z.array(z.object({ n: z.number() })) }).deepStrict();
  const r2 = arr.safeParse({ list: [{ n: 1 }, { n: 2, extra: 1 }] });
  expect(r2.success).toBe(false);
  expect(codes(r2)).toEqual(["unrecognized_keys"]);
  expect(r2.error.issues[0].path).toEqual(["list", 1]);
  expect(arr.safeParse({ list: [{ n: 1 }, { n: 2 }] }).success).toBe(true);

  const flat: any = z.object({ a: z.string() }).deepStrict();
  const r3 = flat.safeParse({ a: "1", zzz: true });
  expect(r3.success).toBe(false);
  expect(codes(r3)).toEqual(["unrecognized_keys"]);
  expect(r3.error.issues[0].path).toEqual([]);
});

test("deepLoose copies undeclared keys on every object", () => {
  const s: any = z.object({ a: z.object({ b: z.string() }) }).deepLoose();
  const r = s.safeParse({ a: { b: "x", c: 1 }, d: 2 });
  expect(r.success).toBe(true);
  expect(r.data).toEqual({ a: { b: "x", c: 1 }, d: 2 });

  const r2 = s.safeParse({ a: { b: "y" } });
  expect(r2.success).toBe(true);
  expect(r2.data).toEqual({ a: { b: "y" } });

  const deep: any = z.object({ a: z.object({ b: z.object({ c: z.number() }) }) }).deepLoose();
  const r3 = deep.safeParse({ a: { b: { c: 1, extra: "e" }, mid: true }, top: null });
  expect(r3.success).toBe(true);
  expect(r3.data).toEqual({ a: { b: { c: 1, extra: "e" }, mid: true }, top: null });

  const arr: any = z.object({ list: z.array(z.object({ n: z.number() })) }).deepLoose();
  const r4 = arr.safeParse({ list: [{ n: 1, k: "v" }] });
  expect(r4.success).toBe(true);
  expect(r4.data).toEqual({ list: [{ n: 1, k: "v" }] });
});

test("deepStrip nearest policy wins inside deepStrict", () => {
  const s: any = z.object({ a: z.object({ b: z.string() }).deepStrip() }).deepStrict();
  const r1 = s.safeParse({ a: { b: "x", c: 1 } });
  expect(r1.success).toBe(true);
  expect(r1.data).toEqual({ a: { b: "x" } });
  expect(s.safeParse({ a: { b: "x" }, d: 1 }).success).toBe(false);
  const r3 = s.safeParse({ a: { b: "x", q: 2 }, d: 1 });
  expect(r3.success).toBe(false);
  expect(paths(r3)).toEqual([""]);

  const outside: any = z
    .object({ a: z.object({ b: z.string() }).deepStrip(), c: z.object({ d: z.string() }) })
    .deepStrict();
  const r4 = outside.safeParse({ a: { b: "x", z: 1 }, c: { d: "y", e: 1 } });
  expect(r4.success).toBe(false);
  expect(paths(r4)).toEqual(["c"]);

  const alone: any = z.object({ a: z.string(), n: z.object({ k: z.number() }) }).deepStrip();
  const r5 = alone.safeParse({ a: "1", b: 2, n: { k: 1, j: 2 } });
  expect(r5.success).toBe(true);
  expect(r5.data).toEqual({ a: "1", n: { k: 1 } });
});

test("object.strip() pins an object under deepStrict", () => {
  const pinned = (z.object({ b: z.string() }) as any).strip();
  const free = z.object({ b: z.string() });
  const mk = (inner: any): any => z.object({ a: inner }).deepStrict();

  const r1 = mk(pinned).safeParse({ a: { b: "x", c: 1 } });
  expect(r1.success).toBe(true);
  expect(r1.data).toEqual({ a: { b: "x" } });

  // identical child that is not pinned still fails
  const r2 = mk(free).safeParse({ a: { b: "x", c: 1 } });
  expect(r2.success).toBe(false);
  expect(paths(r2)).toEqual(["a"]);

  // the strict parent still reports its own keys
  const r3 = mk(pinned).safeParse({ a: { b: "x" }, d: 1 });
  expect(r3.success).toBe(false);
  expect(paths(r3)).toEqual([""]);

  const r4 = mk(pinned).safeParse({ a: { b: "y", k: 1, l: 2 } });
  expect(r4.success).toBe(true);
  expect(r4.data).toEqual({ a: { b: "y" } });
});

test("allowKeys with names, regexes and predicates", () => {
  const s: any = z
    .object({ a: z.string() })
    .deepStrict()
    .allowKeys(["x", /^y_/g, (k: string) => k.startsWith("z_")]);
  const input = { a: "1", x: 1, y_1: 2, y_2: 3, z_1: 4 };
  const r1 = s.safeParse(input);
  expect(r1.success).toBe(true);
  expect(Object.keys(r1.data).sort()).toEqual(["a", "x", "y_1", "y_2", "z_1"]);
  expect(r1.data).toEqual(input);
  // a /g regex must not keep lastIndex state between parses
  const r2 = s.safeParse(input);
  expect(r2.success).toBe(true);
  expect(Object.keys(r2.data).sort()).toEqual(["a", "x", "y_1", "y_2", "z_1"]);
  const r3 = s.safeParse({ a: "1", y_a: 1, y_b: 2, y_c: 3 });
  expect(r3.success).toBe(true);
  expect(Object.keys(r3.data).sort()).toEqual(["a", "y_a", "y_b", "y_c"]);

  const bad = s.safeParse({ a: "1", w: 1 });
  expect(bad.success).toBe(false);
  expect(codes(bad)).toEqual(["unrecognized_keys"]);
  expect(bad.error.issues[0].keys).toEqual(["w"]);
  // one allowed, one not
  const mixed = s.safeParse({ a: "1", x: 1, nope: 2 });
  expect(mixed.success).toBe(false);
  expect(mixed.error.issues[0].keys).toEqual(["nope"]);
});

test("deepStrict({ allow }) lets allowed nested keys through", () => {
  const s: any = z.object({ a: z.object({ b: z.string() }) }).deepStrict({ allow: ["meta", /^x-/] });
  const r1 = s.safeParse({ a: { b: "v", meta: 1, "x-id": 2 }, meta: 3 });
  expect(r1.success).toBe(true);
  expect(r1.data).toEqual({ a: { b: "v", meta: 1, "x-id": 2 }, meta: 3 });
  const r2 = s.safeParse({ a: { b: "v", other: 1 } });
  expect(r2.success).toBe(false);
  expect(paths(r2)).toEqual(["a"]);
  const fn: any = z.object({ a: z.string() }).deepStrict({ allow: [(k: string) => k.length === 1] });
  expect(fn.safeParse({ a: "1", q: 1 }).success).toBe(true);
  expect(fn.safeParse({ a: "1", qq: 1 }).success).toBe(false);
});

test("allowKeys rules validate allowed key values", () => {
  const s: any = z.object({ a: z.string() }).deepStrict().allowKeys([{ key: /^n_/, schema: z.number() }]);
  const ok = s.safeParse({ a: "1", n_1: 5 });
  expect(ok.success).toBe(true);
  expect(ok.data).toEqual({ a: "1", n_1: 5 });
  const bad = s.safeParse({ a: "1", n_1: "x" });
  expect(bad.success).toBe(false);
  expect(bad.error.issues.map((i: any) => [i.code, i.path])).toEqual([["invalid_type", ["n_1"]]]);

  const exact: any = z.object({ a: z.string() }).allowKeys([{ key: "flag", schema: z.boolean() }]);
  expect(exact.safeParse({ a: "1", flag: true }).data).toEqual({ a: "1", flag: true });
  const exactBad = exact.safeParse({ a: "1", flag: "yes" });
  expect(exactBad.success).toBe(false);
  expect(exactBad.error.issues.map((i: any) => [i.code, i.path])).toEqual([["invalid_type", ["flag"]]]);

  const t: any = z.object({ a: z.string() }).allowKeys(["t"], z.string().transform((v) => v.toUpperCase()));
  const tr = t.safeParse({ a: "1", t: "ab" });
  expect(tr.success).toBe(true);
  expect(tr.data.t).toBe("AB");
  expect(t.safeParse({ a: "1", t: "zq" }).data.t).toBe("ZQ");

  const multi: any = z.object({ a: z.string() }).allowKeys(["p", "q"], z.number());
  expect(multi.safeParse({ a: "1", p: 1, q: 2 }).data).toEqual({ a: "1", p: 1, q: 2 });
  const multiBad = multi.safeParse({ a: "1", p: 1, q: "no" });
  expect(multiBad.success).toBe(false);
  expect(multiBad.error.issues.map((i: any) => [i.code, i.path])).toEqual([["invalid_type", ["q"]]]);
});

test("parse options unknownKeys and allowedKeys", () => {
  const s: any = z.object({ a: z.string() });
  const input = { a: "1", b: 2 };
  const strict = s.safeParse(input, { unknownKeys: "strict" });
  expect(strict.success).toBe(false);
  expect(codes(strict)).toEqual(["unrecognized_keys"]);
  expect(strict.error.issues[0].keys).toEqual(["b"]);

  const loose = s.safeParse(input, { unknownKeys: "loose" });
  expect(loose.success).toBe(true);
  expect(loose.data).toEqual({ a: "1", b: 2 });

  expect(s.safeParse(input, { unknownKeys: "strict", allowedKeys: ["b"] }).success).toBe(true);
  expect(s.safeParse({ a: "1", c: 3 }, { unknownKeys: "strict", allowedKeys: ["b"] }).success).toBe(false);
  expect(s.safeParse({ a: "1", k_1: 3 }, { unknownKeys: "strict", allowedKeys: [/^k_/] }).success).toBe(true);

  expect(() => s.parse(input, { unknownKeys: "strict" })).toThrow();
  expect(() => s.parse({ a: "1", zz: 1 }, { unknownKeys: "strict" })).toThrow();
  expect(s.parse({ a: "1" }, { unknownKeys: "strict" })).toEqual({ a: "1" });
  expect(s.parse({ a: "1", q: 9 }, { unknownKeys: "loose" })).toEqual({ a: "1", q: 9 });
});

test("parse options validation throws TypeError", () => {
  const s: any = z.object({ a: z.string() });
  expect(() => s.safeParse({ a: "1" }, { unknownKeys: "bogus" })).toThrow(TypeError);
  expect(() => s.safeParse({ a: "1" }, { unknownKeys: "nope" })).toThrow(TypeError);
  expect(() => s.safeParse({ a: "1" }, { allowedKeys: [123] })).toThrow(TypeError);
  expect(() => s.safeParse({ a: "1" }, { allowedKeys: "b" })).toThrow(TypeError);
  expect(() => s.safeParse({ a: "1" }, { allowedKeys: { b: 1 } })).toThrow(TypeError);
  expect(() => s.safeParse({ a: "1" }, { allowedKeys: [null] })).toThrow(TypeError);
});

test("z.config unknownKeys and allowedKeys", () => {
  const s: any = z.object({ a: z.string() });
  const input = { a: "1", b: 2 };
  try {
    z.config({ unknownKeys: "strict" } as any);
    const strict = s.safeParse(input);
    expect(strict.success).toBe(false);
    expect(codes(strict)).toEqual(["unrecognized_keys"]);
    expect(s.safeParse({ a: "1" }).success).toBe(true);

    z.config({ allowedKeys: ["b"] } as any);
    expect(s.safeParse(input).success).toBe(true);
    expect(s.safeParse({ a: "1", c: 1 }).success).toBe(false);

    z.config({ allowedKeys: [/^b/] } as any);
    expect(s.safeParse({ a: "1", bee: 1 }).success).toBe(true);

    z.config({ unknownKeys: "loose", allowedKeys: undefined } as any);
    const r = s.safeParse(input);
    expect(r.success).toBe(true);
    expect(r.data).toEqual({ a: "1", b: 2 });
    expect(s.safeParse({ a: "1", other: [1] }).data).toEqual({ a: "1", other: [1] });
  } finally {
    z.config({ unknownKeys: undefined, allowedKeys: undefined } as any);
  }
  // restored: default behaviour strips
  expect(s.safeParse(input).data).toEqual({ a: "1" });
});

test("unknownKeysPolicy reports the schema's own policy", () => {
  const p: any = (z.object({ a: z.string() }) as any).deepStrict({ allow: ["x"] }).unknownKeysPolicy();
  expect(p.mode).toBe("strict");
  expect(p.allowed).toEqual(["x"]);
  expect(p.stripped).toBe(false);

  const p2: any = (z.object({ a: z.string() }) as any).deepStrict({ allow: ["p", "q"] }).unknownKeysPolicy();
  expect(p2.mode).toBe("strict");
  expect(p2.allowed).toContain("p");
  expect(p2.allowed).toContain("q");

  expect((z.strictObject({}) as any).unknownKeysPolicy().catchall).toBe("strict");
  expect((z.strictObject({ a: z.string() }) as any).unknownKeysPolicy().catchall).toBe("strict");
  expect((z.looseObject({}) as any).unknownKeysPolicy().catchall).toBe("loose");
  expect((z.looseObject({ a: z.number() }) as any).unknownKeysPolicy().catchall).toBe("loose");
  expect((z.object({}).strip() as any).unknownKeysPolicy().stripped).toBe(true);
  expect((z.object({ a: z.string() }).strip() as any).unknownKeysPolicy().stripped).toBe(true);
  expect((z.object({ a: z.string() }) as any).deepLoose().unknownKeysPolicy().mode).toBe("loose");
});

test("z.toJSONSchema follows the unknown keys policy", () => {
  const s: any = (z.object({ a: z.string() }) as any).deepStrict({ allow: ["x", /^y_/] });
  const j: any = z.toJSONSchema(s);
  expect(j.additionalProperties).toBe(false);
  expect(Object.keys(j.patternProperties ?? {}).sort()).toEqual(["^x$", "^y_"]);

  const s2: any = (z.object({ a: z.string() }) as any).deepStrict({ allow: ["id", /^meta_/, "name"] });
  const j2: any = z.toJSONSchema(s2);
  expect(j2.additionalProperties).toBe(false);
  expect(Object.keys(j2.patternProperties ?? {}).sort()).toEqual(["^id$", "^meta_", "^name$"]);

  const l: any = z.toJSONSchema((z.object({ a: z.string() }) as any).deepLoose());
  expect(l.additionalProperties).toEqual({});
  const l2: any = z.toJSONSchema((z.object({ a: z.string(), b: z.number() }) as any).deepLoose());
  expect(l2.additionalProperties).toEqual({});

  const nested: any = z.toJSONSchema((z.object({ a: z.object({ b: z.string() }) }) as any).deepStrict());
  expect(nested.additionalProperties).toBe(false);
  expect(nested.properties.a.additionalProperties).toBe(false);
});

test("zod/mini deepStrict, allowKeys and unknownKeysPolicy", () => {
  const m: any = zm;
  const s: any = m.deepStrict(m.object({ a: m.object({ b: m.string() }) }), { allow: ["x"] });
  const bad = s.safeParse({ a: { b: "x", c: 1 } });
  expect(bad.success).toBe(false);
  expect(paths(bad)).toEqual(["a"]);
  expect(codes(bad)).toEqual(["unrecognized_keys"]);
  const ok = s.safeParse({ a: { b: "x" }, x: 1 });
  expect(ok.success).toBe(true);
  expect(ok.data).toEqual({ a: { b: "x" }, x: 1 });
  expect(m.unknownKeysPolicy(s).mode).toBe("strict");
  expect(m.unknownKeysPolicy(s).allowed).toEqual(["x"]);

  const s2: any = m.deepStrict(m.object({ a: m.string() }));
  expect(s2.safeParse({ a: "1", z: 1 }).success).toBe(false);
  expect(s2.safeParse({ a: "1" }).success).toBe(true);

  const s3: any = m.allowKeys(m.deepStrict(m.object({ a: m.string() })), ["k", /^n_/]);
  expect(s3.safeParse({ a: "1", k: 1, n_2: 2 }).success).toBe(true);
  expect(s3.safeParse({ a: "1", other: 1 }).success).toBe(false);
});

test("zod/mini deepLoose and strip", () => {
  const m: any = zm;
  const l1 = m.deepLoose(m.object({ b: m.string() })).safeParse({ b: "x", c: 1 });
  expect(l1.success).toBe(true);
  expect(l1.data).toEqual({ b: "x", c: 1 });
  const l2 = m.deepLoose(m.object({ a: m.object({ b: m.string() }) })).safeParse({ a: { b: "x", c: 1 }, d: 2 });
  expect(l2.success).toBe(true);
  expect(l2.data).toEqual({ a: { b: "x", c: 1 }, d: 2 });

  const p: any = m.deepStrict(m.object({ a: m.strip(m.object({ b: m.string() })) }));
  const r = p.safeParse({ a: { b: "x", c: 1 } });
  expect(r.success).toBe(true);
  expect(r.data).toEqual({ a: { b: "x" } });
  expect(p.safeParse({ a: { b: "x" }, d: 1 }).success).toBe(false);
  expect(m.unknownKeysPolicy(m.strip(m.object({}))).stripped).toBe(true);
});
