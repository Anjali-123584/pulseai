import os
import time
import requests
from dotenv import load_dotenv
from google import genai
from django.core.mail import send_mail
from .models import PingLog
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlparse

# Load environment variables from .env
load_dotenv()


def check_monitor(monitor):
    """
    Sends an HTTP request to the monitor's URL, measures response time,
    logs whether it's UP or DOWN, and triggers AI diagnostics + alerts on failure.
    """
    start_time = time.time()
    is_up = False
    status_code = None
    error_message = ""
    ai_diagnosis = ""

    try:
        response = requests.get(monitor.url, timeout=10)
        status_code = response.status_code
        if 200 <= status_code < 400:
            is_up = True
        else:
            error_message = f"HTTP Error Status: {status_code}"
    except requests.exceptions.RequestException as e:
        error_message = str(e)
        status_code = 0

    end_time = time.time()
    response_time_ms = int((end_time - start_time) * 1000)

    if not is_up:
        ai_diagnosis = diagnose_error_with_ai(monitor.url, error_message, status_code)

        send_mail(
            subject=f"[PulseAI ALERT] {monitor.name} is DOWN!",
            message=(
                f"Monitor: {monitor.name}\n"
                f"URL: {monitor.url}\n"
                f"Status Code: {status_code}\n"
                f"Error: {error_message}\n\n"
                f"Gemini AI Diagnosis:\n{ai_diagnosis}\n"
            ),
            from_email="alerts@pulseai.local",
            recipient_list=["admin@pulseai.local"],
            fail_silently=True,
        )

    PingLog.objects.create(
        monitor=monitor,
        status_code=status_code,
        response_time_ms=response_time_ms,
        is_up=is_up,
        error_message=error_message,
        ai_diagnosis=ai_diagnosis,
    )


def diagnose_error_with_ai(url, error_message, status_code):
    """
    Uses Google Gemini AI to analyze the website error and provide a plain-English
    explanation and troubleshooting steps, falling back across models if one is busy.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return "Could not generate AI diagnosis: GEMINI_API_KEY is not set in .env."

    fallback_models = [
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
    ]

    prompt = f"""
    A website monitor for URL '{url}' failed.
    Status Code: {status_code}
    Error Details: {error_message}

    Provide a concise, plain-English explanation of why this likely happened and a 2-sentence troubleshooting guide for a developer. Keep it brief and helpful.
    """

    try:
        client = genai.Client(api_key=api_key)
        last_error = None

        for model_name in fallback_models:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                if response.text:
                    return response.text
            except Exception as e:
                last_error = e
                continue

        return f"Could not generate AI diagnosis: {str(last_error)}"
    except Exception as e:
        return f"Could not generate AI diagnosis: {str(e)}"

def get_ssl_expiry_info(url: str) -> dict:
    """Checks SSL/TLS certificate expiration for an HTTPS URL."""
    parsed = urlparse(url)
    host = parsed.hostname

    if not host:
        return {
            "supported": False,
            "label": "Invalid URL",
            "days_remaining": None,
            "status_type": "neutral",
        }

    if parsed.scheme and parsed.scheme != "https":
        return {
            "supported": False,
            "label": "Not HTTPS (No SSL)",
            "days_remaining": None,
            "status_type": "warning",
        }

    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=5) as sock:
            with context.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()

        not_after = cert.get("notAfter")
        if not not_after:
            return {
                "supported": True,
                "label": "Expiry Unavailable",
                "days_remaining": None,
                "status_type": "neutral",
            }

        expiry_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
            tzinfo=timezone.utc
        )
        now_dt = datetime.now(timezone.utc)
        days_left = (expiry_dt - now_dt).days

        if days_left < 0:
            return {
                "supported": True,
                "label": f"Expired ({abs(days_left)} days ago)",
                "days_remaining": days_left,
                "status_type": "danger",
            }
        if days_left <= 15:
            return {
                "supported": True,
                "label": f"Expires in {days_left} days",
                "days_remaining": days_left,
                "status_type": "warning",
            }
        return {
            "supported": True,
            "label": f"Valid ({days_left} days left)",
            "days_remaining": days_left,
            "status_type": "ok",
        }
    except Exception:
        return {
            "supported": True,
            "label": "SSL Check Failed",
            "days_remaining": None,
            "status_type": "danger",
        }


def generate_incident_postmortem(monitor, logs) -> str:
    """Generates a structured incident post-mortem from recent monitor logs."""
    failure_logs = [
        log
        for log in logs
        if not log.is_up
        or (log.response_time_ms is not None and log.response_time_ms >= 3000)
    ][:8]

    log_lines = []
    for log in failure_logs:
        ts = (
            log.checked_at.strftime("%Y-%m-%d %H:%M:%S")
            if log.checked_at
            else "Unknown time"
        )
        status = "UP" if log.is_up else "DOWN"
        err = log.error_message or "None"
        diag = (log.ai_diagnosis or "").strip().replace("\n", " ")
        log_lines.append(
            f"- [{ts}] Status={status}, HTTP={log.status_code}, "
            f"Latency={log.response_time_ms}ms, Error={err}, Note={diag}"
        )

    logs_context = (
        "\n".join(log_lines)
        if log_lines
        else "No recent failure logs recorded; service appears healthy."
    )

    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        try:
            client = genai.Client(api_key=api_key)
            prompt = (
                f"You are an SRE assistant analyzing website reliability for "
                f"'{monitor.name}' ({monitor.url}).\n"
                f"Based on these recent logs:\n{logs_context}\n\n"
                "Write a concise, structured incident post-mortem with these exact sections:\n"
                "1. Root Cause Summary\n"
                "2. User Impact\n"
                "3. Immediate Fix Steps\n"
                "4. Prevention Checklist"
            )
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            if response and response.text:
                return response.text.strip()
        except Exception:
            pass

    total_failures = sum(1 for log in failure_logs if not log.is_up)
    latest_err = (
        failure_logs[0].error_message
        if failure_logs and failure_logs[0].error_message
        else "HTTP / timeout anomaly"
    )
    return (
        f"1. Root Cause Summary\n"
        f"{monitor.name} ({monitor.url}) recorded {total_failures} recent downtime "
        f"event(s), most recently associated with: {latest_err}.\n\n"
        f"2. User Impact\n"
        f"Visitors attempting to access {monitor.url} during failed checks may have "
        f"experienced timeouts, error pages, or degraded responsiveness.\n\n"
        f"3. Immediate Fix Steps\n"
        f"- Verify web server/application process health and upstream dependencies.\n"
        f"- Check recent deployments, DNS/SSL status, and server resource usage "
        f"(CPU, memory, network).\n\n"
        f"4. Prevention Checklist\n"
        f"- Keep automated check intervals active and configure alert thresholds for "
        f"repeated failures or high latency.\n"
        f"- Add health-check endpoints and graceful error handling for upstream timeouts."
    )