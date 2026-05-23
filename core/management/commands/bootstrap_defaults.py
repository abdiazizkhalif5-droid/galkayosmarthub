from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from core.models import Role


class Command(BaseCommand):
    help = "Create default accounts: admin/admin123, business/business123, citizen/citizen123"

    def handle(self, *args, **options):
        User = get_user_model()
        # Ensure Roles exist
        super_admin_role, _ = Role.objects.get_or_create(role_name="Super Admin", defaults={"permissions_json": {}})
        manager_role, _ = Role.objects.get_or_create(role_name="Manager", defaults={"permissions_json": {}})
        business_role, _ = Role.objects.get_or_create(role_name="Business", defaults={"permissions_json": {}})
        citizen_role, _ = Role.objects.get_or_create(role_name="Citizen", defaults={"permissions_json": {}})

        # Create one initial Super Admin if not exists
        admin, created = User.objects.get_or_create(username="admin", defaults={"email": "admin@example.com"})
        admin.is_superuser = True
        admin.is_staff = True
        admin.role = super_admin_role
        admin.set_password("admin123")
        admin.save()

        self.stdout.write(self.style.SUCCESS("System roles and initial admin ensured."))
