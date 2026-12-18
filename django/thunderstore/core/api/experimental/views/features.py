from django.conf import settings
from django.http import HttpResponse
from drf_yasg.utils import swagger_auto_schema  # type: ignore
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from thunderstore.api.utils import PublicCacheMixin
from thunderstore.core.api.experimental.serializers import (
    FeatureFlagsResponseSerializer,
)


class FeatureFlagsApiView(PublicCacheMixin, APIView):

    cache_max_age = 60

    @swagger_auto_schema(
        operation_id="experimental.features",
        responses={200: FeatureFlagsResponseSerializer()},
        tags=["experimental"],
    )
    def get(self, request: Request) -> HttpResponse:
        return Response(FeatureFlagsResponseSerializer(settings.FEATURE_FLAGS).data)
