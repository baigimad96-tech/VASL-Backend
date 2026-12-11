import json
from pathlib import Path, PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime
from django.utils import timezone

from catalog.models import Branch, Business, Category, Enquiry, Product, Slide


class Command(BaseCommand):
    help = "Import the existing frontend db.json content and image assets."

    def add_arguments(self, parser):
        parser.add_argument(
            "json_file",
            nargs="?",
            type=Path,
            help="Path to db.json (defaults to the sibling frontend project).",
        )

    def handle(self, *args, **options):
        project_root = Path(__file__).resolve().parents[4]
        frontend_root = project_root / "VASL-Designer-Lounge"
        json_file = options["json_file"] or frontend_root / "db.json"
        if not json_file.is_file():
            raise CommandError(f"Could not find db.json at {json_file}")

        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Could not read {json_file}: {exc}") from exc

        image_root = frontend_root / "public" / "images" / "vasl"
        counts = {}
        business_data = data.get("business")
        if business_data:
            branch_data = business_data.pop("branches", [])
            fields = {
                "altAddress": "alt_address",
                "openingHours": "opening_hours",
                "mapsUrl": "maps_url",
                "reviewCount": "review_count",
            }
            defaults = {fields.get(key, key): value for key, value in business_data.items()}
            business, _ = Business.objects.update_or_create(pk=1, defaults=defaults)
            for branch in branch_data:
                Branch.objects.update_or_create(
                    id=branch["id"],
                    defaults={
                        "business": business,
                        "name": branch["name"],
                        "address": branch["address"],
                        "maps_url": branch.get("mapsUrl", ""),
                    },
                )
            counts["business/branches"] = 1 + len(branch_data)

        for key, model, image_key, folder in (
            ("slides", Slide, "image", "slides"),
            ("categories", Category, "image", "categories"),
            ("products", Product, "imageUrl", "products"),
        ):
            items = data.get(key, [])
            for item in items:
                item = dict(item)
                legacy_image = item.pop(image_key, None)
                if key == "products":
                    item.pop("image", None)
                if key == "slides":
                    item["title_line1"] = item.pop("titleLine1", "")
                    item["title_line2"] = item.pop("titleLine2", "")
                    item["cta_label"] = item.pop("ctaLabel", "")
                    item["cta_to"] = item.pop("ctaTo", "")
                record, _ = model.objects.update_or_create(id=item["id"], defaults=item)
                if legacy_image:
                    record.image.name = self.import_image(legacy_image, folder, image_root)
                    record.save(update_fields=["image"])
            counts[key] = len(items)

        for item in data.get("enquiries", []):
            created_at = parse_datetime(item.get("createdAt", ""))
            Enquiry.objects.update_or_create(
                pk=item["id"],
                defaults={
                    "name": item["name"],
                    "email": item["email"],
                    "phone": item.get("phone", ""),
                    "message": item["message"],
                    "created_at": created_at or timezone.now(),
                },
            )
        counts["enquiries"] = len(data.get("enquiries", []))
        summary = ", ".join(f"{key}: {value}" for key, value in counts.items())
        self.stdout.write(self.style.SUCCESS(f"Imported db.json ({summary})."))

    def import_image(self, image_url, folder, image_root):
        prefix = "/images/vasl/"
        if not isinstance(image_url, str) or not image_url.startswith(prefix):
            raise CommandError(f"Unsupported image path: {image_url!r}")
        relative = PurePosixPath(image_url[len(prefix):])
        if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
            raise CommandError(f"Invalid image path: {image_url!r}")
        source = image_root.joinpath(*relative.parts)
        if not source.is_file():
            raise CommandError(f"Image file referenced by db.json does not exist: {source}")

        storage_path = PurePosixPath("vasl", folder, relative.name).as_posix()
        if not default_storage.exists(storage_path):
            storage_path = default_storage.save(
                storage_path,
                ContentFile(source.read_bytes()),
            )
        return storage_path
