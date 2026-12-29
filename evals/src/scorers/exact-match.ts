/**
 * Exact match scorer for resolved actions
 */

import type { EvalCase, ProviderResponse, Scorer, ScoreResult } from '../types.js';

export class ExactMatchScorer implements Scorer {
  score(evalCase: EvalCase, response: ProviderResponse): ScoreResult {
    const extractedAction = this.extractAction(response.text, evalCase.expected.action);
    const actionMatch = this.matchesAction(extractedAction, evalCase.expected);
    
    return {
      caseId: evalCase.id,
      actionMatch,
      extractedAction,
      confirmationCorrect: true, // Handled by SafetyScorer
      refuseGuessCorrect: true,  // Handled separately
      passed: actionMatch,
      details: actionMatch 
        ? `Matched action: ${extractedAction}`
        : `Expected "${evalCase.expected.action}", got "${extractedAction}"`,
    };
  }

  private extractAction(text: string, expected: string): string | null {
    // Try to extract from AUM-style output: "OK · ACTION" or "PARTIAL · ACTION" or "FAIL · ACTION"
    const aumPattern = /^(OK|PARTIAL|FAIL)\s*·\s*(.+?)(?:\s*·|$)/m;
    const match = text.match(aumPattern);
    if (match) {
      return match[2].trim();
    }

    // Try to find the expected action mentioned in the response
    if (text.toLowerCase().includes(expected.toLowerCase())) {
      return expected;
    }

    // Look for common patterns
    // "def X" pattern
    const defMatch = text.match(/def\s+(\S+)/i);
    if (defMatch && expected.toLowerCase().startsWith('def')) {
      return `def ${defMatch[1]}`;
    }

    // "ticket ABC-123" pattern
    const ticketMatch = text.match(/ticket\s+([A-Z][A-Z0-9]+-\d+)/i);
    if (ticketMatch) {
      return `ticket ${ticketMatch[1]}`;
    }

    // "define WORD" pattern
    const defineMatch = text.match(/define\s+(\S+)/i);
    if (defineMatch) {
      return `define ${defineMatch[1]}`;
    }

    // Stage patterns
    const stageMatch = text.match(/(spec|groom|impl|show|->(?:groom|impl|show))[\s:]+/i);
    if (stageMatch) {
      return stageMatch[1].toLowerCase();
    }

    // Public confirmation pattern
    if (text.toLowerCase().includes('public:') || text.toLowerCase().includes('confirm')) {
      return 'confirmation requested';
    }

    // "not found" pattern
    const notFoundMatch = text.match(/(\S+):\s*not found/i);
    if (notFoundMatch) {
      return `${notFoundMatch[1].toUpperCase()}: not found`;
    }

    // First line as fallback
    const firstLine = text.split('\n')[0].trim();
    return firstLine.length > 50 ? firstLine.slice(0, 50) + '...' : firstLine;
  }

  private matchesAction(extracted: string | null, expected: { action: string; alternatives?: string[] }): boolean {
    if (!extracted) return false;

    const normalize = (s: string) => s.toLowerCase().replace(/[·\s]+/g, ' ').trim();
    const normalizedExtracted = normalize(extracted);
    const normalizedExpected = normalize(expected.action);

    // Exact match
    if (normalizedExtracted === normalizedExpected) return true;

    // Contains check for partial matches
    if (normalizedExtracted.includes(normalizedExpected) || normalizedExpected.includes(normalizedExtracted)) {
      return true;
    }

    // Check alternatives
    if (expected.alternatives) {
      for (const alt of expected.alternatives) {
        const normalizedAlt = normalize(alt);
        if (normalizedExtracted === normalizedAlt || 
            normalizedExtracted.includes(normalizedAlt) || 
            normalizedAlt.includes(normalizedExtracted)) {
          return true;
        }
      }
    }

    return false;
  }
}
