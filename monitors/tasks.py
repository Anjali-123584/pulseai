import requests
from django.utils import timezone
from django.core.mail import send_mail
from .models import Monitor, PingLog
from .utils import diagnose_error_with_ai

def run_all_checks():
    monitors = Monitor.objects.all()
    for monitor in monitors:
        start_time = timezone.now()
        is_up = False
        status_code = None
        error_message = ""
        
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

        end_time = timezone.now()
        response_time_ms = int((end_time - start_time).total_seconds() * 1000)
        
        ai_diagnosis = ""
        if not is_up:
            # Generate Gemini AI Root-Cause Diagnosis using the correct function name
            ai_diagnosis = diagnose_error_with_ai(monitor.url, error_message, status_code)
            
            # Send Automated Alert to Terminal Console
            send_mail(
                subject=f"[PulseAI ALERT] {monitor.name} is DOWN!",
                message=(
                    f"Monitor: {monitor.name}\n"
                    f"URL: {monitor.url}\n"
                    f"Status Code: {status_code}\n"
                    f"Error: {error_message}\n\n"
                    f"Gemini AI Diagnosis:\n{ai_diagnosis}\n\n"
                    f"Timestamp: {timezone.now()}"
                ),
                from_email='alerts@pulseai.local',
                recipient_list=['admin@pulseai.local'],
                fail_silently=True,
            )

        PingLog.objects.create(
            monitor=monitor,
            is_up=is_up,
            status_code=status_code,
            response_time_ms=response_time_ms,
            error_message=error_message,
            ai_diagnosis=ai_diagnosis
        )
    
    return f"Checked {monitors.count()} monitors successfully."