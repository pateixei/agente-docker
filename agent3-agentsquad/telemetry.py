"""
Configuração de OpenTelemetry para o Agente 2.
Exporta traces para console e opcionalmente para Azure Application Insights.
"""

import os
import sys
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.resources import Resource


def setup_telemetry() -> trace.Tracer:
    resource = Resource.create({
        "service.name": "agent2-a365-docker",
        "service.version": "1.0.0",
    })

    provider = TracerProvider(resource=resource)

    # Exportar para stderr (visível via docker logs)
    provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter(out=sys.stderr)))

    # Se APPLICATIONINSIGHTS_CONNECTION_STRING estiver definido, exportar para App Insights
    ai_conn_str = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if ai_conn_str:
        from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter
        exporter = AzureMonitorTraceExporter(connection_string=ai_conn_str)
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    return trace.get_tracer("agent2")
