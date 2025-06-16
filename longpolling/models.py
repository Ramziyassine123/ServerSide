"""
Models for longpolling app - can be empty since we're reading from JSON
"""
from django.db import models


# No models needed for long polling since we read from alerts.json
# This file can remain empty or contain placeholder models if needed

class LongPollingLog(models.Model):
    """Optional: Log long polling requests for debugging"""
    requested_at = models.DateTimeField(auto_now_add=True)
    alert_index = models.IntegerField()
    client_ip = models.GenericIPAddressField()

    def __str__(self):
        return f"Poll request at {self.requested_at} for alert {self.alert_index}"

    class Meta:
        ordering = ['-requested_at']
