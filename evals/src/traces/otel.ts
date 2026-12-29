/**
 * OpenTelemetry span export (optional)
 */

import type { EvalResult } from '../types.js';

let otelApi: typeof import('@opentelemetry/api') | null = null;
let tracer: ReturnType<typeof import('@opentelemetry/api').trace.getTracer> | null = null;

/** Initialize OTEL if available and OTEL_EXPORTER_OTLP_ENDPOINT is set */
export async function initOtel(): Promise<boolean> {
  if (!process.env.OTEL_EXPORTER_OTLP_ENDPOINT) {
    return false;
  }

  try {
    otelApi = await import('@opentelemetry/api');
    const { NodeTracerProvider } = await import('@opentelemetry/sdk-trace-node');
    const { OTLPTraceExporter } = await import('@opentelemetry/exporter-trace-otlp-http');
    const { BatchSpanProcessor } = await import('@opentelemetry/sdk-trace-node');

    const provider = new NodeTracerProvider();
    const exporter = new OTLPTraceExporter({
      url: process.env.OTEL_EXPORTER_OTLP_ENDPOINT,
      headers: process.env.OTEL_EXPORTER_OTLP_HEADERS
        ? Object.fromEntries(
            process.env.OTEL_EXPORTER_OTLP_HEADERS.split(',').map(h => {
              const [k, v] = h.split('=');
              return [k.trim(), v.trim()];
            })
          )
        : undefined,
    });

    provider.addSpanProcessor(new BatchSpanProcessor(exporter));
    provider.register();

    tracer = otelApi.trace.getTracer('aum-evals', '0.1.0');
    return true;
  } catch {
    return false;
  }
}

/** Record an eval result as an OTEL span */
export function recordSpan(result: EvalResult): void {
  if (!tracer || !otelApi) return;

  const span = tracer.startSpan('aum.eval', {
    attributes: {
      'aum.case_id': result.case.id,
      'aum.input': result.case.input,
      'aum.model': result.response.model,
      'aum.provider': result.response.provider,
      'aum.latency_ms': result.response.latencyMs,
      'aum.prompt_tokens': result.response.usage.promptTokens,
      'aum.completion_tokens': result.response.usage.completionTokens,
      'aum.passed': result.score.passed,
      'aum.action_match': result.score.actionMatch,
    },
    startTime: new Date(result.timestamp),
  });

  if (!result.score.passed) {
    span.setStatus({ code: otelApi.SpanStatusCode.ERROR, message: result.score.details });
  }

  span.end(new Date(Date.parse(result.timestamp) + result.response.latencyMs));
}

/** Flush and shutdown OTEL */
export async function shutdownOtel(): Promise<void> {
  if (!otelApi) return;
  
  try {
    const provider = otelApi.trace.getTracerProvider();
    if ('shutdown' in provider) {
      await (provider as { shutdown: () => Promise<void> }).shutdown();
    }
  } catch {
    // Ignore shutdown errors
  }
}
