"""OpenTelemetry spans for model calls, tool calls and gates. Off unless configured."""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor, SpanExporter

_configured = False


def configure_tracing(exporter: SpanExporter | None = None, *, console: bool = False) -> None:
    """Install a tracer provider once. With no exporter and console=False, spans go nowhere."""
    global _configured  # noqa: PLW0603 - OpenTelemetry's provider is process-global anyway
    if _configured:
        return
    provider = TracerProvider()
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    if console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _configured = True


def tracer() -> trace.Tracer:
    return trace.get_tracer("patchgate")
