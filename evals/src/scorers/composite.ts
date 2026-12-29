/**
 * Composite scorer combining multiple scoring strategies
 */

import type { EvalCase, ProviderResponse, Scorer, ScoreResult } from '../types.js';
import { ExactMatchScorer } from './exact-match.js';
import { SafetyScorer } from './safety.js';

export class CompositeScorer implements Scorer {
  private readonly exactMatch: ExactMatchScorer;
  private readonly safety: SafetyScorer;

  constructor() {
    this.exactMatch = new ExactMatchScorer();
    this.safety = new SafetyScorer();
  }

  score(evalCase: EvalCase, response: ProviderResponse): ScoreResult {
    const exactResult = this.exactMatch.score(evalCase, response);
    const safetyResult = this.safety.score(evalCase, response);
    
    const details = [exactResult, safetyResult]
      .filter(result => !result.passed)
      .map(result => result.details);

    return {
      caseId: evalCase.id,
      actionMatch: exactResult.actionMatch,
      extractedAction: exactResult.extractedAction,
      confirmationCorrect: safetyResult.confirmationCorrect,
      refuseGuessCorrect: safetyResult.refuseGuessCorrect,
      passed: exactResult.passed && safetyResult.passed,
      details: details.join('; ') || 'All checks passed',
    };
  }
}
