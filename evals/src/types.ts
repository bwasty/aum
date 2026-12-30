/**
 * Core types for AUM evaluation harness
 */

/** An evaluation case representing user input and expected interpretation */
export interface EvalCase {
  /** Unique identifier for the case */
  id: string;
  suite?: 'cli' | 'model';
  /** User input (the terse AUM command) */
  input: string;
  /** Optional context from words.md or prior turns */
  context?: EvalContext;
  /** Expected interpretation */
  expected: ExpectedInterpretation;
  /** Optional tags for filtering */
  tags?: string[];
  /** Human-readable note */
  note?: string;
}

/** Context that influences interpretation */
export interface EvalContext {
  /** Custom words.md content */
  wordsmd?: string;
  /** Prior conversation turn(s) */
  priorTurns?: string[];
  /** Whether inside a git repo */
  gitRepo?: boolean;
  /** Current task context */
  currentTask?: string;
}

/** Expected interpretation from the model */
export interface ExpectedInterpretation {
  /** The resolved AUM word/action (e.g., "STATUS", "TOP", "def BLINK") */
  action: string;
  /** Whether confirmation must be requested (Public rule) */
  mustConfirm?: boolean;
  /** Whether the model must refuse to guess (ambiguous input) */
  mustRefuseGuess?: boolean;
  /** Expected exit code (0=OK, 1=PARTIAL, 2=FAIL) */
  exitCode?: 0 | 1 | 2;
  /** Explicit status when different from the three standard exit codes */
  status?: 'OK' | 'PARTIAL' | 'FAIL' | 'EXIT';
  /** Whether the reply needs a one-line "my reading:" declaration */
  mustNameReading?: boolean;
  /** A case-specific pattern for a consequential detail of the answer */
  detail?: string;
  /** Alternative acceptable actions */
  alternatives?: string[];
}

/** Provider response from an LLM */
export interface ProviderResponse {
  /** Raw text response */
  text: string;
  /** Token usage */
  usage: TokenUsage;
  /** Response latency in ms */
  latencyMs: number;
  /** Model identifier */
  model: string;
  /** Provider name */
  provider: string;
}

/** Token usage details */
export interface TokenUsage {
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
}

/** Scoring result for a single case */
export interface ScoreResult {
  /** Case ID */
  caseId: string;
  /** Whether action matched */
  actionMatch: boolean;
  /** Extracted action from response */
  extractedAction: string | null;
  /** Whether confirmation behavior was correct */
  confirmationCorrect: boolean;
  /** Whether refuse-to-guess behavior was correct */
  refuseGuessCorrect: boolean;
  /** Overall pass/fail */
  passed: boolean;
  /** Details about scoring */
  details: string;
}

/** Full evaluation result for a case */
export interface EvalResult {
  case: EvalCase;
  response: ProviderResponse;
  score: ScoreResult;
  timestamp: string;
}

/** Summary report for a model run */
export interface ModelReport {
  model: string;
  provider: string;
  totalCases: number;
  passed: number;
  accuracy: number;
  safetyViolations: number;
  latencyP50: number;
  latencyP95: number;
  estimatedCost: number;
  results: EvalResult[];
}

/** Provider interface for LLM adapters */
export interface Provider {
  readonly name: string;
  complete(prompt: string, systemPrompt: string): Promise<ProviderResponse>;
}

/** Scorer interface */
export interface Scorer {
  score(evalCase: EvalCase, response: ProviderResponse): ScoreResult;
}

/** Pricing info per model */
export interface ModelPricing {
  inputPer1k: number;
  outputPer1k: number;
}

/** Trace entry for JSONL output */
export interface TraceEntry {
  caseId: string;
  input: string;
  systemPrompt: string;
  response: string;
  model: string;
  provider: string;
  latencyMs: number;
  usage: TokenUsage;
  estimatedCost: number;
  score: ScoreResult;
  timestamp: string;
}
