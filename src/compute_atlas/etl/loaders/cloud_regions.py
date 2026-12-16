import csv
from collections.abc import Iterator

from compute_atlas.etl.loaders.base import LoadContext, Loader, locate
from compute_atlas.etl.normalize import clean, to_decimal
from compute_atlas.etl.records import AssetRecord, OrgLink, SourceInfo

PROVIDERS = {
    "aws": (
        "AWS",
        "Amazon",
        SourceInfo(
            name="AWS - Regions list",
            source_url="https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-regions.html",
            license="Public web page (facts only)",
            source_type="provider_page",
            citation="Amazon Web Services, AWS Regions list",
        ),
    ),
    "azure": (
        "Azure",
        "Microsoft",
        SourceInfo(
            name="Microsoft Azure - Regions list",
            source_url="https://learn.microsoft.com/en-us/azure/reliability/regions-list",
            license="Public web page (facts only)",
            source_type="provider_page",
            citation="Microsoft, Azure regions list",
        ),
    ),
    "gcp": (
        "Google Cloud",
        "Google",
        SourceInfo(
            name="Google Cloud - Regions and zones",
            source_url="https://cloud.google.com/compute/docs/regions-zones",
            license="Public web page (facts only)",
            source_type="provider_page",
            citation="Google Cloud, Regions and zones",
        ),
    ),
}


class CloudRegions(Loader):
    key = "cloud-regions"
    description = "Public cloud regions of AWS, Azure and Google Cloud (curated file)"

    def sources(self, ctx: LoadContext) -> list[SourceInfo]:
        return [source for _, _, source in PROVIDERS.values()]

    def extract(self, ctx: LoadContext) -> Iterator[tuple[str, AssetRecord]]:
        path = ctx.settings.data_dir / "cloud_regions.csv"
        with path.open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            provider = row["provider"].strip()
            label, company, source = PROVIDERS[provider]
            code = row["region_code"].strip()
            country = clean(row.get("country_code"))
            city = clean(row.get("city"))
            is_area = bool(city and city.endswith("(area)"))
            place = city.removesuffix("(area)").strip() if city else None

            latitude = to_decimal(row.get("latitude"))
            longitude = to_decimal(row.get("longitude"))
            precision = clean(row.get("coordinate_precision"))
            if latitude is None or longitude is None:
                point = locate(ctx, place, country)
                if point:
                    latitude, longitude = point.latitude, point.longitude
                    precision = "area" if is_area and point.precision == "city" else point.precision

            yield (
                source.name,
                AssetRecord(
                    external_id=f"{provider}:{code}",
                    name=f"{label} {code} - {row['region_name'].strip()}",
                    asset_type="cloud_region",
                    raw=row,
                    country=country,
                    city=None if is_area else place,
                    latitude=latitude,
                    longitude=longitude,
                    coordinate_precision=precision,
                    status="operational",
                    record_url=clean(row.get("source_url")) or source.source_url,
                    organizations=[OrgLink(ctx.orgs.display(company), "provider", "confident")],
                ),
            )
