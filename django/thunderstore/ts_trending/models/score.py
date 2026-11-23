from django.db import models


class ListingScore(models.Model):
    score = models.FloatField()
    datetime_computed = models.DateTimeField()

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return f"{self.listing}: {self.score}"


class TrendingScore(ListingScore):
    listing = models.OneToOneField(
        "community.PackageListing",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="trending_score",
    )


class NewAndTrendingScore(ListingScore):
    listing = models.OneToOneField(
        "community.PackageListing",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="new_and_trending_score",
    )
