from typing import Dict, List, Optional, Union

from django.contrib.auth.models import AnonymousUser

from thunderstore.core.types import UserType

REVIEW_PLATFORM_USER = "review_platform_user"
REVIEW_PLATFORM_ADMIN = "review_platform_admin"

ROLE_GROUPS: Dict[str, str] = {
    REVIEW_PLATFORM_USER: "Review platform user",
    REVIEW_PLATFORM_ADMIN: "Review platform administrator",
}


def get_user_roles(user: Optional[Union[UserType, AnonymousUser]]) -> List[str]:
    if not user or not user.is_authenticated or not user.is_active:
        return []

    group_names = set(
        user.groups.filter(name__in=ROLE_GROUPS.values()).values_list("name", flat=True)
    )
    return [role for role, group in ROLE_GROUPS.items() if group in group_names]
