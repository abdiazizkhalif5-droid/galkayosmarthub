from django.core.management.base import BaseCommand
from core.models import Grade

class Command(BaseCommand):
    help = "Bootstrap tax grades"

    def handle(self, *args, **options):
        grades = [
            {"name": "A", "min_income": 1001, "max_income": 9999999, "tax_amount": 1000, "description": "Large Business"},
            {"name": "B", "min_income": 500, "max_income": 1000, "tax_amount": 500, "description": "Medium Business"},
            {"name": "C", "min_income": 200, "max_income": 499, "tax_amount": 250, "description": "Small Business"},
            {"name": "D", "min_income": 0, "max_income": 199, "tax_amount": 100, "description": "Very Small Business"},
        ]

        for g in grades:
            Grade.objects.update_or_create(name=g["name"], defaults=g)

        self.stdout.write(self.style.SUCCESS("Tax grades bootstrapped successfully."))
