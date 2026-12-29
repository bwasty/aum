import { spawn } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";

const __dirname = dirname(fileURLToPath(import.meta.url));

export interface AumResult {
  code: "OK" | "PARTIAL" | "FAIL";
  text: string;
  suggestion: string | null;
  project: string | null;
}

export interface AumRunnerOptions {
  cwd?: string;
  timeout?: number;
  env?: Record<string, string>;
}

/**
 * The canonical runtime is the Rust `aum` binary (cargo install / brew), not aum.py.
 * AUM_BIN overrides the binary; there is no Python fallback (Benjamin 2026-12-29).
 */
/** Spec files for MCP resources: AUM_DATA, else the repo's aum/aum-data next to this package. */
function findAumDataDir(): string | null {
  const candidates = [
    process.env.AUM_DATA,
    join(__dirname, "..", "..", "aum", "aum-data"),
    join(__dirname, "..", "..", "..", "aum", "aum-data"),
  ].filter(Boolean) as string[];
  return candidates.find((c) => existsSync(c)) ?? null;
}

function findAumBin(): string {
  return process.env.AUM_BIN || "aum";
}

export async function runAum(
  args: string[],
  options: AumRunnerOptions = {}
): Promise<AumResult> {
  const aumBin = findAumBin();
  const timeout = options.timeout ?? 30000;

  return new Promise((resolve, reject) => {
    const proc = spawn(aumBin, ["--json", ...args], {
      cwd: options.cwd,
      env: { ...process.env, ...options.env },
      stdio: ["pipe", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";

    const timer = setTimeout(() => {
      proc.kill("SIGKILL");
      reject(new Error(`aum command timed out after ${timeout}ms`));
    }, timeout);

    proc.stdout.on("data", (data) => {
      stdout += data.toString();
    });

    proc.stderr.on("data", (data) => {
      stderr += data.toString();
    });

    proc.on("close", (exitCode) => {
      clearTimeout(timer);

      if (exitCode !== 0 && !stdout.trim()) {
        reject(
          new Error(`aum exited with code ${exitCode}: ${stderr || "unknown error"}`)
        );
        return;
      }

      try {
        const result = JSON.parse(stdout.trim()) as AumResult;
        resolve(result);
      } catch {
        reject(
          new Error(`Failed to parse aum output: ${stdout.substring(0, 200)}`)
        );
      }
    });

    proc.on("error", (err) => {
      clearTimeout(timer);
      reject(err);
    });

    proc.stdin.end();
  });
}

export async function getAumVersion(): Promise<string> {
  const result = await runAum(["version"]);
  const match = result.text.match(/aum skill (\S+)/);
  return match?.[1] ?? "unknown";
}

export async function readAumDataFile(
  filename: string
): Promise<string | null> {
  const dataDir = findAumDataDir();
  if (!dataDir) return null;
  const filePath = join(dataDir, filename);

  if (!existsSync(filePath)) {
    return null;
  }

  return readFile(filePath, "utf-8");
}

export function isApprovalRequired(result: AumResult): boolean {
  const text = result.text.toLowerCase();
  return (
    text.includes("please confirm in words") ||
    text.includes("public:") ||
    (result.code === "PARTIAL" && text.includes("confirm"))
  );
}

export function isPendingAction(result: AumResult): boolean {
  return result.suggestion !== null && !isApprovalRequired(result);
}
