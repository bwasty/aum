#!/usr/bin/env node
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
  ListResourcesRequestSchema,
  ReadResourceRequestSchema,
  ErrorCode,
  McpError,
} from "@modelcontextprotocol/sdk/types.js";
import {
  runAum,
  getAumVersion,
  readAumDataFile,
  isApprovalRequired,
  type AumResult,
} from "./aum-runner.js";

const server = new Server(
  {
    name: "aum-mcp-server",
    version: "0.1.0",
  },
  {
    capabilities: {
      tools: {},
      resources: {},
    },
  }
);

interface PendingApproval {
  id: string;
  command: string;
  result: AumResult;
  timestamp: number;
}

const pendingApprovals = new Map<string, PendingApproval>();

function generateApprovalId(): string {
  return `approval_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

function cleanOldApprovals(): void {
  const maxAge = 10 * 60 * 1000;
  const now = Date.now();
  for (const [id, approval] of pendingApprovals) {
    if (now - approval.timestamp > maxAge) {
      pendingApprovals.delete(id);
    }
  }
}

server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      {
        name: "aum",
        description:
          "Run an AUM command. AUM is a terse 1-3 word command language for coding agents. " +
          "Returns the result with code (OK/PARTIAL/FAIL), text output, and optional suggestion. " +
          "Commands requiring approval (public/irreversible actions) return a pending approval that must be confirmed.",
        inputSchema: {
          type: "object" as const,
          properties: {
            command: {
              type: "string",
              description:
                "The AUM command to run (e.g., 'status', 'summary', 'def WORD', 'TOP', 'NEXT')",
            },
            cwd: {
              type: "string",
              description: "Working directory for the command (optional)",
            },
          },
          required: ["command"],
        },
      },
      {
        name: "aum_status",
        description:
          "Get git working tree status. Equivalent to 'aum status' or 'aum s'.",
        inputSchema: {
          type: "object" as const,
          properties: {
            cwd: {
              type: "string",
              description: "Git repository directory (optional)",
            },
          },
        },
      },
      {
        name: "aum_summary",
        description:
          "Get AUM summary: spec version, grammar, dictionary, glossary, and TOP PRIO tasks. " +
          "Use --all for the full screen.",
        inputSchema: {
          type: "object" as const,
          properties: {
            all: {
              type: "boolean",
              description: "Show all summary info instead of just the first screen",
            },
          },
        },
      },
      {
        name: "aum_def",
        description:
          "Look up a word definition in AUM vocabularies (words.md, grammar.md, dictionary). " +
          "Case-sensitive: WORD and word are different entries.",
        inputSchema: {
          type: "object" as const,
          properties: {
            word: {
              type: "string",
              description: "The word to look up (case-sensitive)",
            },
          },
          required: ["word"],
        },
      },
      {
        name: "aum_tasks",
        description:
          "Get the ranked task board: DOING > TOP > NEXT > WAITING > NEW > LATER. " +
          "Use ticket parameter to get a specific ticket verbatim.",
        inputSchema: {
          type: "object" as const,
          properties: {
            ticket: {
              type: "string",
              description:
                "Specific ticket number to show (e.g., '12' for #12)",
            },
            raw: {
              type: "boolean",
              description: "Show the raw TASKS.md file",
            },
          },
        },
      },
      {
        name: "aum_words",
        description:
          "List available AUM words from the public vocabulary (words.md). " +
          "Returns word definitions with their resolve tiers.",
        inputSchema: {
          type: "object" as const,
          properties: {},
        },
      },
      {
        name: "aum_approve",
        description:
          "Confirm a pending approval. Use after a command returns a pending approval status. " +
          "In AUM, marks (. .. ...) approve the immediately preceding item, but public/irreversible " +
          "actions always need confirmation in words.",
        inputSchema: {
          type: "object" as const,
          properties: {
            approval_id: {
              type: "string",
              description: "The approval ID returned from the pending command",
            },
            confirm_text: {
              type: "string",
              description:
                "Confirmation text (required for public/irreversible actions)",
            },
          },
          required: ["approval_id"],
        },
      },
      {
        name: "aum_more",
        description:
          "Get the next page of output when the previous command indicated more content is available.",
        inputSchema: {
          type: "object" as const,
          properties: {},
        },
      },
    ],
  };
});

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  cleanOldApprovals();

  try {
    switch (name) {
      case "aum": {
        const command = args?.command as string;
        if (!command) {
          throw new McpError(ErrorCode.InvalidParams, "command is required");
        }
        const cwd = args?.cwd as string | undefined;
        const result = await runAum(command.split(/\s+/), { cwd });

        if (isApprovalRequired(result)) {
          const approvalId = generateApprovalId();
          pendingApprovals.set(approvalId, {
            id: approvalId,
            command,
            result,
            timestamp: Date.now(),
          });

          return {
            content: [
              {
                type: "text",
                text: JSON.stringify(
                  {
                    status: "pending_approval",
                    approval_id: approvalId,
                    message:
                      "This action requires confirmation. Use aum_approve with the approval_id and confirm_text.",
                    original_result: result,
                  },
                  null,
                  2
                ),
              },
            ],
          };
        }

        return {
          content: [
            {
              type: "text",
              text: JSON.stringify(result, null, 2),
            },
          ],
        };
      }

      case "aum_status": {
        const cwd = args?.cwd as string | undefined;
        const result = await runAum(["status"], { cwd });
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      case "aum_summary": {
        const all = args?.all as boolean | undefined;
        const cmdArgs = all ? ["summary", "--all"] : ["summary"];
        const result = await runAum(cmdArgs);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      case "aum_def": {
        const word = args?.word as string;
        if (!word) {
          throw new McpError(ErrorCode.InvalidParams, "word is required");
        }
        const result = await runAum(["def", word]);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      case "aum_tasks": {
        const ticket = args?.ticket as string | undefined;
        const raw = args?.raw as boolean | undefined;

        let cmdArgs: string[];
        if (ticket) {
          cmdArgs = [`#${ticket.replace(/^#/, "")}`];
        } else if (raw) {
          cmdArgs = ["tasks", "--raw"];
        } else {
          cmdArgs = ["tasks"];
        }

        const result = await runAum(cmdArgs);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      case "aum_words": {
        const result = await runAum(["SHOW", "words"]);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      case "aum_approve": {
        const approvalId = args?.approval_id as string;
        const confirmText = args?.confirm_text as string | undefined;

        if (!approvalId) {
          throw new McpError(ErrorCode.InvalidParams, "approval_id is required");
        }

        const pending = pendingApprovals.get(approvalId);
        if (!pending) {
          throw new McpError(
            ErrorCode.InvalidParams,
            `No pending approval found with ID: ${approvalId}. It may have expired.`
          );
        }

        if (!confirmText) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify(
                  {
                    status: "confirmation_required",
                    message:
                      "This action is public or irreversible. Please provide confirm_text with your explicit confirmation.",
                    original_command: pending.command,
                    original_result: pending.result,
                  },
                  null,
                  2
                ),
              },
            ],
          };
        }

        pendingApprovals.delete(approvalId);

        return {
          content: [
            {
              type: "text",
              text: JSON.stringify(
                {
                  status: "approved",
                  message: `Action approved with confirmation: "${confirmText}"`,
                  note: "In a full implementation, this would execute the confirmed action.",
                  original_command: pending.command,
                },
                null,
                2
              ),
            },
          ],
        };
      }

      case "aum_more": {
        const result = await runAum(["MORE"]);
        return {
          content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
        };
      }

      default:
        throw new McpError(ErrorCode.MethodNotFound, `Unknown tool: ${name}`);
    }
  } catch (error) {
    if (error instanceof McpError) {
      throw error;
    }
    const message = error instanceof Error ? error.message : String(error);
    throw new McpError(ErrorCode.InternalError, message);
  }
});

server.setRequestHandler(ListResourcesRequestSchema, async () => {
  return {
    resources: [
      {
        uri: "aum://spec",
        name: "AUM Core Spec",
        description: "The core specification for the AUM command language",
        mimeType: "text/markdown",
      },
      {
        uri: "aum://words",
        name: "AUM Words (Vocabulary)",
        description: "The public vocabulary of AUM words and their definitions",
        mimeType: "text/markdown",
      },
      {
        uri: "aum://grammar",
        name: "AUM Grammar",
        description: "The AUM grammar: surface syntax (EBNF) and rules (Lisp form)",
        mimeType: "text/markdown",
      },
      {
        uri: "aum://resolution",
        name: "AUM Resolution",
        description: "How AUM words are resolved (lookup order)",
        mimeType: "text/markdown",
      },
      {
        uri: "aum://skill",
        name: "AUM SKILL",
        description: "The AUM agent skill rules",
        mimeType: "text/markdown",
      },
    ],
  };
});

server.setRequestHandler(ReadResourceRequestSchema, async (request) => {
  const { uri } = request.params;

  const resourceMap: Record<string, string> = {
    "aum://spec": "spec.md",
    "aum://words": "words.md",
    "aum://grammar": "grammar.md",
    "aum://resolution": "resolution.md",
    "aum://skill": "../SKILL.md",
  };

  const filename = resourceMap[uri];
  if (!filename) {
    throw new McpError(ErrorCode.InvalidRequest, `Unknown resource: ${uri}`);
  }

  const content = await readAumDataFile(filename);
  if (content === null) {
    throw new McpError(
      ErrorCode.InternalError,
      `Resource file not found: ${filename}`
    );
  }

  return {
    contents: [
      {
        uri,
        mimeType: "text/markdown",
        text: content,
      },
    ],
  };
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);

  const version = await getAumVersion().catch(() => "unknown");
  console.error(`AUM MCP Server started (aum skill ${version})`);
}

main().catch((error) => {
  console.error("Fatal error:", error);
  process.exit(1);
});
