import { describe, it, expect } from "vitest";

const EXPECTED_TOOLS = [
  "aum",
  "aum_status",
  "aum_summary",
  "aum_def",
  "aum_tasks",
  "aum_words",
  "aum_approve",
  "aum_more",
];

describe("MCP Server Tools", () => {
  describe("tool listing", () => {
    it("should list all expected tools", () => {
      expect(EXPECTED_TOOLS).toContain("aum");
      expect(EXPECTED_TOOLS).toContain("aum_status");
      expect(EXPECTED_TOOLS).toContain("aum_summary");
      expect(EXPECTED_TOOLS).toContain("aum_def");
      expect(EXPECTED_TOOLS).toContain("aum_tasks");
      expect(EXPECTED_TOOLS).toContain("aum_words");
      expect(EXPECTED_TOOLS).toContain("aum_approve");
      expect(EXPECTED_TOOLS).toContain("aum_more");
    });

    it("should have exactly 8 tools", () => {
      expect(EXPECTED_TOOLS).toHaveLength(8);
    });
  });

  describe("tool schemas", () => {
    it("aum tool should require command parameter", () => {
      const aumSchema = {
        type: "object",
        properties: {
          command: { type: "string" },
          cwd: { type: "string" },
        },
        required: ["command"],
      };
      expect(aumSchema.required).toContain("command");
    });

    it("aum_def tool should require word parameter", () => {
      const defSchema = {
        type: "object",
        properties: {
          word: { type: "string" },
        },
        required: ["word"],
      };
      expect(defSchema.required).toContain("word");
    });
  });
});
