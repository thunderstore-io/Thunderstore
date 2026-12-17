from django.urls import path

from thunderstore.core.api.experimental.views import FeatureFlagsApiView

urls = [
    path(
        "features/",
        FeatureFlagsApiView.as_view(),
        name="features",
    ),
]
