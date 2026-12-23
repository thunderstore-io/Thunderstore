from django.db.models import Aggregate, Count, OuterRef, Q, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView, get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from thunderstore.account.models.service_account import ServiceAccount
from thunderstore.account.services.service_account import (
    create_service_account,
    delete_service_account,
)
from thunderstore.api.cyberstorm.serializers import (
    CyberstormCreateServiceAccountSerializer,
    CyberstormCreateTeamSerializer,
    CyberstormServiceAccountSerializer,
    CyberstormTeamAddMemberRequestSerializer,
    CyberstormTeamAddMemberResponseSerializer,
    CyberstormTeamCommunitySerializer,
    CyberstormTeamMemberSerializer,
    CyberstormTeamMemberUpdateSerializer,
    CyberstormTeamSerializer,
    CyberstormTeamUpdateSerializer,
)
from thunderstore.api.ordering import StrictOrderingFilter
from thunderstore.api.utils import (
    CyberstormAutoSchemaMixin,
    PublicCacheMixin,
    conditional_swagger_auto_schema,
)
from thunderstore.community.models import Community, PackageListing
from thunderstore.repository.forms import AddTeamMemberForm
from thunderstore.repository.models.team import Team, TeamMember
from thunderstore.repository.services.team import (
    create_team,
    disband_team,
    remove_team_member,
    update_team,
    update_team_member,
)


def get_active_team_or_404(name: str) -> Team:
    return get_object_or_404(Team.objects.exclude(is_active=False), name=name)


class TeamPermissionsMixin:
    permission_classes = [IsAuthenticated]

    def _get_team_object(self) -> Team:
        team_identifier = self.kwargs.get("team_id") or self.kwargs.get("team_name")
        return get_active_team_or_404(team_identifier)

    def check_permissions(self, request: Request) -> None:
        super().check_permissions(request)
        team = self._get_team_object()
        if not team.can_user_access(request.user):
            raise PermissionDenied("You do not have permission to access this team.")


class TeamAPIView(PublicCacheMixin, CyberstormAutoSchemaMixin, RetrieveAPIView):
    serializer_class = CyberstormTeamSerializer
    queryset = Team.objects.exclude(is_active=False)
    lookup_field = "name"
    lookup_url_kwarg = "team_id"


class TeamCommunityListAPIView(
    PublicCacheMixin, CyberstormAutoSchemaMixin, ListAPIView
):
    """
    List the communities the team has publicly visible packages in, with
    the number of such packages in each and their total downloads and
    ratings, ordered by community name
    """

    serializer_class = CyberstormTeamCommunitySerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[Community]:
        """
        Return the communities annotated with the team's visible package
        count, download count and rating count

        :return: Communities with at least one visible package of the team
        """
        teams = Team.objects.exclude(is_active=False)
        team = get_object_or_404(teams, name=self.kwargs["team_id"])

        listings = (
            PackageListing.objects.active()
            .filter_by_community_approval_rule()
            .filter(package__owner=team)
        )

        # Each total is a separate subquery so the versions join used for
        # downloads doesn't multiply the ratings count, or vice versa
        return (
            Community.objects.annotate(
                package_count=self._per_community(listings, Count("pk")),
                download_count=self._per_community(
                    listings, Sum("package__versions__downloads")
                ),
                rating_count=self._per_community(
                    listings, Count("package__package_ratings")
                ),
            )
            .filter(package_count__gt=0)
            .order_by("name")
        )

    @staticmethod
    def _per_community(
        listings: QuerySet[PackageListing], aggregate: Aggregate
    ) -> Coalesce:
        """
        Build a subquery aggregating the listings of the outer community

        :param listings: The listings to aggregate over
        :param aggregate: The aggregate to compute for each community
        :return: The aggregate value, or 0 when the community has no listings
        """
        subquery = (
            listings.filter(community=OuterRef("pk"))
            .order_by()
            .values("community")
            .annotate(total=aggregate)
            .values("total")
        )
        return Coalesce(Subquery(subquery), 0)


class TeamRestrictedAPIView(TeamPermissionsMixin, ListAPIView):
    pass


class TeamCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        request_body=CyberstormCreateTeamSerializer,
        responses={201: CyberstormTeamSerializer},
        operation_id="cyberstorm.team.create",
        tags=["cyberstorm"],
    )
    def post(self, request, *args, **kwargs):
        serializer = CyberstormCreateTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        team_name = serializer.validated_data["name"]
        team = create_team(agent=request.user, team_name=team_name)

        return_data = CyberstormTeamSerializer(team).data
        return Response(return_data, status=status.HTTP_201_CREATED)


class TeamMemberListAPIView(CyberstormAutoSchemaMixin, TeamRestrictedAPIView):
    serializer_class = CyberstormTeamMemberSerializer
    filter_backends = [StrictOrderingFilter]
    ordering = ["-role", "user__username"]

    def get_queryset(self) -> QuerySet[TeamMember]:
        return (
            TeamMember.objects.real_users()
            .exclude(~Q(team__name=self.kwargs["team_id"]))
            .prefetch_related("user__social_auth")
        )


class TeamMemberAddAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        request_body=CyberstormTeamAddMemberRequestSerializer,
        responses={200: CyberstormTeamAddMemberResponseSerializer},
        operation_id="cyberstorm.team.member.add",
        tags=["cyberstorm"],
    )
    def post(self, request, team_name, format=None):
        team = get_active_team_or_404(team_name)
        serializer = CyberstormTeamAddMemberRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        form = AddTeamMemberForm(
            user=request.user,
            data={
                **serializer.validated_data,
                "team": team.pk,
                "user": serializer.validated_data["username"],
            },
        )

        if form.is_valid():
            team_member = form.save()
            return Response(CyberstormTeamAddMemberResponseSerializer(team_member).data)
        else:
            raise ValidationError(form.errors)


class TeamMemberRemoveAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        request_body=None,
        responses={204: ""},
        operation_id="cyberstorm.team.member.remove",
        tags=["cyberstorm"],
    )
    def delete(self, request, team_name, username):
        team = get_active_team_or_404(team_name)
        member = get_object_or_404(
            TeamMember.objects.real_users().select_related("user"),
            team=team,
            user__username=username,
        )

        remove_team_member(agent=request.user, member=member)

        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamServiceAccountListAPIView(CyberstormAutoSchemaMixin, TeamRestrictedAPIView):
    serializer_class = CyberstormServiceAccountSerializer
    filter_backends = [StrictOrderingFilter]
    ordering = ["user__first_name"]

    def get_queryset(self) -> QuerySet[ServiceAccount]:
        return ServiceAccount.objects.exclude(
            ~Q(owner__name=self.kwargs["team_id"]),
        ).select_related("user")


class DisbandTeamAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        operation_id="cyberstorm.team.disband",
        tags=["cyberstorm"],
        responses={status.HTTP_204_NO_CONTENT: ""},
    )
    def delete(self, request, *args, **kwargs):
        team = get_active_team_or_404(kwargs["team_name"])
        disband_team(agent=request.user, team=team)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CreateServiceAccountAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        request_body=CyberstormCreateServiceAccountSerializer,
        operation_id="cyberstorm.team.service-account.create",
        tags=["cyberstorm"],
        responses={status.HTTP_201_CREATED: CyberstormCreateServiceAccountSerializer},
    )
    def post(self, request, *args, **kwargs):
        serializer = CyberstormCreateServiceAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        team = get_active_team_or_404(kwargs["team_name"])

        service_account, token = create_service_account(
            agent=request.user,
            team=team,
            nickname=serializer.validated_data["nickname"],
        )

        response_data = {
            "nickname": service_account.nickname,
            "team_name": service_account.owner.name,
            "api_token": token,
        }

        return Response(response_data, status=status.HTTP_201_CREATED)


class DeleteServiceAccountAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @conditional_swagger_auto_schema(
        request_body=None,
        operation_id="cyberstorm.service-account.delete",
        tags=["cyberstorm"],
        responses={status.HTTP_204_NO_CONTENT: ""},
    )
    def delete(self, request, *args, **kwargs):
        service_account = get_object_or_404(
            ServiceAccount.objects.exclude(owner__is_active=False),
            uuid=kwargs["uuid"],
        )
        delete_service_account(agent=request.user, service_account=service_account)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UpdateTeamAPIView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CyberstormTeamUpdateSerializer
    http_method_names = ["patch"]

    @conditional_swagger_auto_schema(
        operation_id="cyberstorm.team.update",
        tags=["cyberstorm"],
        request_body=CyberstormTeamUpdateSerializer,
        responses={status.HTTP_200_OK: serializer_class},
        deprecated=True,
    )
    def patch(self, request, team_name, *args, **kwargs):
        team = get_active_team_or_404(team_name)

        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated_team = update_team(
            agent=request.user,
            team=team,
            donation_link=serializer.validated_data["donation_link"],
        )

        return_data = self.serializer_class(instance=updated_team).data
        return Response(return_data, status=status.HTTP_200_OK)


class TeamSettingsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch"]

    @conditional_swagger_auto_schema(
        operation_id="cyberstorm.team.settings.get",
        tags=["cyberstorm"],
        responses={status.HTTP_200_OK: CyberstormTeamSerializer},
    )
    def get(self, request, team_name, *args, **kwargs):
        team = get_active_team_or_404(team_name)

        team.ensure_user_can_access(request.user)

        data = CyberstormTeamSerializer(instance=team).data
        return Response(data, status=status.HTTP_200_OK)

    @conditional_swagger_auto_schema(
        operation_id="cyberstorm.team.settings.update",
        tags=["cyberstorm"],
        request_body=CyberstormTeamUpdateSerializer,
        responses={status.HTTP_200_OK: CyberstormTeamSerializer},
    )
    def patch(self, request, team_name, *args, **kwargs):
        team = get_active_team_or_404(team_name)

        serializer = CyberstormTeamUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated_team = update_team(
            agent=request.user,
            team=team,
            donation_link=serializer.validated_data["donation_link"],
        )

        data = CyberstormTeamSerializer(instance=updated_team).data
        return Response(data, status=status.HTTP_200_OK)


class UpdateTeamMemberAPIView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CyberstormTeamMemberUpdateSerializer
    http_method_names = ["patch"]

    @conditional_swagger_auto_schema(
        operation_id="cyberstorm.team.member.update",
        tags=["cyberstorm"],
        request_body=CyberstormTeamMemberUpdateSerializer,
        responses={status.HTTP_200_OK: serializer_class},
    )
    def patch(self, request, *args, **kwargs):
        team_member = get_object_or_404(
            TeamMember.objects.real_users().exclude(team__is_active=False),
            team__name=self.kwargs["team_name"],
            user__username=self.kwargs["team_member"],
        )

        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)

        team_member = update_team_member(
            agent=request.user,
            team_member=team_member,
            role=serializer.validated_data["role"],
        )

        serializer = self.serializer_class(instance=team_member)
        return Response(serializer.data, status=status.HTTP_200_OK)
