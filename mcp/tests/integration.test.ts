import { describe, it, expect } from "vitest";
import { runAum } from "../src/aum-runner.js";

describe("Integration tests", () => {
  describe("end-to-end command execution", () => {
    it("should execute version and parse response", async () => {
      const result = await runAum(["version"]);

      expect(result).toMatchObject({
        code: "OK",
        project: null,
      });
      expect(result.text).toMatch(/OK · version · aum skill \d+\.\d+\.\d+/);
    });

    it("should execute SKILL and get rules", async () => {
      const result = await runAum(["SKILL"]);

      expect(result.code).toBe("OK");
      expect(result.text).toContain("SKILL");
      expect(result.text).toContain("lookup");
      expect(result.text).toContain("dwim");
    });

    it("should execute HUD command", async () => {
      const result = await runAum(["HUD"]);

      expect(result.code).toBe("OK");
      expect(result.text).toContain("reg");
      expect(result.text).toContain("dict");
    });

    it("should handle HELP command for a word", async () => {
      const result = await runAum(["HELP", "summary"]);

      expect(result.code).toBe("OK");
      expect(result.text).toContain("summary");
    });

    it("should handle approval marks", async () => {
      const result = await runAum(["."]);
      expect(["OK", "PARTIAL"]).toContain(result.code);
    });

    it("should return proper exit result", async () => {
      const result = await runAum([")))"]); 
      expect(result.code).toBe("EXIT");
      expect(result.text).toContain("bye");
    });
  });

  describe("error handling", () => {
    it("should handle unknown commands gracefully", async () => {
      const result = await runAum(["UNKNOWNCOMMAND123"]);
      expect(result.code).toBe("FAIL");
    });

    it("should handle typos with suggestions", async () => {
      const result = await runAum(["summry"]);
      expect(result.code).toBe("FAIL");
      expect(result.text).toContain("did you mean");
    });
  });

  describe("AUM vocabulary resolution", () => {
    it("should resolve core word definitions", async () => {
      const result = await runAum(["def", "."]);

      expect(result.code).toBe("OK");
      expect(result.text).toContain("approval");
      expect(result.text).toContain("core");
    });

    it("should indicate case sensitivity", async () => {
      const lowerResult = await runAum(["def", "more"]);
      const upperResult = await runAum(["def", "MORE"]);

      const lowerHasHits = !lowerResult.text.includes("no hits");
      const upperHasHits = !upperResult.text.includes("no hits");
      expect(lowerHasHits || upperHasHits).toBe(true);
    });
  });
});
