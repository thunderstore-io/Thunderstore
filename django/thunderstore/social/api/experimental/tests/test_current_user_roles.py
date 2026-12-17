import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from thunderstore.account.roles import (
    REVIEW_PLATFORM_ADMIN,
    REVIEW_PLATFORM_USER,
    ROLE_GROUPS,
)
from thunderstore.core.types import UserType

URL = "/api/experimental/current-user/roles/"


@pytest.mark.django_db
def test_api_experimental_current_user_roles__unauthenticated(
    api_client: APIClient,
) -> None:
    response = api_client.get(URL)
    assert response.status_code == 401


@pytest.mark.django_db
def test_api_experimental_current_user_roles__no_roles(
    api_client: APIClient, user: UserType
) -> None:
    api_client.force_authenticate(user)
    response = api_client.get(URL)
    assert response.status_code == 200
    assert response.json() == {"username": user.username, "roles": []}


@pytest.mark.django_db
@pytest.mark.parametrize("role", (REVIEW_PLATFORM_USER, REVIEW_PLATFORM_ADMIN))
def test_api_experimental_current_user_roles__with_role(
    api_client: APIClient, user: UserType, role: str
) -> None:
    group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
    user.groups.add(group)
    api_client.force_authenticate(user)
    response = api_client.get(URL)
    assert response.status_code == 200
    assert response.json() == {"username": user.username, "roles": [role]}
