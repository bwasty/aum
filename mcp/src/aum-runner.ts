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

function findAumPy(): string {
  const candidates = [
    join(__dirname, "..", "..", "aum", "aum.py"),
    join(__dirname, "..", "..", "..", "aum", "aum.py"),
    process.env.AUM_PY_PATH,
  ].filter(Boolean) as string[];

  for (const candidate of candidates) {
    if (existsSync(candidate)) {
      return candidate;
    }
  }

  throw new Error(
    "Cannot find aum.py. Set AUM_PY_PATH environment variable or run from the aum repository."
  );
}

export async function runAum(
  args: string[],
  options: AumRunnerOptions = {}
): Promise<AumResult> {
  const aumPy = findAumPy();
  const timeout = options.timeout ?? 30000;

  return new Promise((resolve, reject) => {
    const proc = spawn("python3", [aumPy, "--json", ...args], {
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
  const aumPy = findAumPy();
  const dataDir = join(dirname(aumPy), "aum-data");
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
