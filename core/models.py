from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator, FileExtensionValidator
from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone


class Role(models.Model):
    role_name = models.CharField(max_length=50, unique=True)
    permissions_json = models.JSONField(default=dict)

    def __str__(self):
        return self.role_name


class User(AbstractUser):
    email = models.EmailField(unique=True)
    role = models.ForeignKey(Role, null=True, blank=True, on_delete=models.SET_NULL)
    email_verified = models.BooleanField(default=False)
    phone = models.CharField(max_length=30, blank=True)
    department = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=[("ACTIVE", "Active"), ("SUSPENDED", "Suspended")], default="ACTIVE")


class Business(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    business_name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    location = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=100, blank=True)
    map_location = models.CharField(max_length=255, blank=True)
    owner_phone = models.CharField(max_length=30, blank=True)
    logo = models.ImageField(upload_to="business/logo/", blank=True, null=True)
    logo_hash = models.CharField(max_length=64, blank=True, null=True)
    photo = models.ImageField(upload_to="business/photos/", blank=True, null=True)
    photo_hash = models.CharField(max_length=64, blank=True, null=True)
    shop_image = models.ImageField(upload_to="business/photos/", blank=True, null=True)
    shop_image_hash = models.CharField(max_length=64, blank=True, null=True)
    registration_number = models.CharField(max_length=20, unique=True)
    previous_tax_status = models.CharField(
        max_length=20,
        choices=[("NONE", "No Previous Tax"), ("HAS_TAX", "Has Previous Tax")],
        default="NONE"
    )
    previous_tax_due = models.DecimalField(max_digits=12, decimal_places=2, default=0, null=True, blank=True, validators=[MinValueValidator(0)])
    business_documents = models.FileField(
        upload_to="business/docs/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=["pdf", "png", "jpg", "jpeg"])],
    )
    status = models.CharField(
        max_length=20,
        choices=[("PENDING", "Pending"), ("UNDER_REVIEW", "Under Review"), ("APPROVED", "Approved"), ("REJECTED", "Rejected"), ("SUSPENDED", "Suspended"), ("ACTIVE", "Active")],
        default="PENDING",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    id_document = models.FileField(
        upload_to="docs/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=["pdf", "png", "jpg", "jpeg"])],
    )
    id_document_hash = models.CharField(max_length=64, blank=True, null=True)
    proof_location = models.FileField(
        upload_to="docs/",
        blank=True,
        null=True,
        validators=[FileExtensionValidator(allowed_extensions=["pdf", "png", "jpg", "jpeg"])],
    )
    proof_location_hash = models.CharField(max_length=64, blank=True, null=True)

    def __str__(self):
        return f"{self.business_name} ({self.registration_number})"


class License(models.Model):
    business = models.OneToOneField(Business, on_delete=models.CASCADE)
    license_number = models.CharField(max_length=30, unique=True)
    issue_date = models.DateField()
    expiry_date = models.DateField()
    status = models.CharField(max_length=20, choices=[("ACTIVE", "Active"), ("EXPIRED", "Expired"), ("SUSPENDED", "Suspended")], default="ACTIVE")
    qr_code = models.ImageField(upload_to="qr/", blank=True, null=True)

    def __str__(self):
        return self.license_number


class TaxPayment(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    payment_date = models.DateTimeField(auto_now_add=True)
    payment_period = models.IntegerField(choices=[(3, "3 Months"), (6, "6 Months"), (9, "9 Months"), (12, "12 Months")], default=12)
    method = models.CharField(max_length=50, default="Bank Transfer")
    receipt_number = models.CharField(max_length=50, unique=True)
    transaction_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=[("PENDING", "Pending"), ("PAID", "Paid"), ("REJECTED", "Rejected")],
        default="PENDING",
    )

    def __str__(self):
        return f"Payment {self.receipt_number} - {self.business.business_name}"


class Complaint(models.Model):
    citizen = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="complaints", null=True, blank=True)
    title = models.CharField(max_length=200, blank=True, default="")
    reporter_name = models.CharField(max_length=120, blank=True)
    reporter_phone = models.CharField(max_length=30, blank=True)
    related_business_name = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=50)
    description = models.TextField()
    image = models.ImageField(upload_to="complaints/", blank=True, null=True, validators=[FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png"])])
    location = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=[("PENDING", "Pending"), ("IN_PROGRESS", "In Progress"), ("RESOLVED", "Resolved"), ("REJECTED", "Rejected"), ("CLOSED", "Closed")], default="PENDING")
    assigned_officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_complaints")
    created_at = models.DateTimeField(auto_now_add=True)
    ticket_number = models.CharField(max_length=30, unique=True)


class ComplaintImage(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="additional_images")
    image = models.ImageField(upload_to="complaints/extra/", validators=[FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png"])])
    created_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message = models.TextField()
    type = models.CharField(max_length=20)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Feedback(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    citizen = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=200)
    old_value = models.TextField(null=True, blank=True)
    new_value = models.TextField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)


class Announcement(models.Model):
    title = models.CharField(max_length=200)
    content = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    image = models.ImageField(upload_to="announcements/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    publish_date = models.DateField(default=timezone.now)
    expiration_date = models.DateField(null=True, blank=True)
    category = models.CharField(max_length=50, choices=[
        ("PUBLIC_NOTICE", "Public Notice"),
        ("GOV_UPDATES", "Government Updates"),
        ("CITY_DEV", "City Development"),
        ("TAX_INFO", "Tax Information"),
        ("BUSINESS_ANNOUNCEMENT", "Business Announcements"),
        ("EMERGENCY", "Emergency Alerts")
    ], default="PUBLIC_NOTICE")

    def __str__(self):
        return self.title


class Grade(models.Model):
    name = models.CharField(max_length=10)  # Grade A, B, C, D
    min_income = models.DecimalField(max_digits=15, decimal_places=2)
    max_income = models.DecimalField(max_digits=15, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.TextField(blank=True)

    def __str__(self):
        return f"Grade {self.name} (${self.tax_amount})"


class Inspection(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="inspections")
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    business_type = models.CharField(max_length=100)
    business_size = models.CharField(max_length=20, choices=[("VERY_SMALL", "Very Small"), ("SMALL", "Small"), ("MEDIUM", "Medium"), ("LARGE", "Large")])
    estimated_income = models.DecimalField(max_digits=15, decimal_places=2)
    inspection_date = models.DateTimeField(auto_now_add=True)
    next_inspection_date = models.DateField()
    notes = models.TextField(blank=True)

    def __str__(self):
        return f"Inspection for {self.business.business_name} on {self.inspection_date.date()}"


class Tax(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="taxes")
    grade = models.ForeignKey(Grade, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_deadline = models.CharField(max_length=20, choices=[("6_MONTHS", "6 Months"), ("1_YEAR", "1 Year")])
    due_date = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=[("PAID", "Paid"), ("PENDING", "Pending"), ("OVERDUE", "Overdue")],
        default="PENDING"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Tax for {self.business.business_name} - {self.amount} ({self.status})"


class Payment(models.Model):
    tax = models.ForeignKey(Tax, on_delete=models.CASCADE, related_name="payments")
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateTimeField(auto_now_add=True)
    proof_image = models.ImageField(upload_to="tax/payments/", blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=[("PAID", "Paid"), ("PENDING", "Pending"), ("REJECTED", "Rejected")],
        default="PENDING"
    )
    transaction_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    receipt_number = models.CharField(max_length=50, unique=True, null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name="approved_payments"
    )
    approval_date = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Payment of {self.amount_paid} for {self.tax.business.business_name}"


class TaxNotification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tax_notifications")
    message = models.TextField()
    tax = models.ForeignKey(Tax, on_delete=models.CASCADE, null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification for {self.user.username} - {self.created_at.date()}"
