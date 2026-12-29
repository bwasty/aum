import { describe, it, expect } from "vitest";
import { runAum, getAumVersion, isApprovalRequired } from "../src/aum-runner.js";
import type { AumResult } from "../src/aum-runner.js";

describe("aum-runner", () => {
  describe("runAum", () => {
    it("should run version command successfully", async () => {
      const result = await runAum(["version"]);
      expect(result.code).toBe("OK");
      expect(result.text).toContain("aum skill");
    });

    it("should run status command", async () => {
      const result = await runAum(["status"]);
      expect(["OK", "PARTIAL", "FAIL"]).toContain(result.code);
      expect(result.text).toBeTruthy();
    });

    it("should run summary command", async () => {
      const result = await runAum(["summary"]);
      expect(result.code).toBe("OK");
      expect(result.text).toContain("aum");
    });

    it("should run def command for a word", async () => {
      const result = await runAum(["def", "DWIM"]);
      expect(["OK", "PARTIAL"]).toContain(result.code);
    });

    it("should return PARTIAL for undefined word", async () => {
      const result = await runAum(["def", "NONEXISTENTWORD123"]);
      expect(result.code).toBe("PARTIAL");
      expect(result.text).toContain("no hits");
    });

    it("should run HELP command", async () => {
      const result = await runAum(["HELP"]);
      expect(result.code).toBe("OK");
      expect(result.text).toContain("HELP");
    });

    it("should handle empty command gracefully", async () => {
      const result = await runAum([""]);
      expect(result).toBeDefined();
    });
  });

  describe("getAumVersion", () => {
    it("should return a version string", async () => {
      const version = await getAumVersion();
      expect(version).toBeTruthy();
      expect(version).toMatch(/^\d+\.\d+\.\d+$/);
    });
  });

  describe("isApprovalRequired", () => {
    it("should detect approval required from text", () => {
      const result: AumResult = {
        code: "PARTIAL",
        text: "Public: please confirm in words.",
        suggestion: null,
        project: null,
      };
      expect(isApprovalRequired(result)).toBe(true);
    });

    it("should return false for normal result", () => {
      const result: AumResult = {
        code: "OK",
        text: "OK · status\n## main",
        suggestion: null,
        project: null,
      };
      expect(isApprovalRequired(result)).toBe(false);
    });

    it("should detect public in text", () => {
      const result: AumResult = {
        code: "OK",
        text: "Public: this action needs words",
        suggestion: null,
        project: null,
      };
      expect(isApprovalRequired(result)).toBe(true);
    });
  });
});
