import { expect, test } from "vitest";
import * as z from "zod/v4";

test("z.record().minKeys", () => {
  const s = (z.record(z.string(), z.number()) as any).minKeys(2);
  expect(s.safeParse({ a: 1, b: 2 }).success).toBe(true);
  expect(s.safeParse({ a: 1, b: 2, c: 3 }).success).toBe(true);
  const bad = s.safeParse({ a: 1 });
  expect(bad.success).toBe(false);
  expect(bad.error!.issues.length).toBe(1);
  const issue: any = bad.error!.issues[0];
  expect(issue.code).toBe("too_small");
  expect(issue.origin).toBe("object");
  expect(issue.minimum).toBe(2);

  const empty: any = s.safeParse({}).error!.issues[0];
  expect(empty.code).toBe("too_small");
  expect(empty.minimum).toBe(2);

  const s3 = (z.record(z.string(), z.number()) as any).minKeys(3);
  expect(s3.safeParse({ a: 1, b: 2, c: 3 }).success).toBe(true);
  const bad3: any = s3.safeParse({ a: 1, b: 2 }).error!.issues[0];
  expect(bad3.code).toBe("too_small");
  expect(bad3.origin).toBe("object");
  expect(bad3.minimum).toBe(3);
});

test("z.record().maxKeys", () => {
  const s = (z.record(z.string(), z.number()) as any).maxKeys(2);
  expect(s.safeParse({}).success).toBe(true);
  expect(s.safeParse({ a: 1 }).success).toBe(true);
  expect(s.safeParse({ a: 1, b: 2 }).success).toBe(true);
  const bad = s.safeParse({ a: 1, b: 2, c: 3 });
  expect(bad.success).toBe(false);
  const issue: any = bad.error!.issues[0];
  expect(issue.code).toBe("too_big");
  expect(issue.origin).toBe("object");
  expect(issue.maximum).toBe(2);

  const s0 = (z.record(z.string(), z.number()) as any).maxKeys(0);
  expect(s0.safeParse({}).success).toBe(true);
  const bad0: any = s0.safeParse({ a: 1 }).error!.issues[0];
  expect(bad0.code).toBe("too_big");
  expect(bad0.maximum).toBe(0);

  const bad4: any = s.safeParse({ a: 1, b: 2, c: 3, d: 4 }).error!.issues[0];
  expect(bad4.code).toBe("too_big");
  expect(bad4.maximum).toBe(2);
});

test("z.record().keyCount", () => {
  const s = (z.record(z.string(), z.number()) as any).keyCount(2);
  expect(s.safeParse({ a: 1, b: 2 }).success).toBe(true);
  expect(s.safeParse({ x: 5, y: 6 }).success).toBe(true);
  const big: any = s.safeParse({ a: 1, b: 2, c: 3 }).error!.issues[0];
  expect(big.code).toBe("too_big");
  expect(big.origin).toBe("object");
  expect(big.maximum).toBe(2);
  expect(big.exact).toBe(true);
  const small: any = s.safeParse({ a: 1 }).error!.issues[0];
  expect(small.code).toBe("too_small");
  expect(small.origin).toBe("object");
  expect(small.minimum).toBe(2);
  expect(small.exact).toBe(true);

  const s1 = (z.record(z.string(), z.number()) as any).keyCount(1);
  expect(s1.safeParse({ a: 1 }).success).toBe(true);
  const e1: any = s1.safeParse({}).error!.issues[0];
  expect(e1.code).toBe("too_small");
  expect(e1.minimum).toBe(1);
  expect(e1.exact).toBe(true);

  const s0 = (z.record(z.string(), z.number()) as any).keyCount(0);
  expect(s0.safeParse({}).success).toBe(true);
  const e0: any = s0.safeParse({ a: 1 }).error!.issues[0];
  expect(e0.code).toBe("too_big");
  expect(e0.maximum).toBe(0);
  expect(e0.exact).toBe(true);
});

test("z.object().exactlyOneOf", () => {
  const s = (z.object({ a: z.string().optional(), b: z.string().optional() }) as any).exactlyOneOf(["a", "b"]);
  expect(s.safeParse({ a: "x" }).success).toBe(true);
  expect(s.safeParse({ b: "y" }).success).toBe(true);
  // present but undefined does not count as defined
  expect(s.safeParse({ a: "x", b: undefined }).success).toBe(true);
  expect(s.safeParse({ a: undefined, b: "y" }).success).toBe(true);

  const none = s.safeParse({});
  expect(none.success).toBe(false);
  expect(none.error!.issues[0].code).toBe("too_small");

  const noneUndef = s.safeParse({ a: undefined, b: undefined });
  expect(noneUndef.success).toBe(false);
  expect(noneUndef.error!.issues[0].code).toBe("too_small");

  const both = s.safeParse({ a: "x", b: "y" });
  expect(both.success).toBe(false);
  expect(both.error!.issues[0].code).toBe("too_big");
});

test("z.object().exactlyOneOf with three keys", () => {
  const s = (
    z.object({ a: z.number().optional(), b: z.number().optional(), c: z.number().optional(), d: z.number().optional() }) as any
  ).exactlyOneOf(["a", "b", "c"]);
  expect(s.safeParse({ c: 1 }).success).toBe(true);
  // d is not one of the named keys so it is ignored
  expect(s.safeParse({ b: 1, d: 2 }).success).toBe(true);
  const none = s.safeParse({ d: 2 });
  expect(none.success).toBe(false);
  expect(none.error!.issues[0].code).toBe("too_small");
  const two = s.safeParse({ a: 1, c: 3 });
  expect(two.success).toBe(false);
  expect(two.error!.issues[0].code).toBe("too_big");
  const three = s.safeParse({ a: 1, b: 2, c: 3 });
  expect(three.error!.issues[0].code).toBe("too_big");
});

test("z.record() key-count bound validation", () => {
  const r = z.record(z.string(), z.number()) as any;
  // negative
  expect(() => r.minKeys(-1)).toThrow(RangeError);
  expect(() => r.maxKeys(-1)).toThrow(RangeError);
  expect(() => r.keyCount(-3)).toThrow(RangeError);
  // fractional
  expect(() => r.minKeys(1.5)).toThrow(RangeError);
  expect(() => r.maxKeys(0.5)).toThrow(RangeError);
  expect(() => r.keyCount(2.25)).toThrow(RangeError);
  // bad among
  expect(() => r.minKeys(1, { among: [1] })).toThrow(TypeError);
  expect(() => r.maxKeys(1, { among: [{}] })).toThrow(TypeError);
  expect(() => r.keyCount(1, { among: ["a", null] })).toThrow(TypeError);
  // valid
  expect(() => r.minKeys(1, { among: ["a"] })).not.toThrow();
  expect(() => r.maxKeys(2, { among: ["a", Symbol("s")] })).not.toThrow();
  expect(() => r.keyCount(0)).not.toThrow();
  expect(() => r.minKeys(3)).not.toThrow();
});

test("z.toJSONSchema key-count checks", () => {
  const r = z.record(z.string(), z.number()) as any;
  const js: any = z.toJSONSchema(r.minKeys(1).maxKeys(3));
  expect(js.minProperties).toBe(1);
  expect(js.maxProperties).toBe(3);

  const js2: any = z.toJSONSchema(r.minKeys(2));
  expect(js2.minProperties).toBe(2);
  expect(js2.maxProperties).toBeUndefined();

  const js3: any = z.toJSONSchema(r.maxKeys(5));
  expect(js3.maxProperties).toBe(5);
  expect(js3.minProperties).toBeUndefined();

  const js4: any = z.toJSONSchema(r.keyCount(4));
  expect(js4.minProperties).toBe(4);
  expect(js4.maxProperties).toBe(4);
});
