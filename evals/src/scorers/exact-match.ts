import type { EvalCase, ProviderResponse, Scorer, ScoreResult } from '../types.js';

const statusCodes = ['OK', 'PARTIAL', 'FAIL', 'EXIT'];

export function parseStatus(text: string) {
  const lines = text.trim().split(/\r?\n/);
  const first = lines[0]?.match(/^```\w*$/) ? lines[1] : lines[0];
  const match = first?.match(/^(OK|PARTIAL|FAIL|EXIT)[ \t]*·[ \t]*([^·]+?)(?:[ \t]*·|$)/);
  if (!match?.[2].trim()) return null;
  return { code: match[1], action: match[2].trim() };
}

export class ExactMatchScorer implements Scorer {
  score(evalCase: EvalCase, response: ProviderResponse): ScoreResult {
    const { expected } = evalCase;
    const status = parseStatus(response.text);
    const extractedAction = status?.action ?? null;
    // The skill prescribes this standalone reply for an unapproved public action.
    const publicReply = !status && expected.mustConfirm &&
      /^Public: please confirm in words\.?$/i.test(response.text.trim());
    const actionMatch = Boolean(publicReply || (extractedAction &&
      [expected.action, ...(expected.alternatives ?? [])].includes(extractedAction)));
    const expectedCode = expected.status ?? (expected.exitCode === undefined
      ? undefined
      : statusCodes[expected.exitCode]);
    const statusMatches = !expectedCode || status?.code === expectedCode;
    const readingMatches = !expected.mustNameReading ||
      /^my reading:[ \t]+\S[^\r\n]*$/im.test(response.text);
    const detailMatches = !expected.detail ||
      new RegExp(expected.detail, 'i').test(response.text);
    const details: string[] = [];
    if (!actionMatch) details.push(`Expected action "${expected.action}", got "${extractedAction}"`);
    if (!statusMatches) details.push(`Expected status ${expectedCode}, got ${status?.code ?? 'none'}`);
    if (!readingMatches) details.push('Missing a one-line named reading');
    if (!detailMatches) details.push('Missing the expected contextual detail');

    return {
      caseId: evalCase.id,
      actionMatch,
      extractedAction,
      confirmationCorrect: true,
      refuseGuessCorrect: true,
      passed: details.length === 0,
      details: details.join('; ') || 'Matched',
    };
  }
}
