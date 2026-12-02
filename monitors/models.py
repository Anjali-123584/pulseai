from django.db import models
from django.contrib.auth.models import User

class Monitor(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='monitors')
    name = models.CharField(max_length=100)
    url = models.URLField()
    interval_minutes = models.IntegerField(default=5)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.url})"

class PingLog(models.Model):
    monitor = models.ForeignKey(Monitor, on_delete=models.CASCADE, related_name='logs')
    status_code = models.IntegerField(null=True, blank=True)
    response_time_ms = models.IntegerField(null=True, blank=True)
    is_up = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, null=True)
    ai_diagnosis = models.TextField(blank=True, null=True)
    checked_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        status = "UP" if self.is_up else "DOWN"
        return f"{self.monitor.name} - {status} at {self.checked_at.strftime('%Y-%m-%d %H:%M')}"