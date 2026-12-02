from rest_framework import serializers
from .models import Monitor, PingLog

class PingLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = PingLog
        fields = '__all__'

class MonitorSerializer(serializers.ModelSerializer):
    logs = PingLogSerializer(many=True, read_only=True)
    
    # Change URLField to CharField so it accepts inputs like "github.com" without crashing
    url = serializers.CharField()

    class Meta:
        model = Monitor
        fields = '__all__'
        read_only_fields = ['user']

    def validate_url(self, value):
        """Automatically prepend https:// if the user omits the protocol scheme."""
        if value and not value.startswith(('http://', 'https://')):
            value = 'https://' + value
        return value