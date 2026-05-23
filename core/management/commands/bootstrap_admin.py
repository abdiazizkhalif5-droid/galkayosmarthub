from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from core.models import Role


class Command(BaseCommand):
    help = "Create or update a default Super Admin user (admin/admin123)"

    def handle(self, *args, **options):
        User = get_user_model()
        role, _ = Role.objects.get_or_create(role_name="Super Admin", defaults={"permissions_json": {}})
        user, created = User.objects.get_or_create(username="admin", defaults={"email": "admin@example.com"})
        user.is_superuser = True
        user.is_staff = True
        user.role = role
        user.set_password("admin123")
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{'Created' if created else 'Updated'} superuser 'admin' with default password."))
