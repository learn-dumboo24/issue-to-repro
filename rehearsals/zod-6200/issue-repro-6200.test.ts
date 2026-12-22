import { expect, test } from "vitest";
import { fromJSONSchema } from "../from-json-schema.js";

test("prefixItems without minItems accepts a shorter array", () => {
  const schema = fromJSONSchema({
    $schema: "https://json-schema.org/draft/2020-12/schema",
    type: "array",
    prefixItems: [{ type: "string" }],
  });

  expect(schema.safeParse([]).success).toBe(true);
  expect(schema.safeParse(["ok"]).success).toBe(true);
  expect(schema.safeParse([1]).success).toBe(false);
});

test("draft-7 array-form items without minItems accepts a shorter array", () => {
  const schema = fromJSONSchema({
    $schema: "http://json-schema.org/draft-07/schema#",
    type: "array",
    items: [{ type: "string" }],
    additionalItems: false,
  });

  expect(schema.safeParse([]).success).toBe(true);
  expect(schema.safeParse(["ok"]).success).toBe(true);
  expect(schema.safeParse(["ok", "extra"]).success).toBe(false);
});
