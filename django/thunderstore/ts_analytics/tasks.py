from typing import List, Optional

from celery import shared_task
from django.db import transaction

from thunderstore.community.models import PackageListing
from thunderstore.core.settings import CeleryQueues
from thunderstore.ts_analytics.kafka import get_kafka_client


@shared_task(
    queue=CeleryQueues.Analytics,
    name="thunderstore.ts_analytics.tasks.send_kafka_message",
    ignore_result=True,
)
def send_kafka_message(topic: str, payload_string: str, key: Optional[str] = None):
    client = get_kafka_client()
    client._send_string(topic=topic, payload_string=payload_string, key=key)


@shared_task(
    queue=CeleryQueues.BackgroundTask,
    name="thunderstore.ts_analytics.tasks.emit_package_listing_events",
    ignore_result=True,
)
def emit_package_listing_events(listing_ids: List[int]) -> None:
    from thunderstore.ts_analytics.signals import emit_package_listing_updates

    with transaction.atomic():
        emit_package_listing_updates(PackageListing.objects.filter(pk__in=listing_ids))
