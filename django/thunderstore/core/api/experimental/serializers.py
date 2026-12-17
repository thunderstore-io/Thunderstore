from django.conf import settings
from rest_framework import serializers


class FeatureFlagsResponseSerializer(serializers.Serializer):
    def get_fields(self):
        return {flag: serializers.JSONField() for flag in settings.FEATURE_FLAGS}
