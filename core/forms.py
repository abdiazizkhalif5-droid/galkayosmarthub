from django import forms
from django.contrib.auth import get_user_model
from .models import (
    Business, Complaint, TaxPayment, Role, Announcement,
    Inspection, Tax, Payment, Grade, TaxNotification
)
import hashlib

User = get_user_model()

class UserCreateForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)
    role = forms.ModelChoiceField(
        queryset=Role.objects.filter(role_name__in=["Super Admin", "Manager"]),
        required=True,
        empty_label="Select Role"
    )

    class Meta:
        model = User
        fields = ["first_name", "username", "email", "phone", "role"]

    def clean_phone(self):
        phone = self.cleaned_data.get("phone")
        if not phone:
            return ""
        # If it already starts with +252 and has 8-9 digits after it, it's valid
        if phone.startswith("+252"):
            digits = phone[4:]
            if digits.isdigit() and 8 <= len(digits) <= 9:
                return phone
        
        digits = "".join(filter(str.isdigit, phone))
        if len(digits) < 8 or len(digits) > 9:
            raise forms.ValidationError("Enter a valid Somali phone number (8–9 digits)")
        return f"+252{digits}"

    def clean_role(self):
        role = self.cleaned_data.get("role")
        if not role:
            raise forms.ValidationError("Role is required.")
        return role

class UserUpdateForm(forms.ModelForm):
    role = forms.ModelChoiceField(
        queryset=Role.objects.filter(role_name__in=["Super Admin", "Manager"]),
        required=True,
        empty_label="Select Role"
    )

    class Meta:
        model = User
        fields = ["first_name", "username", "email", "phone", "role", "status"]

    def clean_phone(self):
        phone = self.cleaned_data.get("phone")
        if not phone:
            return ""
        # If it already starts with +252 and has 8-9 digits after it, it's valid
        if phone.startswith("+252"):
            digits = phone[4:]
            if digits.isdigit() and 8 <= len(digits) <= 9:
                return phone
        
        digits = "".join(filter(str.isdigit, phone))
        if len(digits) < 8 or len(digits) > 9:
            raise forms.ValidationError("Enter a valid Somali phone number (8–9 digits)")
        return f"+252{digits}"


class BusinessRegistrationForm(forms.ModelForm):
    spam_guard = forms.CharField(required=False, widget=forms.HiddenInput)
    owner_full_name = forms.CharField(max_length=120, required=True)
    owner_phone = forms.CharField(max_length=30, required=False)
    owner_email = forms.EmailField(required=True)
    owner_password = forms.CharField(widget=forms.PasswordInput, required=True)
    address = forms.CharField(max_length=200, required=False)
    district = forms.CharField(max_length=100, required=False)
    map_location = forms.CharField(max_length=255, required=False)
    description = forms.CharField(widget=forms.Textarea, required=False)
    logo = forms.ImageField(required=True)
    photo = forms.ImageField(required=True)
    shop_image = forms.ImageField(required=False)
    id_document = forms.FileField(required=True)

    class Meta:
        model = Business
        fields = [
            "business_name",
            "category",
            "location",
            "description",
            "address",
            "district",
            "map_location",
            "owner_phone",
            "previous_tax_status",
            "previous_tax_due",
            "logo",
            "photo",
            "shop_image",
            "id_document",
            "proof_location",
        ]

    def clean_owner_phone(self):
        phone = self.cleaned_data.get("owner_phone")
        if not phone:
            return ""
        # If it already starts with +252 and has 8-9 digits after it, it's valid
        if phone.startswith("+252"):
            digits = phone[4:]
            if digits.isdigit() and 8 <= len(digits) <= 9:
                return phone
                
        digits = "".join(filter(str.isdigit, phone))
        if len(digits) < 8 or len(digits) > 9:
            raise forms.ValidationError("Enter a valid Somali phone number (8–9 digits)")
        return f"+252{digits}"

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("spam_guard"):
            raise forms.ValidationError("Spam detected.")
        # Required field messages
        req_fields = {
            "owner_full_name": "Full Name is required.",
            "owner_email": "Email is required.",
            "owner_password": "Password is required.",
            "business_name": "Business Name is required.",
            "category": "Please select a business category.",
            "location": "Location is required.",
            "logo": "Please upload a Business Logo.",
            "photo": "Please upload a Business Image.",
            "id_document": "Please upload the required business document.",
        }
        for k, msg in req_fields.items():
            v = cleaned.get(k)
            if not v:
                self.add_error(k, msg)
        # Duplicate email (pre-submit)
        owner_email = cleaned.get("owner_email")
        if owner_email:
            User = get_user_model()
            if User.objects.filter(email__iexact=owner_email).exists():
                self.add_error("owner_email", "This email is already registered. Please use a different email address.")
        # Duplicate business name
        bn = (cleaned.get("business_name") or "").strip()
        if bn and Business.objects.filter(business_name__iexact=bn).exists():
            self.add_error("business_name", "A business with this name already exists.")
        # Duplicate files by hash
        def file_hash(f):
            if not f:
                return None
            pos = f.tell() if hasattr(f, "tell") else None
            f.seek(0)
            h = hashlib.md5(f.read()).hexdigest()
            try:
                f.seek(pos or 0)
            except Exception:
                pass
            return h
        logo_h = file_hash(cleaned.get("logo"))
        photo_h = file_hash(cleaned.get("photo"))
        shop_h = file_hash(cleaned.get("shop_image"))
        id_h = file_hash(cleaned.get("id_document"))
        loc_h = file_hash(cleaned.get("proof_location"))
        if logo_h and Business.objects.filter(logo_hash=logo_h).exists():
            self.add_error("logo", "This logo already exists in the system.")
        if photo_h and Business.objects.filter(photo_hash=photo_h).exists():
            self.add_error("photo", "This photo already exists in the system.")
        if shop_h and Business.objects.filter(shop_image_hash=shop_h).exists():
            self.add_error("shop_image", "This shop image already exists in the system.")
        if id_h and Business.objects.filter(id_document_hash=id_h).exists():
            self.add_error("id_document", "This document already exists in the system.")
        if loc_h and Business.objects.filter(proof_location_hash=loc_h).exists():
            self.add_error("proof_location", "This document already exists in the system.")

        # Handle tax due for status
        ts = cleaned.get("previous_tax_status")
        td = cleaned.get("previous_tax_due")
        if ts == "HAS_TAX" and (td is None or td <= 0):
            self.add_error("previous_tax_due", "Please enter the previous tax amount.")
        elif ts == "NONE":
            cleaned["previous_tax_due"] = 0

        return cleaned

    def _validate_image_ext(self, f, field_name):
        if not f:
            return
        allowed = ["png", "jpg", "jpeg"]
        name = getattr(f, "name", "")
        ext = (name.rsplit(".", 1)[-1] or "").lower()
        if ext not in allowed:
            self.add_error(field_name, f"Only {', '.join(allowed)} images are allowed.")

    def clean_logo(self):
        f = self.cleaned_data.get("logo")
        self._validate_image_ext(f, "logo")
        return f

    def clean_photo(self):
        f = self.cleaned_data.get("photo")
        self._validate_image_ext(f, "photo")
        return f

    def clean_shop_image(self):
        f = self.cleaned_data.get("shop_image")
        self._validate_image_ext(f, "shop_image")
        return f


class ManagerBusinessRegistrationForm(forms.ModelForm):
    # Owner Info
    owner_full_name = forms.CharField(
        max_length=150, 
        required=True, 
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Full Name of Owner"})
    )
    owner_email = forms.EmailField(
        required=True, 
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Email Address"})
    )
    owner_password = forms.CharField(
        required=True, 
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Minimum 8 characters"})
    )
    owner_phone = forms.CharField(
        max_length=30, 
        required=True, 
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "9XXXXXXXX"})
    )
    
    # Business Info
    business_name = forms.CharField(
        max_length=200, 
        required=True, 
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Business Name"})
    )
    category = forms.ChoiceField(choices=[
        ('', 'Select Category'),
        ('retail', 'Retail & Shop'),
        ('restaurant', 'Restaurant & Cafe'),
        ('service', 'Professional Services'),
        ('construction', 'Construction'),
        ('logistics', 'Logistics & Transport'),
        ('health', 'Healthcare'),
        ('education', 'Education'),
        ('other', 'Other'),
    ], required=True, widget=forms.Select(attrs={"class": "form-select"}))
    location = forms.CharField(
        max_length=200, 
        required=True, 
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Business Location"})
    )
    photo = forms.ImageField(
        required=True, 
        label="Business Image",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"})
    )
    business_documents = forms.FileField(
        required=True, 
        label="Business Documents",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".pdf,image/*"})
    )
    
    # Tax Info
    previous_tax_status = forms.ChoiceField(choices=[
        ('NONE', 'No Previous Tax'),
        ('HAS_TAX', 'Has Previous Tax')
    ], required=True, widget=forms.Select(attrs={"class": "form-select", "id": "id_previous_tax_status"}))
    previous_tax_due = forms.DecimalField(
        max_digits=12, 
        decimal_places=2, 
        required=False, 
        label="Previous Tax Amount",
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "0.00", "id": "id_previous_tax_due"})
    )

    class Meta:
        model = Business
        fields = [
            "business_name",
            "category",
            "location",
            "photo",
            "business_documents",
            "previous_tax_status",
            "previous_tax_due",
        ]

    def clean_owner_full_name(self):
        name = self.cleaned_data.get("owner_full_name")
        if any(char.isdigit() for char in name):
            raise forms.ValidationError("Full Name should only contain letters.")
        return name

    def clean_owner_phone(self):
        phone = self.cleaned_data.get("owner_phone")
        if not phone:
            return ""
        # If it already starts with +252 and has 8-9 digits after it, it's valid
        if phone.startswith("+252"):
            digits = phone[4:]
            if digits.isdigit() and 8 <= len(digits) <= 9:
                return phone
                
        digits = "".join(filter(str.isdigit, phone))
        if len(digits) < 8 or len(digits) > 9:
            raise forms.ValidationError("Enter a valid Somali phone number (8–9 digits)")
        return f"+252{digits}"

    def clean_owner_email(self):
        email = self.cleaned_data.get("owner_email")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean_owner_password(self):
        password = self.cleaned_data.get("owner_password")
        if len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters.")
        return password

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Image file size must be under 5MB.")
        return photo

    def clean_business_documents(self):
        doc = self.cleaned_data.get("business_documents")
        if doc and doc.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Document file size must be under 10MB.")
        return doc

    def clean(self):
        cleaned_data = super().clean()
        tax_status = cleaned_data.get("previous_tax_status")
        tax_due = cleaned_data.get("previous_tax_due")

        if tax_status == "HAS_TAX" and (tax_due is None or tax_due <= 0):
            self.add_error("previous_tax_due", "Please provide the previous tax amount.")
        elif tax_status == "NONE":
            cleaned_data["previous_tax_due"] = 0
        
        return cleaned_data


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "content", "category", "image", "expiration_date", "is_active", "is_featured"]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 5, "placeholder": "Write your announcement here...", "class": "form-control"}),
            "expiration_date": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Announcement Title"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "image": forms.FileInput(attrs={"class": "form-control"}),
        }

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image:
            # Check file size (limit to 5MB)
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Image file too large (max 5MB).")

            # Basic image compression/resizing if needed using PIL
            from PIL import Image
            import io
            from django.core.files.uploadedfile import InMemoryUploadedFile

            img = Image.open(image)
            
            # Convert to RGB if necessary (to save as JPEG)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            # Resize if very large
            max_size = (1200, 1200)
            img.thumbnail(max_size, Image.Resampling.LANCZOS)

            # Compress
            output = io.BytesIO()
            img.save(output, format="JPEG", quality=85, optimize=True)
            output.seek(0)

            # Return as new uploaded file
            return InMemoryUploadedFile(
                output,
                "ImageField",
                f"{image.name.split('.')[0]}.jpg",
                "image/jpeg",
                output.getbuffer().nbytes,
                None
            )
        return image


class ComplaintForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ["title", "category", "description", "image", "location", "address", "related_business_name"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    spam_guard = forms.CharField(required=False, widget=forms.HiddenInput)
    CATEGORY_CHOICES = [
        ("Business Issue", "Business Issue"),
        ("Public Safety", "Public Safety"),
        ("Security Issue", "Security Issue"),
        ("Corruption", "Corruption"),
        ("Service Complaint", "Service Complaint"),
        ("Other", "Other"),
    ]

    category = forms.ChoiceField(choices=CATEGORY_CHOICES, required=True)
    title = forms.CharField(max_length=200, required=True)
    image = forms.ImageField(required=True)
    description = forms.CharField(widget=forms.Textarea, required=True)
    location = forms.CharField(max_length=200, required=True)
    address = forms.CharField(max_length=200, required=False)

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img:
            if getattr(img, "size", 0) > 5 * 1024 * 1024:
                raise forms.ValidationError("Image too large. Maximum size is 5MB.")
        return img

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("spam_guard"):
            raise forms.ValidationError("Spam detected.")
        return cleaned


class AnonymousComplaintForm(forms.ModelForm):
    CATEGORY_CHOICES = [
        ("", "Select Category"),
        ("Broken Road", "Road Broken / Wadooyinka Jajaban"),
        ("Water Stagnation", "Water Stagnation / Biyo Fadhiid"),
        ("Broken Sewage", "Broken Sewage / Bulaacad Jaban"),
        ("Mud", "Mud / Dhiiqo"),
        ("Security Issue", "Security Issue / Amni Xumo"),
    ]
    DISTRICT_CHOICES = [
        ("Israac", "Israac"),
        ("Garsoor", "Garsoor"),
    ]

    category = forms.ChoiceField(choices=CATEGORY_CHOICES, widget=forms.Select(attrs={"class": "form-select category-select"}))
    district = forms.ChoiceField(choices=DISTRICT_CHOICES, widget=forms.RadioSelect(attrs={"class": "form-check-input"}))

    class Meta:
        model = Complaint
        fields = ["title", "description", "category", "district", "location", "image"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": "Enter detailed description", "class": "form-control"}),
            "title": forms.TextInput(attrs={"placeholder": "Short title of the issue", "class": "form-control"}),
            "location": forms.TextInput(attrs={"placeholder": "e.g. Near Gaalkacyo Central Market", "class": "form-control"}),
            "image": forms.FileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields:
            if field != 'district':
                self.fields[field].required = True
            self.fields[field].label_suffix = ""


class TaxPaymentForm(forms.ModelForm):
    class Meta:
        model = TaxPayment
        fields = ["business", "amount", "payment_period", "method", "receipt_number", "transaction_id"]


class InspectionForm(forms.ModelForm):
    class Meta:
        model = Inspection
        fields = ["business_type", "business_size", "estimated_income", "notes"]
        widgets = {
            "business_type": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Retail, Restaurant"}),
            "business_size": forms.Select(attrs={"class": "form-select"}),
            "estimated_income": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter estimated monthly income"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Additional observations..."}),
        }

    payment_deadline = forms.ChoiceField(
        choices=[("6_MONTHS", "6 Months"), ("1_YEAR", "1 Year")],
        widget=forms.Select(attrs={"class": "form-select"})
    )


class TaxUpdateForm(forms.ModelForm):
    class Meta:
        model = Tax
        fields = ["grade", "amount", "payment_deadline", "due_date", "status"]
        widgets = {
            "grade": forms.Select(attrs={"class": "form-select"}),
            "amount": forms.NumberInput(attrs={"class": "form-control"}),
            "payment_deadline": forms.Select(attrs={"class": "form-select"}),
            "due_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }


class ManagerInspectionForm(forms.ModelForm):
    business = forms.ModelChoiceField(
        queryset=Business.objects.filter(status="ACTIVE"),
        widget=forms.Select(attrs={"class": "form-select", "data-live-search": "true"}),
        label="Select Business"
    )
    payment_deadline = forms.ChoiceField(
        choices=[("6_MONTHS", "6 Months"), ("1_YEAR", "1 Year")],
        widget=forms.Select(attrs={"class": "form-select"})
    )

    class Meta:
        model = Inspection
        fields = ["business", "business_type", "business_size", "estimated_income", "notes"]
        widgets = {
            "business_type": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Retail, Restaurant"}),
            "business_size": forms.Select(attrs={"class": "form-select"}),
            "estimated_income": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter estimated monthly income"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Additional observations..."}),
        }


class PaymentForm(forms.ModelForm):
    payment_period = forms.ChoiceField(
        choices=[("6_MONTHS", "6 Months"), ("1_YEAR", "1 Year")],
        widget=forms.Select(attrs={"class": "form-select", "id": "payment_period_select"}),
        label="Payment Period"
    )

    class Meta:
        model = Payment
        fields = ["amount_paid", "proof_image", "transaction_id"]
        widgets = {
            "amount_paid": forms.NumberInput(attrs={"class": "form-control", "id": "amount_paid_input", "step": "0.01"}),
            "proof_image": forms.FileInput(attrs={"class": "form-control"}),
            "transaction_id": forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter Transaction ID (e.g. EVC Plus / Bank)"}),
        }
