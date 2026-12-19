import { expect, test } from "vitest";
import * as z from "zod/v4";

const on = { coerce: true } as any;

test("parse coerce: true coerces number, string, boolean, bigint, date", () => {
  expect(z.number().parse("42", on)).toBe(42);
  expect(z.number().parse("-3", on)).toBe(-3);
  expect(z.number().parse("1.5", on)).toBe(1.5);

  expect(z.string().parse(5, on)).toBe("5");
  expect(z.string().parse(0, on)).toBe("0");
  expect(z.string().parse(42, on)).toBe("42");

  expect(z.boolean().parse("x", on)).toBe(true);
  expect(z.boolean().parse("hello", on)).toBe(true);

  expect(z.bigint().parse("10", on)).toBe(10n);
  expect(z.bigint().parse("-7", on)).toBe(-7n);
  expect(z.bigint().parse("123456789", on)).toBe(123456789n);

  const d = z.date().parse("2020-01-01T00:00:00.000Z", on);
  expect(d instanceof Date).toBe(true);
  expect(d.toISOString()).toBe("2020-01-01T00:00:00.000Z");
  expect(z.date().parse("1999-12-31T23:59:59.000Z", on).getTime()).toBe(Date.parse("1999-12-31T23:59:59.000Z"));

  // without the option the same inputs still fail
  expect(z.number().safeParse("42").success).toBe(false);
  expect(z.string().safeParse(5).success).toBe(false);
  expect(z.boolean().safeParse("x").success).toBe(false);
  expect(z.bigint().safeParse("10").success).toBe(false);
  expect(z.date().safeParse("2020-01-01T00:00:00.000Z").success).toBe(false);
});

test("parse coerce array limits coercion to listed kinds", () => {
  const o = { coerce: ["number"] } as any;
  expect(z.number().safeParse("42", o).success).toBe(true);
  expect(z.number().safeParse("7", o).data).toBe(7);
  expect(z.number().safeParse("-1.5", o).data).toBe(-1.5);
  expect(z.string().safeParse(5, o).success).toBe(false);
  expect(z.string().safeParse(0, o).success).toBe(false);
  expect(z.boolean().safeParse("x", o).success).toBe(false);
  expect(z.bigint().safeParse("10", o).success).toBe(false);
  expect(z.date().safeParse("2020-01-01T00:00:00.000Z", o).success).toBe(false);

  const multi = { coerce: ["string", "boolean"] } as any;
  expect(z.string().safeParse(5, multi).data).toBe("5");
  expect(z.boolean().safeParse("x", multi).data).toBe(true);
  expect(z.number().safeParse("42", multi).success).toBe(false);

  // control: coerce true works so the failures above are due to the list
  expect(z.number().safeParse("42", on).success).toBe(true);
});

test("parse coerce: [] and coerce: false coerce nothing", () => {
  for (const input of ["42", "7", "-3"]) {
    expect(z.number().safeParse(input, { coerce: [] } as any).success).toBe(false);
    expect(z.number().safeParse(input, { coerce: false } as any).success).toBe(false);
  }
  expect(z.string().safeParse(5, { coerce: [] } as any).success).toBe(false);
  expect(z.string().safeParse(5, { coerce: false } as any).success).toBe(false);
  expect(z.boolean().safeParse("x", { coerce: false } as any).success).toBe(false);
  // control: the feature exists and works when enabled
  expect(z.number().safeParse("42", { coerce: ["number"] } as any).success).toBe(true);
});

test("parse coerce leaves null, undefined, NaN and target-typed values untouched", () => {
  // null must not become 0
  expect(z.number().safeParse(null, on).success).toBe(false);
  expect(z.number().safeParse(undefined, on).success).toBe(false);
  expect(z.number().safeParse(NaN, on).success).toBe(false);
  expect(z.string().safeParse(null, on).success).toBe(false);
  expect(z.string().safeParse(undefined, on).success).toBe(false);
  expect(z.bigint().safeParse(null, on).success).toBe(false);

  const d = new Date();
  const res = z.date().safeParse(d, on);
  expect(res.success).toBe(true);
  expect(res.data).toBe(d);
  const d2 = new Date(0);
  expect(z.date().parse(d2, on)).toBe(d2);

  // already-typed values pass through
  expect(z.number().parse(5, on)).toBe(5);
  expect(z.string().parse("a", on)).toBe("a");
  expect(z.boolean().parse(false, on)).toBe(false);
  expect(z.bigint().parse(3n, on)).toBe(3n);

  // control: coercion is really on
  expect(z.number().safeParse("5", on).success).toBe(true);
});

test("parse coerce unusable results fail with invalid_type", () => {
  for (const input of ["abc", "12px", "hello"]) {
    const r = z.number().safeParse(input, on);
    expect(r.success).toBe(false);
    expect(r.error!.issues.map((i) => i.code)).toEqual(["invalid_type"]);
  }
  const bi = z.bigint().safeParse("abc", on);
  expect(bi.success).toBe(false);
  expect(bi.error!.issues.map((i) => i.code)).toEqual(["invalid_type"]);
  const dt = z.date().safeParse("not a date", on);
  expect(dt.success).toBe(false);
  expect(dt.error!.issues.map((i) => i.code)).toEqual(["invalid_type"]);
  // control
  expect(z.number().safeParse("5", on).data).toBe(5);
});

test("z.union coerce prefers exact matches over coerced ones", () => {
  const u = z.union([z.string(), z.number()]);
  for (const n of [5, 0, 42]) {
    expect(u.parse(n, on)).toBe(n);
  }
  expect(u.parse("5", on)).toBe("5");

  // nested union keeps the exact type too
  const nested = z.union([z.union([z.string(), z.number()]), z.boolean()]);
  expect(nested.parse(5, on)).toBe(5);
  expect(nested.parse("5", on)).toBe("5");
  expect(nested.parse(true, on)).toBe(true);

  // option order should not matter for exact matches
  expect(z.union([z.number(), z.string()]).parse(5, on)).toBe(5);
  expect(z.union([z.boolean(), z.string(), z.number()]).parse(7, on)).toBe(7);

  // exact match wins over an earlier option that could coerce the input
  expect(z.union([z.bigint(), z.number()]).parse(5, on)).toBe(5);
  expect(z.union([z.date(), z.number()]).parse(5, on)).toBe(5);

  // control: when nothing matches exactly, coercion kicks in (needs the feature)
  expect(z.union([z.bigint(), z.boolean()]).parse("10", on)).toBe(10n);
  expect(z.union([z.number(), z.boolean()]).parse("x", on)).toBe(true);
});

test("z.union coerce falls back to coercion when no option matches as is", () => {
  const u = z.union([z.number(), z.boolean()]);
  expect(u.parse("x", on)).toBe(true);
  expect(u.parse("abc", on)).toBe(true);
  expect(u.parse(5, on)).toBe(5);
  // without the option the union still fails
  expect(u.safeParse("x").success).toBe(false);
});

test("z.union coerce fallback with a single-element coerce array", () => {
  // a one-kind list must still enable the coercion fallback for that kind
  const u = z.union([z.number(), z.boolean()]);
  expect(u.parse("x", { coerce: ["boolean"] } as any)).toBe(true);
  expect(u.parse("hello", { coerce: ["boolean"] } as any)).toBe(true);
  expect(u.parse("5", { coerce: ["number"] } as any)).toBe(5);
  expect(u.parse("-2.5", { coerce: ["number"] } as any)).toBe(-2.5);
  expect(z.union([z.bigint(), z.boolean()]).parse("10", { coerce: ["bigint"] } as any)).toBe(10n);
  expect(z.union([z.number(), z.string()]).parse(true, { coerce: ["string"] } as any)).toBe("true");

  // unlisted kinds still do not coerce in the fallback
  expect(u.safeParse("x", { coerce: ["number"] } as any).success).toBe(false);
  expect(u.safeParse("5", { coerce: ["boolean"] } as any).data).toBe(true);
  expect(u.safeParse("x", { coerce: [] } as any).success).toBe(false);
  expect(u.safeParse("x", { coerce: false } as any).success).toBe(false);

  // exact matches still win with a single-element array
  expect(z.union([z.string(), z.number()]).parse(5, { coerce: ["string"] } as any)).toBe(5);
  expect(z.union([z.bigint(), z.number()]).parse(5, { coerce: ["bigint"] } as any)).toBe(5);
  const nested = z.union([z.union([z.string(), z.number()]), z.boolean()]);
  expect(nested.parse(5, { coerce: ["string"] } as any)).toBe(5);

  // two-element array
  expect(u.parse("x", { coerce: ["number", "boolean"] } as any)).toBe(true);
  expect(u.parse("9", { coerce: ["number", "boolean"] } as any)).toBe(9);
});

test("z.xor coerce fallback", () => {
  const x = z.xor([z.number(), z.boolean()]);
  expect(x.parse("x", on)).toBe(true);
  expect(x.parse("hello", on)).toBe(true);
  expect(x.safeParse("x").success).toBe(false);

  // several exact matches remain a failure
  const dup = z.xor([z.string(), z.string()]);
  expect(dup.safeParse("a", on).success).toBe(false);
  expect(dup.safeParse("abc", on).success).toBe(false);
  // control: coercion fallback works for single matches
  expect(z.xor([z.string(), z.number()]).parse(5, on)).toBe(5);
  expect(z.xor([z.number(), z.boolean()]).parse("y", on)).toBe(true);
});

test("z.xor coerce fallback with a single-element coerce array", () => {
  const x = z.xor([z.number(), z.boolean()]);
  expect(x.parse("x", { coerce: ["boolean"] } as any)).toBe(true);
  expect(x.parse("hello", { coerce: ["boolean"] } as any)).toBe(true);
  expect(x.parse("5", { coerce: ["number"] } as any)).toBe(5);
  expect(x.parse("8", { coerce: ["number"] } as any)).toBe(8);
  // boolean not listed, number cannot coerce "x"
  expect(x.safeParse("x", { coerce: ["number"] } as any).success).toBe(false);
  expect(x.safeParse("x", { coerce: [] } as any).success).toBe(false);
  // several exact matches remain a failure
  expect(z.xor([z.string(), z.string()]).safeParse("a", { coerce: ["string"] } as any).success).toBe(false);
});

test("z.union coerce async", async () => {
  const u = z.union([z.number(), z.boolean()]);
  const r = await u.safeParseAsync("x", on);
  expect(r.success).toBe(true);
  expect(r.data).toBe(true);
  const r2 = await u.safeParseAsync("abc", on);
  expect(r2.success).toBe(true);
  await expect(u.parseAsync("q", on)).resolves.toBe(true);
  await expect(z.union([z.string(), z.number()]).parseAsync(5, on)).resolves.toBe(5);
  expect((await u.safeParseAsync("x")).success).toBe(false);
});

test("z.union coerce async with a single-element coerce array", async () => {
  const u = z.union([z.number(), z.boolean()]);
  const r = await u.safeParseAsync("x", { coerce: ["boolean"] } as any);
  expect(r.success).toBe(true);
  expect(r.data).toBe(true);
  const r2 = await u.safeParseAsync("5", { coerce: ["number"] } as any);
  expect(r2.success).toBe(true);
  expect(r2.data).toBe(5);
  await expect(u.parseAsync("q", { coerce: ["boolean"] } as any)).resolves.toBe(true);
  await expect(z.union([z.bigint(), z.boolean()]).parseAsync("12", { coerce: ["bigint"] } as any)).resolves.toBe(12n);
  expect((await u.safeParseAsync("x", { coerce: ["number"] } as any)).success).toBe(false);
  await expect(z.union([z.string(), z.number()]).parseAsync(5, { coerce: ["string"] } as any)).resolves.toBe(5);
});
