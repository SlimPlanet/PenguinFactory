from collections.abc import Generator
from contextlib import contextmanager

import httpx
from opentelemetry import context, propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from .settings import AppSettings


def provider(settings: AppSettings, *, service: str | None = None) -> TracerProvider:
    resource = Resource.create({"service.name": f"penguin-{service or settings.role}"})
    instance = TracerProvider(resource=resource)
    if settings.telemetry.endpoint:
        instance.add_span_processor(BatchSpanProcessor(
            OTLPSpanExporter(endpoint=f"{settings.telemetry.endpoint.rstrip('/')}/v1/traces")
        ))
    return instance


def instrument(client: httpx.AsyncClient, tracer_provider: TracerProvider) -> None:
    HTTPXClientInstrumentor.instrument_client(client, tracer_provider=tracer_provider)


def trace_id() -> str | None:
    span = trace.get_current_span().get_span_context()
    return f"{span.trace_id:032x}" if span.is_valid else None


def current_traceparent() -> str | None:
    headers: dict[str, str] = {}
    propagate.inject(headers)
    return headers.get("traceparent")


@contextmanager
def from_traceparent(value: str | None) -> Generator[None]:
    if value is None:
        yield
        return
    token = context.attach(propagate.extract({"traceparent": value}))
    try:
        yield
    finally:
        context.detach(token)
