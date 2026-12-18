import json
from typing import Any, Dict

import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
@pytest.mark.parametrize(
    "flags",
    (
        {},
        {"EXAMPLE_FLAG_ENABLED": False},
        {"ENABLED": True, "COUNT": 1, "RATIO": 0.25, "VARIANT": "blue"},
    ),
)
def test_feature_flags_api_returns_flags(
    api_client: APIClient,
    settings: Any,
    flags: Dict[str, Any],
) -> None:
    settings.FEATURE_FLAGS = flags

    response = api_client.get(reverse("api:experimental:features"))

    assert response.status_code == 200
    assert json.dumps(response.json()) == json.dumps(flags)
    assert response["Cache-Control"] == "public, max-age=60"


@pytest.mark.django_db
def test_feature_flags_api_url(api_client: APIClient) -> None:
    assert reverse("api:experimental:features") == "/api/experimental/features/"
