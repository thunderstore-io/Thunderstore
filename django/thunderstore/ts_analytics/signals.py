from datetime import datetime
from typing import List

from django.db.models import QuerySet
from django.utils import timezone
from pydantic import BaseModel

from thunderstore.community.models import Community, PackageListing
from thunderstore.core.utils import safe_delay_on_commit
from thunderstore.repository.models import Package, PackageVersion
from thunderstore.ts_analytics.kafka import KafkaTopic
from thunderstore.ts_analytics.tasks import send_kafka_message


def _send_kafka_message_on_commit(topic: str, payload: BaseModel):
    safe_delay_on_commit(send_kafka_message, topic=topic, payload_string=payload.json())


class AnalyticsEventPackageUpdate(BaseModel):
    id: int
    is_active: bool
    owner__id: int
    owner__name: str
    namespace__name: str
    name: str
    full_package_name: str
    date_created: datetime
    date_updated: datetime
    is_deprecated: bool


def package_post_save(sender, instance: Package, created, **kwargs):
    payload = AnalyticsEventPackageUpdate(
        id=instance.pk,
        is_active=instance.is_active,
        owner__id=instance.owner.pk,
        owner__name=instance.owner.name,
        namespace__name=instance.namespace.name,
        name=instance.name,
        full_package_name=instance.full_package_name,
        date_created=instance.date_created,
        date_updated=instance.date_updated,
        is_deprecated=instance.is_deprecated,
    )
    _send_kafka_message_on_commit(KafkaTopic.M_PACKAGE_UPDATE_V1, payload)


class AnalyticsEventPackageVersionUpdate(BaseModel):
    id: int
    is_active: bool
    owner__id: int
    owner__name: str
    namespace__name: str
    name: str
    full_version_name: str
    version_number: str
    package__id: int
    date_created: datetime
    file_size: int


def package_version_post_save(sender, instance: PackageVersion, created, **kwargs):
    payload = AnalyticsEventPackageVersionUpdate(
        id=instance.pk,
        is_active=instance.is_active,
        owner__id=instance.owner.pk,
        owner__name=instance.owner.name,
        namespace__name=instance.namespace.name,
        name=instance.name,
        full_version_name=instance.full_version_name,
        version_number=instance.version_number,
        package__id=instance.package.pk,
        date_created=instance.date_created,
        file_size=instance.file_size,
    )
    _send_kafka_message_on_commit(KafkaTopic.M_PACKAGE_VERSION_UPDATE_V1, payload)


class AnalyticsEventPackageListingUpdate(BaseModel):
    id: int
    has_nsfw_content: bool
    package__id: int
    community__id: int
    community__identifier: str
    categories__slug: List[str]
    datetime_created: datetime
    datetime_updated: datetime
    review_status: str


def _build_package_listing_update_event(
    listing: PackageListing, category_slugs: List[str]
) -> AnalyticsEventPackageListingUpdate:
    return AnalyticsEventPackageListingUpdate(
        id=listing.pk,
        has_nsfw_content=listing.has_nsfw_content,
        package__id=listing.package_id,
        community__id=listing.community_id,
        community__identifier=listing.community.identifier,
        categories__slug=category_slugs,
        datetime_created=listing.datetime_created,
        datetime_updated=listing.datetime_updated,
        review_status=listing.review_status,
    )


def package_listing_post_save(sender, instance: PackageListing, created, **kwargs):
    payload = _build_package_listing_update_event(
        instance, list(instance.categories.values_list("slug", flat=True))
    )
    _send_kafka_message_on_commit(KafkaTopic.M_PACKAGE_LISTING_UPDATE_V1, payload)


def emit_package_listing_updates(listings: QuerySet[PackageListing]) -> None:
    """
    Bump datetime_updated and emit a listing event for every listing in the
    queryset.
    """
    listings.update(datetime_updated=timezone.now())
    listings = listings.select_related("community").prefetch_related("categories")
    for listing in listings:
        slugs = [category.slug for category in listing.categories.all()]
        payload = _build_package_listing_update_event(listing, slugs)
        _send_kafka_message_on_commit(KafkaTopic.M_PACKAGE_LISTING_UPDATE_V1, payload)


def package_listing_categories_m2m_changed(
    sender, instance, action, reverse, pk_set, **kwargs
):
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    if action != "post_clear" and not pk_set:
        return

    if reverse:
        listings = PackageListing.objects.filter(pk__in=pk_set or ())
    else:
        listings = [instance]

    for listing in listings:
        listing.save(update_fields=("datetime_updated",))


class AnalyticsEventCommunityUpdate(BaseModel):
    id: int
    identifier: str
    name: str
    datetime_created: datetime
    datetime_updated: datetime


def community_post_save(sender, instance: Community, created, **kwargs):
    payload = AnalyticsEventCommunityUpdate(
        id=instance.pk,
        identifier=instance.identifier,
        name=instance.name,
        datetime_created=instance.datetime_created,
        datetime_updated=instance.datetime_updated,
    )
    _send_kafka_message_on_commit(KafkaTopic.M_COMMUNITY_UPDATE_V1, payload)
