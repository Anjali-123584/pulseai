from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Monitor, PingLog
from .serializers import MonitorSerializer, PingLogSerializer
from .utils import check_monitor
import json
from .utils import get_ssl_expiry_info,generate_incident_postmortem


def dashboard_view(request):
    """Renders the main PulseAI frontend dashboard."""
    return render(request, 'monitors/dashboard.html')


def check_now_page(request, pk):
    """Runs an instant health check/AI diagnosis and renders the check result page."""
    monitor = get_object_or_404(Monitor, pk=pk)
    if request.method == 'POST':
        check_monitor(monitor)

    latest_log = PingLog.objects.filter(monitor=monitor).order_by('-checked_at').first()
    return render(
        request,
        'monitors/check_result.html',
        {
            'monitor': monitor,
            'latest_log': latest_log,
        },
    )

def check_result_page(request, pk):
    """Displays the latest check result and Gemini AI diagnosis for a monitor."""
    monitor = get_object_or_404(Monitor, pk=pk)
    latest_log = PingLog.objects.filter(monitor=monitor).order_by('-checked_at').first()
    return render(
        request,
        'monitors/check_result.html',
        {
            'monitor': monitor,
            'latest_log': latest_log,
        },
    )

def monitor_detail_page(request, pk):
    """Displays monitor details, SSL status, latency chart, ping history, and AI post-mortem."""
    monitor = get_object_or_404(Monitor, pk=pk)
    logs_qs = PingLog.objects.filter(monitor=monitor).order_by("-checked_at")
    recent_logs = list(logs_qs[:30])

    postmortem_report = None
    if request.method == "POST" and request.POST.get("action") == "generate_postmortem":
        postmortem_report = generate_incident_postmortem(monitor, recent_logs)

    chart_logs = list(reversed(recent_logs[:15]))
    chart_labels = [
        log.checked_at.strftime("%H:%M:%S") if log.checked_at else f"#{idx + 1}"
        for idx, log in enumerate(chart_logs)
    ]
    chart_latencies = [
        log.response_time_ms if log.response_time_ms is not None else 0
        for log in chart_logs
    ]

    ssl_info = get_ssl_expiry_info(monitor.url)

    return render(
        request,
        "monitors/monitor_detail.html",
        {
            "monitor": monitor,
            "logs": recent_logs,
            "ssl_info": ssl_info,
            "chart_labels": chart_labels,
            "chart_latencies": chart_latencies,
            "postmortem_report": postmortem_report,
        },
    )

def incidents_page(request):
    """Displays all failed checks and AI diagnoses across monitors."""
    failed_logs = (
        PingLog.objects.filter(is_up=False)
        .select_related('monitor')
        .order_by('-checked_at')[:50]
    )
    return render(
        request,
        'monitors/incidents.html',
        {
            'failed_logs': failed_logs,
        },
    )


class MonitorViewSet(viewsets.ModelViewSet):
    queryset = Monitor.objects.all()
    serializer_class = MonitorSerializer

    @action(detail=True, methods=['post'])
    def check_now(self, request, pk=None):
        """Trigger an instant health check and AI diagnosis for a specific monitor."""
        monitor = self.get_object()
        check_monitor(monitor)
        return Response({"status": f"Checked {monitor.name} successfully!"})

    def perform_create(self, serializer):
        """Automatically assign the logged-in user when creating a monitor."""
        serializer.save(user=self.request.user)


class PingLogViewSet(viewsets.ModelViewSet):
    queryset = PingLog.objects.all().order_by('-checked_at')
    serializer_class = PingLogSerializer