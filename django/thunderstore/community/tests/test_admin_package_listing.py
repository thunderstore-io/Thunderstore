import json
from unittest.mock import patch

import pytest
from django.test import RequestFactory

from thunderstore.community.admin.package_listing import (
    PackageListingAdmin,
    approve_listing,
    reject_listing,
    resend_analytics_events,
)
from thunderstore.community.consts import PackageListingReviewStatus
from thunderstore.community.factories import PackageListingFactory
from thunderstore.community.models import Community, PackageListing
from thunderstore.core.factories import UserFactory
from thunderstore.repository.factories import NamespaceFactory
from thunderstore.repository.models import Package, Team


@pytest.mark.django_db
def test_admin_package_listing_approve_listing(
    team: Team, community: Community
) -> None:
    listings = [
        PackageListing.objects.create(
            community=community,
            package=Package.objects.create(
                owner=team,
                name=f"TestPackage{i}",
                namespace=NamespaceFactory.create(team=team),
            ),
            review_status=PackageListingReviewStatus.unreviewed,
        )
        for i in range(5)
    ]

    request = RequestFactory().get("/")
    request.user = UserFactory()
    request.user.is_staff = True

    modeladmin = PackageListingAdmin(PackageListing, None)
    approve_listing(modeladmin, request, PackageListing.objects.all())

    for entry in listings:
        entry.refresh_from_db()
        assert entry.review_status == PackageListingReviewStatus.approved


@pytest.mark.django_db
def test_admin_package_listing_reject_listing(team: Team, community: Community) -> None:
    listings = [
        PackageListing.objects.create(
            community=community,
            package=Package.objects.create(
                owner=team,
                name=f"TestPackage{i}",
                namespace=NamespaceFactory.create(team=team),
            ),
            review_status=PackageListingReviewStatus.unreviewed,
        )
        for i in range(5)
    ]

    request = RequestFactory().get("/")
    request.user = UserFactory()
    request.user.is_staff = True

    modeladmin = PackageListingAdmin(PackageListing, None)
    reject_listing(modeladmin, request, PackageListing.objects.all())

    for entry in listings:
        entry.refresh_from_db()
        assert entry.review_status == PackageListingReviewStatus.rejected


@pytest.mark.django_db
def test_admin_package_listing_resend_analytics_events(
    django_capture_on_commit_callbacks,
) -> None:
    listings = [PackageListingFactory() for _ in range(2)]
    modeladmin = PackageListingAdmin(PackageListing, None)

    with patch("thunderstore.ts_analytics.signals.send_kafka_message") as mock:
        with django_capture_on_commit_callbacks(execute=True):
            resend_analytics_events(modeladmin, None, PackageListing.objects.all())

    emitted_ids = {
        json.loads(call.kwargs["payload_string"])["id"]
        for call in mock.delay.call_args_list
    }
    assert emitted_ids == {listing.pk for listing in listings}


@pytest.mark.django_db
def test_admin_package_listing_readonly_fields(
    active_package_listing: PackageListing,
) -> None:
    modeladmin = PackageListingAdmin(PackageListing, None)
    assert modeladmin.get_readonly_fields(None, None) == []
    assert (
        modeladmin.get_readonly_fields(None, active_package_listing)
        == PackageListingAdmin.readonly_fields
    )
