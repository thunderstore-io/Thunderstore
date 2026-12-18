import json

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from thunderstore.account.factories import ServiceAccountFactory
from thunderstore.core.types import UserType
from thunderstore.repository.factories import TeamFactory, TeamMemberFactory
from thunderstore.repository.models.team import Team

User = get_user_model()


@pytest.mark.django_db
def test_team_api_view__for_active_team__returns_data(
    api_client: APIClient,
    team: Team,
):
    response = api_client.get(f"/api/cyberstorm/team/{team.name}/")
    result = response.json()

    assert response.status_code == 200
    assert team.name == result["name"]
    assert team.donation_link == result["donation_link"]


@pytest.mark.django_db
def test_team_api_view__for_nonexisting_team__returns_404(api_client: APIClient):
    response = api_client.get("/api/cyberstorm/team/bad/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_team_api_view__when_fetching_team__is_case_sensitive(
    api_client: APIClient,
):
    TeamFactory(name="RaDTeAm")

    response = api_client.get("/api/cyberstorm/team/RaDTeAm/")
    assert response.status_code == 200

    response = api_client.get("/api/cyberstorm/team/radteam/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_team_api_view__for_inactive_team__returns_404(
    api_client: APIClient,
    team: Team,
):
    team.is_active = False
    team.save()

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_team_membership_permission__for_unauthenticated_user__returns_401(
    api_client: APIClient,
    team: Team,
):
    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")

    assert response.status_code == 401


@pytest.mark.django_db
def test_team_membership_permission__for_nonexisting_team__returns_404(
    api_client: APIClient,
    user: UserType,
):
    api_client.force_authenticate(user)

    response = api_client.get("/api/cyberstorm/team/bad/member/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_team_membership_permission__for_inactive_team__returns_404(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    team.is_active = False
    team.save()
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")

    assert response.status_code == 404


@pytest.mark.django_db
def test_team_membership_permission__for_nonmember__returns_403(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")

    assert response.status_code == 403


@pytest.mark.django_db
def test_team_membership_permission__for_member__returns_200(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    TeamMemberFactory(team=team, user=user)
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")

    assert response.status_code == 200


@pytest.mark.django_db
def test_team_membership_permission__when_fetching_team__is_case_sensitive(
    api_client: APIClient,
    user: UserType,
):
    team = TeamFactory(name="ThunderGods")
    TeamMemberFactory(team=team, user=user)
    api_client.force_authenticate(user)

    response = api_client.get("/api/cyberstorm/team/ThunderGods/member/")
    assert response.status_code == 200

    response = api_client.get("/api/cyberstorm/team/thundergods/member/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_team_member_list_api_view__for_member__returns_only_real_users(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    TeamMemberFactory(team=team, user=user, role="member")
    ServiceAccountFactory(owner=team)
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")
    result = response.json()

    assert len(result) == 1
    assert result[0]["identifier"] == user.id
    assert result[0]["username"] == user.username
    assert result[0]["avatar"] is None
    assert result[0]["role"] == "member"


@pytest.mark.django_db
def test_team_member_list_api_view__for_member__sorts_results(
    api_client: APIClient,
    team: Team,
):
    alice = User.objects.create(username="Alice")
    bob = User.objects.create(username="Bob")
    erin = User.objects.create(username="Erin")
    dan = User.objects.create(username="Dan")
    charlie = User.objects.create(username="Charlie")
    TeamMemberFactory(team=team, user=alice, role="member")
    TeamMemberFactory(team=team, user=bob, role="owner")
    TeamMemberFactory(team=team, user=erin, role="member")
    TeamMemberFactory(team=team, user=dan, role="owner")
    TeamMemberFactory(team=team, user=charlie, role="member")
    api_client.force_authenticate(alice)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/member/")
    result = response.json()

    # Owners alphabetically, then members alphabetically.
    assert len(result) == 5
    assert result[0]["username"] == bob.username
    assert result[1]["username"] == dan.username
    assert result[2]["username"] == alice.username
    assert result[3]["username"] == charlie.username
    assert result[4]["username"] == erin.username


@pytest.mark.django_db
def test_team_service_account_list_api_view__for_member__returns_only_service_accounts(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    TeamMemberFactory(team=team, user=user, role="member")
    sa = ServiceAccountFactory(owner=team)
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/service-account/")
    result = response.json()

    assert len(result) == 1
    assert result[0]["identifier"] == str(sa.uuid)
    assert result[0]["name"] == sa.user.first_name
    assert result[0]["last_used"] is None


@pytest.mark.django_db
def test_team_service_account_list_api_view__for_member__sorts_results(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    bob = User.objects.create(username="Bob", first_name="Bob")
    charlie = User.objects.create(username="Charlie", first_name="Charlie")
    alice = User.objects.create(username="Alice", first_name="Alice")
    ServiceAccountFactory(owner=team, user=bob)
    ServiceAccountFactory(owner=team, user=charlie)
    ServiceAccountFactory(owner=team, user=alice)
    TeamMemberFactory(team=team, user=user, role="member")
    api_client.force_authenticate(user)

    response = api_client.get(f"/api/cyberstorm/team/{team.name}/service-account/")
    result = response.json()

    assert len(result) == 3
    assert result[0]["name"] == alice.first_name
    assert result[1]["name"] == bob.first_name
    assert result[2]["name"] == charlie.first_name


@pytest.mark.django_db
def test_team_member_add_api_view__when_adding_a_member__succeeds(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    team_member = TeamMemberFactory(team=team, role="owner")
    api_client.force_authenticate(team_member.user)

    response = api_client.post(
        f"/api/cyberstorm/team/{team.name}/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response.status_code == 200
    response_json = response.json()
    assert response_json["username"] == user.username
    assert response_json["role"] == "owner"
    assert response_json["team"] == team.name


@pytest.mark.django_db
def test_team_member_add_api_view__when_adding_a_member__fails_because_team_doesnt_exist(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    team_member = TeamMemberFactory(team=team, role="owner")
    api_client.force_authenticate(team_member.user)

    response = api_client.post(
        "/api/cyberstorm/team/FakeTeam/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "No Team matches the given query."


@pytest.mark.django_db
def test_team_member_add_api_view__when_adding_a_member__fails_because_team_is_inactive(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    team_member = TeamMemberFactory(team=team, role="owner")
    team.is_active = False
    team.save()
    api_client.force_authenticate(team_member.user)

    response = api_client.post(
        f"/api/cyberstorm/team/{team.name}/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "No Team matches the given query."
    assert not team.members.filter(user=user).exists()


@pytest.mark.django_db
def test_team_member_add_api_view__when_adding_a_member__fails_because_user_is_already_in_team(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    team_member = TeamMemberFactory(team=team, role="owner")
    api_client.force_authenticate(team_member.user)

    response1 = api_client.post(
        f"/api/cyberstorm/team/{team.name}/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response1.status_code == 200

    response2 = api_client.post(
        f"/api/cyberstorm/team/{team.name}/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response2.status_code == 400
    assert (
        "Team Member with this User and Team already exists."
        in response2.json()["__all__"]
    )


@pytest.mark.django_db
def test_team_member_add_api_view__when_adding_a_member__fails_because_user_is_not_authenticated(
    api_client: APIClient,
    team: Team,
    user: UserType,
):
    response = api_client.post(
        f"/api/cyberstorm/team/{team.name}/member/add/",
        json.dumps({"username": user.username, "role": "owner"}),
        content_type="application/json",
    )

    assert response.status_code == 401
    response_json = response.json()
    assert response_json["detail"] == "Authentication credentials were not provided."
    assert (
        Team.objects.get(pk=team.pk)
        .members.filter(user__username=user.username)
        .count()
        == 0
    )


@pytest.mark.django_db
def test_team_update_succeeds(
    api_client: APIClient,
    user: UserType,
    team: Team,
):
    TeamMemberFactory(team=team, user=user, role="owner")
    api_client.force_authenticate(user)

    new_donation_link = "https://example.com"

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": new_donation_link}),
        content_type="application/json",
    )

    expected_response = {"donation_link": new_donation_link}
    assert response.status_code == 200

    assert response.json() == expected_response
    assert Team.objects.get(pk=team.pk).donation_link == new_donation_link


@pytest.mark.django_db
def test_team_update_succeeds_unset_donation_link(
    api_client: APIClient,
    user: UserType,
    team: Team,
):
    TeamMemberFactory(team=team, user=user, role="owner")
    team.donation_link = "https://example.com"
    team.save()
    api_client.force_authenticate(user)

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": None}),
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json() == {"donation_link": None}
    assert Team.objects.get(pk=team.pk).donation_link is None


@pytest.mark.django_db
def test_team_update_fails_user_not_authenticated(
    api_client: APIClient,
    team: Team,
):
    new_donation_link = "https://example.com"

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": new_donation_link}),
        content_type="application/json",
    )

    expected_response = {"detail": "Authentication credentials were not provided."}

    assert response.status_code == 401
    assert response.json() == expected_response
    assert Team.objects.get(pk=team.pk).donation_link is None


@pytest.mark.django_db
def test_team_update_fails_validation(
    api_client: APIClient,
    user: UserType,
    team: Team,
):
    TeamMemberFactory(team=team, user=user, role="owner")
    api_client.force_authenticate(user)

    new_bad_donation_link = "example.com"

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": new_bad_donation_link}),
        content_type="application/json",
    )

    expected_response = {"donation_link": ["Enter a valid URL."]}

    assert response.status_code == 400
    assert response.json() == expected_response


@pytest.mark.django_db
def test_team_update_fail_user_not_owner(
    api_client: APIClient,
    user: UserType,
    team: Team,
):
    TeamMemberFactory(team=team, user=user, role="member")
    api_client.force_authenticate(user)

    new_donation_link = "https://example.com"

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": new_donation_link}),
        content_type="application/json",
    )

    expected_response = {"non_field_errors": ["Must be an owner to edit team info"]}

    assert response.status_code == 403
    assert response.json() == expected_response
    assert Team.objects.get(pk=team.pk).donation_link is None


@pytest.mark.django_db
def test_team_update_fail_team_does_not_exist(
    api_client: APIClient,
    user: UserType,
):
    api_client.force_authenticate(user)

    new_donation_link = "https://example.com"

    response = api_client.patch(
        "/api/cyberstorm/team/FakeTeam/update/",
        json.dumps({"donation_link": new_donation_link}),
        content_type="application/json",
    )

    expected_response = {"detail": "No Team matches the given query."}

    assert response.status_code == 404
    assert response.json() == expected_response


@pytest.mark.django_db
def test_team_update_fail_user_not_team_member(
    api_client: APIClient,
    user: UserType,
    team: Team,
):
    api_client.force_authenticate(user)

    new_donation_link = "https://example.com"

    response = api_client.patch(
        f"/api/cyberstorm/team/{team.name}/update/",
        json.dumps({"donation_link": new_donation_link}),
        content_type="application/json",
    )

    expected_response = {"non_field_errors": ["Must be a member to access team"]}

    assert response.status_code == 403
    assert response.json() == expected_response


@pytest.mark.django_db
def test_remove_team_member_succeeds(
    api_client: APIClient,
    team_owner: UserType,
    user: UserType,
):
    """An owner removes another member successfully."""

    team = team_owner.team
    team.add_member(user=user, role="member")
    api_client.force_authenticate(team_owner.user)

    url = f"/api/cyberstorm/team/{team.name}/member/{user.username}/remove/"
    response = api_client.delete(url, content_type="application/json")

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not team.members.filter(user=user).exists()


@pytest.mark.django_db
def test_remove_team_member_remove_self(api_client, team_member):
    """A member removes themselves successfully."""

    team = team_member.team
    api_client.force_authenticate(team_member.user)

    url = f"/api/cyberstorm/team/{team.name}/member/{team_member.user.username}/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not team.members.filter(user=team_member.user).exists()


@pytest.mark.django_db
def test_remove_team_member_user_cannot_manage_members(api_client, team_owner, user):
    """Non-owner user tries to remove another member."""

    team = team_owner.team
    team.add_member(user=user, role="member")
    api_client.force_authenticate(user)

    url = f"/api/cyberstorm/team/{team.name}/member/{team_owner.user.username}/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert team.members.filter(user=team_owner.user).exists()


@pytest.mark.django_db
def test_remove_team_member_cannot_remove_last_owner(api_client, team_owner):
    """Owner tries to remove themselves when they are the last owner."""

    team = team_owner.team
    api_client.force_authenticate(team_owner.user)

    url = f"/api/cyberstorm/team/{team.name}/member/{team_owner.user.username}/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert team.members.filter(user=team_owner.user).exists()


@pytest.mark.django_db
def test_remove_team_member_from_another_team(api_client, team_owner, user):
    """An owner tries to remove a member from another team."""

    another_team = Team.objects.create(name="AnotherTeam")
    another_team.add_member(user=user, role="member")
    api_client.force_authenticate(team_owner.user)

    url = f"/api/cyberstorm/team/{another_team.name}/member/{user.username}/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert another_team.members.filter(user=user).exists()


@pytest.mark.django_db
def test_remove_team_member_nonexistent_team(api_client, team_owner, team_member):
    """Removing a member from a team that does not exist."""

    api_client.force_authenticate(team_owner.user)

    url = (
        f"/api/cyberstorm/team/doesnotexist/member/{team_member.user.username}/remove/"
    )
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_remove_team_member_nonexistent_member(api_client, team_owner):
    """Removing a member who does not exist in the team."""

    team = team_owner.team
    api_client.force_authenticate(team_owner.user)

    url = f"/api/cyberstorm/team/{team.name}/member/notarealuser/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_remove_team_member_inactive_team(api_client, team_owner, user):
    """Members of a deactivated team cannot be removed."""

    team = team_owner.team
    team.add_member(user=user, role="member")
    team.is_active = False
    team.save()
    api_client.force_authenticate(team_owner.user)

    url = f"/api/cyberstorm/team/{team.name}/member/{user.username}/remove/"
    response = api_client.delete(url)

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert team.members.filter(user=user).exists()
