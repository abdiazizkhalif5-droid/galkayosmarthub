from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.contrib.auth.signals import user_login_failed, user_logged_in
from django.core.cache import cache
from django.db.models import Count, Sum, Exists, OuterRef, Subquery
from django.http import HttpResponse, Http404, JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.utils.crypto import get_random_string
from django.views.decorators.csrf import csrf_exempt
import time
import jwt
from django.conf import settings
from .models import (
    Role, Business, License, TaxPayment, Complaint, ComplaintImage,
    Notification, Feedback, AuditLog, Announcement,
    Grade, Inspection, Tax, Payment, TaxNotification
)
from .forms import (
    UserCreateForm,
    UserUpdateForm,
    BusinessRegistrationForm,
    ComplaintForm,
    AnonymousComplaintForm,
    TaxPaymentForm,
    ManagerBusinessRegistrationForm,
    AnnouncementForm,
    InspectionForm,
    PaymentForm,
    TaxUpdateForm,
    ManagerInspectionForm,
)
from .utils import license_pdf_response, generate_qr_image
from .auth import LoginForm
from django.views.decorators.http import require_POST
from django.db import transaction, models
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.core import signing
from django.core.mail import send_mail
import hashlib

User = get_user_model()

def is_super_admin(user):
    if user.is_superuser:
        return True
    role_name = getattr(user.role, "role_name", "").lower()
    return role_name in ["super admin", "admin"]

def home(request):
    if request.user.is_authenticated:
        if is_super_admin(request.user):
            return redirect("admin_dashboard")
        role_name = getattr(request.user.role, "role_name", "").lower()
        if role_name == "manager":
            return redirect("manager_dashboard")
        if role_name in ["business", "business owner", "ganacsade"]:
            return redirect("business_dashboard")

    from django.utils import timezone
    today = timezone.now().date()
    stats = {
        "total_businesses": Business.objects.count(),
        "active_licenses": License.objects.filter(status="ACTIVE").count(),
        "monthly_revenue": TaxPayment.objects.count(),
        "complaints_resolved": Complaint.objects.filter(status="RESOLVED").count(),
        "citizens": User.objects.filter(is_active=True).count(),
    }
    # Filter by active, not expired, and order by featured first, then by date
    announcements = Announcement.objects.filter(
        models.Q(expiration_date__isnull=True) | models.Q(expiration_date__gte=today),
        is_active=True
    ).order_by("-is_featured", "-publish_date", "-created_at")[:6]
    
    return render(request, "public/home.html", {"public_stats": stats, "announcements": announcements})

def about(request):
    return render(request, "public/about.html")

def register(request):
    return render(request, "public/register.html")

def services_hub(request):
    return render(request, "public/services.html")

def announcement_detail(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk, is_active=True)
    return render(request, "public/announcement_detail.html", {"announcement": announcement})
 


def _ensure_registration_number():
    today = date.today()
    prefix = f"GSH-{today.year}-"
    last = Business.objects.filter(registration_number__startswith=prefix).order_by("-registration_number").first()
    if not last:
        return f"{prefix}0001"
    num = int(last.registration_number.split("-")[-1]) + 1
    return f"{prefix}{num:04d}"


def _issue_license_for_business(business: Business):
    lic_number = f"LIC-{get_random_string(8).upper()}"
    issue = date.today()
    expiry = issue + timedelta(days=365)
    lic = License.objects.create(business=business, license_number=lic_number, issue_date=issue, expiry_date=expiry, status="ACTIVE")
    qr_file = generate_qr_image(f"/verify/{lic.license_number}/")
    lic.qr_code.save(f"{lic.license_number}.png", qr_file, save=True)
    return lic


class RoleLoginView(LoginView):
    template_name = "auth/login.html"
    authentication_form = LoginForm

    def form_valid(self, form):
        remember = form.cleaned_data.get("remember_me")
        resp = super().form_valid(form)
        if not remember:
            self.request.session.set_expiry(0)
        return resp

    def get_success_url(self):
        # Force role-based redirect and ignore ?next=
        return "/post-login/"


def post_login(request):
    user = request.user
    if not user.is_authenticated:
        return redirect("login")
    
    # Check the role stored in the database
    role_name = getattr(user.role, "role_name", "") if user.role else ""
    role_key = role_name.lower()

    if user.is_superuser or role_key == "super admin" or role_key == "admin":
        return redirect("admin_dashboard")
    elif role_key == "manager":
        return redirect("manager_dashboard")
    elif role_key == "business" or role_key == "ganacsade":
        return redirect("business_dashboard")
    
    return redirect("home")


@login_required
def dashboard(request):
    role_name = getattr(request.user.role, "role_name", "").lower() if request.user.role else ("admin" if request.user.is_superuser else "citizen")
    
    if is_super_admin(request.user):
        return redirect("admin_dashboard")
    elif role_name == "manager":
        return redirect("manager_dashboard")
    elif role_name in ["ganacsade", "business owner", "business"]:
        return redirect("business_dashboard")
    return redirect("home")


@login_required
def admin_dashboard(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    
    # Auto-automation: Check for due/overdue and send notifications
    today = date.today()
    
    # 1. Mark Overdue
    Tax.objects.filter(status="PENDING", due_date__lt=today).update(status="OVERDUE")
    
    # 2. Notify Due soon (due in next 7 days, not yet notified)
    due_soon = Tax.objects.filter(status="PENDING", due_date__lte=today + timedelta(days=7))
    for t in due_soon:
        msg = (
            f"Reminder: Your Tax Payment is due soon.\n\n"
            f"Grade: {t.grade.name}\n"
            f"Amount: ${t.amount}\n"
            f"Due Date: {t.due_date}\n\n"
            f"Please send the payment using the following details:\n"
            f"Company: Golis\n"
            f"Account Number: 513388\n\n"
            f"After payment, please upload proof in the system."
        )
        if not TaxNotification.objects.filter(user=t.business.owner, message=msg).exists():
            TaxNotification.objects.create(user=t.business.owner, tax=t, message=msg)
            
    # 3. Notify Overdue
    overdue = Tax.objects.filter(status="OVERDUE")
    for t in overdue:
        msg = (
            f"URGENT: Your Tax Payment is OVERDUE.\n\n"
            f"Grade: {t.grade.name}\n"
            f"Amount: ${t.amount}\n"
            f"Due Date: {t.due_date}\n\n"
            f"Please send the payment using the following details:\n"
            f"Company: Golis\n"
            f"Account Number: 513388\n\n"
            f"After payment, please upload proof in the system."
        )
        if not TaxNotification.objects.filter(user=t.business.owner, message=msg).exists():
            TaxNotification.objects.create(user=t.business.owner, tax=t, message=msg)

    # Advanced Stats for Super Admin
    total_managers_qs = User.objects.filter(
        models.Q(is_superuser=True) |
        models.Q(is_staff=True) |
        models.Q(role__role_name__icontains="officer") |
        models.Q(role__role_name__icontains="manager") |
        models.Q(role__role_name__icontains="admin")
    ).distinct()
    
    stats = {
        "total_businesses": Business.objects.count(),
        "total_managers": total_managers_qs.count(),
        "total_owners": User.objects.filter(role__role_name__iexact="business").count(),
        "active_businesses": Business.objects.filter(status="ACTIVE").count(),
        "inactive_businesses": Business.objects.exclude(status="ACTIVE").count(),
        "pending_approvals": Business.objects.filter(status="PENDING").count(),
        "total_tax": TaxPayment.objects.filter(status="PAID").aggregate(Sum('amount'))['amount__sum'] or 0,
        "total_complaints": Complaint.objects.count(),
        "active_users": User.objects.count(),
    }
    
    recent_registrations = Business.objects.select_related("owner").order_by("-created_at")[:5]
    all_businesses = Business.objects.select_related("owner").order_by("-created_at")
    
    # Chart Data: Business Growth (Last 6 months)
    from django.utils import timezone
    from django.db.models.functions import TruncMonth
    
    six_months_ago = timezone.now() - timedelta(days=180)
    growth_data = Business.objects.filter(created_at__gte=six_months_ago)\
        .annotate(month=TruncMonth('created_at'))\
        .values('month')\
        .annotate(count=Count('id'))\
        .order_by('month')
    
    chart_labels = [d['month'].strftime('%b %Y') for d in growth_data]
    chart_values = [d['count'] for d in growth_data]

    # Category Distribution for Pie Chart
    category_data = Business.objects.values('category').annotate(count=Count('id')).order_by('-count')[:5]
    cat_labels = [c['category'] for c in category_data]
    cat_values = [c['count'] for c in category_data]

    ctx = {
        "stats": stats,
        "recent_registrations": recent_registrations,
        "all_businesses": all_businesses,
        "chart_labels": chart_labels,
        "chart_values": chart_values,
        "cat_labels": cat_labels,
        "cat_values": cat_values,
    }
    
    return render(request, "admin/super_admin.html", ctx)


@login_required
def admin_managers(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    # More inclusive filter: anyone with a role that isn't a business or regular citizen
    managers = User.objects.filter(
        models.Q(is_superuser=True) |
        models.Q(is_staff=True) |
        models.Q(role__role_name__icontains="officer") |
        models.Q(role__role_name__icontains="manager") |
        models.Q(role__role_name__icontains="admin")
    ).distinct().order_by("-id")
    return render(request, "admin/managers.html", {"managers": managers})


@login_required
def admin_manager_new(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    from .forms import UserCreateForm
    if request.method == "POST":
        form = UserCreateForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data["password"])
            user.save()
            messages.success(request, f"Manager {user.username} created successfully.")
            return redirect("admin_managers")
    else:
        form = UserCreateForm()
    return render(request, "admin/manager_form.html", {"form": form, "title": "Create New Manager"})


@login_required
def admin_manager_edit(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    user = get_object_or_404(User, pk=pk)
    from .forms import UserUpdateForm
    if request.method == "POST":
        form = UserUpdateForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Manager {user.username} updated successfully.")
            return redirect("admin_managers")
    else:
        form = UserUpdateForm(instance=user)
    return render(request, "admin/manager_form.html", {"form": form, "title": "Edit Manager", "manager": user})


@login_required
def admin_manager_delete(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        username = user.username
        user.delete()
        messages.warning(request, f"Manager {username} deleted.")
        return redirect("admin_managers")
    return render(request, "admin/confirm_delete.html", {"object": user, "type": "Manager"})


@login_required
def admin_users(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    users = User.objects.exclude(models.Q(role__role_name__icontains="officer") | models.Q(role__role_name__iexact="manager") | models.Q(role__role_name__iexact="super admin") | models.Q(role__role_name__iexact="admin")).order_by("-id")
    return render(request, "admin/users.html", {"users": users})


@login_required
def admin_user_edit(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    user = get_object_or_404(User, pk=pk)
    from .forms import UserUpdateForm
    if request.method == "POST":
        form = UserUpdateForm(request.POST, instance=user)
        if form.is_valid():
            form.save()
            messages.success(request, f"User {user.username} updated successfully.")
            return redirect("admin_users")
    else:
        form = UserUpdateForm(instance=user)
    return render(request, "admin/manager_form.html", {"form": form, "title": "Edit User", "manager": user})


@login_required
def admin_user_delete(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        username = user.username
        user.delete()
        messages.warning(request, f"User {username} deleted.")
        return redirect("admin_users")
    return render(request, "admin/confirm_delete.html", {"object": user, "type": "User"})


@login_required
def admin_business_edit(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    business = get_object_or_404(Business, pk=pk)
    from .forms import BusinessUpdateForm
    if request.method == "POST":
        form = BusinessUpdateForm(request.POST, request.FILES, instance=business)
        if form.is_valid():
            form.save()
            messages.success(request, f"Business {business.business_name} updated successfully.")
            return redirect("admin_businesses")
    else:
        form = BusinessUpdateForm(instance=business)
    return render(request, "admin/manager_form.html", {"form": form, "title": "Edit Business"})


@login_required
def admin_business_delete(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    business = get_object_or_404(Business, pk=pk)
    if request.method == "POST":
        name = business.business_name
        business.delete()
        messages.warning(request, f"Business {name} deleted.")
        return redirect("admin_businesses")
    return render(request, "admin/confirm_delete.html", {"object": business, "type": "Business"})


@login_required
def admin_complaint_assign(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    c = get_object_or_404(Complaint, pk=pk)
    if request.method == "POST":
        officer_id = request.POST.get("officer")
        if officer_id:
            officer = get_object_or_404(User, pk=officer_id)
            c.assigned_officer = officer
            c.status = "IN_PROGRESS"
            c.save()
            _notify(officer, f"New complaint assigned: {c.ticket_number}", "info")
            _notify(c.citizen, f"Your complaint {c.ticket_number} is being handled", "info")
        return redirect("admin_complaints")
    officers = User.objects.filter(models.Q(role__role_name__icontains="officer") | models.Q(role__role_name__iexact="manager") | models.Q(role__role_name__iexact="super admin") | models.Q(role__role_name__iexact="admin"))
    return render(request, "admin/complaint_assign.html", {"complaint": c, "officers": officers})


@login_required
def admin_complaint_status(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    c = get_object_or_404(Complaint, pk=pk)
    if request.method == "POST":
        status = request.POST.get("status")
        if status in ["PENDING", "IN_PROGRESS", "RESOLVED", "REJECTED"]:
            c.status = status
            c.save()
            _notify(c.citizen or request.user, f"Complaint {c.ticket_number} status updated to {status}", "info")
        return redirect("admin_complaints")
    return redirect("admin_complaints")


@login_required
def admin_complaint_delete(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    c = get_object_or_404(Complaint, pk=pk)
    if request.method == "POST":
        ticket = c.ticket_number
        c.delete()
        _notify(request.user, f"Complaint {ticket} deleted", "warning")
        if is_manager:
            return redirect("manager_complaints")
        return redirect("admin_complaints")
    return render(request, "admin/confirm_delete.html", {"object": f"Complaint {c.ticket_number}", "type": "Complaint"})


@login_required
def admin_analytics(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() in ["dowladda hoose officer", "municipal officer", "officer", "manager"]
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    return render(request, "admin/analytics.html")


@login_required
def admin_settings(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    return render(request, "admin/settings.html")


@login_required
def admin_logs(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    logs = AuditLog.objects.all().order_by("-timestamp")[:100]
    return render(request, "admin/logs.html", {"logs": logs})


@login_required
def admin_reports(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() in ["dowladda hoose officer", "municipal officer", "officer", "manager"]
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    # Stats for the top cards
    stats = {
        "total_businesses": Business.objects.count(),
        "total_revenue": TaxPayment.objects.filter(status="PAID").aggregate(Sum('amount'))['amount__sum'] or 0,
        "total_complaints": Complaint.objects.count(),
    }

    # Chart 1: Business Growth (Last 6 months)
    from django.utils import timezone
    from django.db.models.functions import TruncMonth
    six_months_ago = timezone.now() - timedelta(days=180)
    growth_data = Business.objects.filter(created_at__gte=six_months_ago)\
        .annotate(month=TruncMonth('created_at'))\
        .values('month')\
        .annotate(count=Count('id'))\
        .order_by('month')
    
    growth_labels = [d['month'].strftime('%b %Y') for d in growth_data]
    growth_values = [d['count'] for d in growth_data]

    # Chart 2: Tax Revenue (Last 6 months)
    revenue_data = TaxPayment.objects.filter(status="PAID", payment_date__gte=six_months_ago.date())\
        .annotate(month=TruncMonth('payment_date'))\
        .values('month')\
        .annotate(total=Sum('amount'))\
        .order_by('month')
    
    revenue_labels = [d['month'].strftime('%b %Y') for d in revenue_data]
    revenue_values = [float(d['total']) for d in revenue_data]

    # Chart 3: Complaint Categories
    complaint_data = Complaint.objects.values('category').annotate(count=Count('id')).order_by('-count')
    complaint_labels = [c['category'] for c in complaint_data]
    complaint_values = [c['count'] for c in complaint_data]

    # Chart 4: System Activity (Simplified as User Registrations)
    activity_data = User.objects.filter(date_joined__gte=six_months_ago)\
        .annotate(month=TruncMonth('date_joined'))\
        .values('month')\
        .annotate(count=Count('id'))\
        .order_by('month')
    activity_labels = [d['month'].strftime('%b %Y') for d in activity_data]
    activity_values = [d['count'] for d in activity_data]

    ctx = {
        "stats": stats,
        "growth_labels": growth_labels,
        "growth_values": growth_values,
        "revenue_labels": revenue_labels,
        "revenue_values": revenue_values,
        "complaint_labels": complaint_labels,
        "complaint_values": complaint_values,
        "activity_labels": activity_labels,
        "activity_values": activity_values,
    }
    
    return render(request, "admin/reports.html", ctx)


@login_required
def admin_backup(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    return render(request, "admin/backup.html")


@login_required
def business_dashboard(request):
    from django.utils import timezone
    today = timezone.now().date()
    
    # Check if user has a business role
    role_name = getattr(request.user.role, "role_name", "").lower() if request.user.role else ""
    if role_name not in ["ganacsade", "business owner", "business"]:
        return HttpResponseForbidden("Access Denied: Only Business Owners can access this dashboard.")

    # Fetch ONLY the business owned by this logged-in user
    business = Business.objects.filter(owner=request.user).first()
    
    if not business:
        # If no business found but has role, maybe redirect to registration or show empty state
        return render(request, "dashboards/owner.html", {"no_business": True})

    # Auto-mark overdue taxes
    Tax.objects.filter(business=business, status="PENDING", due_date__lt=date.today()).update(status="OVERDUE")

    # Fetch associated license
    license_obj = License.objects.filter(business=business).first()
    days_remaining = (license_obj.expiry_date - today).days if license_obj else None

    # Fetch associated tax payments
    all_taxes = Tax.objects.filter(business=business).order_by("-created_at")
    recent_payments = Payment.objects.filter(tax__business=business).order_by("-payment_date")
    
    current_year = today.year
    total_paid_year = recent_payments.filter(payment_date__year=current_year, status="PAID").aggregate(total=Sum("amount_paid"))["total"] or 0
    
    # Monthly payment data for charts
    monthly = [0] * 12
    for p in recent_payments.filter(payment_date__year=current_year, status="PAID"):
        monthly[p.payment_date.month - 1] += float(p.amount_paid)

    # Alerts (Unpaid taxes)
    unpaid_count = all_taxes.exclude(status="PAID").count()

    # Fetch personalized announcements (City announcements + relevant categories)
    announcements = Announcement.objects.filter(is_active=True).order_by("-publish_date")[:5]
    
    # Fetch notifications
    notifications = Notification.objects.filter(user=request.user).order_by("-created_at")[:5]

    ctx = {
        "business": business,
        "license": license_obj,
        "days_remaining": days_remaining,
        "total_paid_year": total_paid_year,
        "unpaid_count": unpaid_count,
        "payments": recent_payments[:10], # Recent 10 payments
        "monthly_payments": monthly,
        "announcements": announcements,
        "notifications": notifications,
    }
    return render(request, "dashboards/owner.html", ctx)


@login_required
def business_tax_status(request):
    business = get_object_or_404(Business, owner=request.user)
    taxes = Tax.objects.filter(business=business).order_by("-created_at")
    notifications = TaxNotification.objects.filter(user=request.user).order_by("-created_at")
    
    # Fetch payment history
    payments = Payment.objects.filter(tax__business=business).select_related('tax__grade').order_by("-payment_date")
    
    # Mark notifications as read
    notifications.update(is_read=True)
    
    return render(request, "business/tax_status.html", {
        "business": business, 
        "taxes": taxes,
        "payments": payments,
        "tax_notifications": notifications
    })


@login_required
def business_tax_pay(request, pk):
    tax = get_object_or_404(Tax, pk=pk, business__owner=request.user)
    base_amount = tax.amount

    if request.method == "POST":
        form = PaymentForm(request.POST, request.FILES)
        if form.is_valid():
            payment = form.save(commit=False)
            payment.tax = tax

            selected_period = form.cleaned_data['payment_period']
            calculated_amount = base_amount
            if selected_period == '1_YEAR':
                calculated_amount = base_amount * 2

            payment.amount_paid = calculated_amount
            payment.status = "PENDING"

            tax.payment_deadline = selected_period
            tax.save()

            payment.save()

            messages.success(request, "Payment submitted successfully! Waiting for manager approval.")
            return redirect("business_tax_status")
    else:
        form = PaymentForm(initial={
            "amount_paid": tax.amount,
            "payment_period": tax.payment_deadline
        })

    return render(request, "business/tax_pay.html", {"form": form, "tax": tax})


@login_required
def business_receipt(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    if payment.tax.business.owner != request.user:
        return HttpResponseForbidden("Access Denied")
    if payment.status != "PAID":
        return HttpResponseForbidden("Receipt not available yet")
    
    if 'download' in request.GET:
        from .utils import receipt_pdf_response
        return receipt_pdf_response(payment)
    
    return render(request, "business/receipt.html", {"payment": payment})


@login_required
def business_documents(request):
    business = get_object_or_404(Business, owner=request.user)
    return render(request, "business/documents.html", {"business": business})


@login_required
def business_profile(request):
    if request.method == "POST":
        # Handle profile update if needed
        pass
    return render(request, "business/profile.html", {"user": request.user})


@login_required
@require_POST
def change_password(request):
    old_password = request.POST.get('old_password')
    new_password = request.POST.get('new_password')
    confirm_password = request.POST.get('confirm_password')

    # 1. Verification & Validation
    if not all([old_password, new_password, confirm_password]):
        return JsonResponse({'success': False, 'message': 'All fields are required.'})

    if not request.user.check_password(old_password):
        return JsonResponse({'success': False, 'message': 'Incorrect old password.'})

    if len(new_password) < 8:
        return JsonResponse({'success': False, 'message': 'New password must be at least 8 characters long.'})

    if new_password != confirm_password:
        return JsonResponse({'success': False, 'message': 'New passwords do not match.'})

    # 2. Update Database
    try:
        request.user.set_password(new_password)
        request.user.save()
        
        # Keep the user logged in after password change
        update_session_auth_hash(request, request.user)
        
        # Audit Log (Optional but recommended)
        AuditLog.objects.create(
            user=request.user,
            action="Password changed via Business Profile",
            ip_address=request.META.get('REMOTE_ADDR')
        )

        return JsonResponse({'success': True, 'message': 'Password updated successfully!'})
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'System error: {str(e)}'})


@login_required
@require_POST
def manager_password_reset(request):
    # Only Managers or Super Admins can reset passwords
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return JsonResponse({'success': False, 'message': 'Access Denied.'})

    user_id = request.POST.get('user_id')
    new_password = request.POST.get('new_password')
    confirm_password = request.POST.get('confirm_password')

    if not all([user_id, new_password, confirm_password]):
        return JsonResponse({'success': False, 'message': 'All fields are required.'})

    if len(new_password) < 8:
        return JsonResponse({'success': False, 'message': 'Password must be at least 8 characters.'})

    if new_password != confirm_password:
        return JsonResponse({'success': False, 'message': 'Passwords do not match.'})

    try:
        user_to_reset = get_object_or_404(User, id=user_id)
        user_to_reset.set_password(new_password)
        user_to_reset.save()

        # Log the action
        AuditLog.objects.create(
            user=request.user,
            action=f"Reset password for user: {user_to_reset.username}",
            ip_address=request.META.get('REMOTE_ADDR')
        )

        return JsonResponse({'success': True, 'message': 'Password updated successfully!'})
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'System error: {str(e)}'})


@login_required
def manager_dashboard(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")

    # Auto-mark overdue taxes
    Tax.objects.filter(status="PENDING", due_date__lt=date.today()).update(status="OVERDUE")

    # Real stats for Manager Dashboard
    stats = {
        "total_businesses": Business.objects.count(),
        "total_inspected": Inspection.objects.values('business').distinct().count(),
        "pending_taxes": Tax.objects.filter(status="PENDING").count(),
        "completed_payments": Payment.objects.filter(status="PAID").count(),
        "total_tax": Payment.objects.filter(status="PAID").aggregate(Sum("amount_paid"))["amount_paid__sum"] or 0,
        "total_complaints": Complaint.objects.count(),
        "approved_businesses": Business.objects.filter(status="ACTIVE").count(),
        "pending_approvals": Business.objects.filter(status="PENDING").count(),
    }
    recent_registrations = Business.objects.order_by("-created_at")[:5]

    # Re-inspection reminders (Next inspection date in the past or next 30 days)
    inspection_reminders = Inspection.objects.filter(
        next_inspection_date__lte=date.today() + timedelta(days=30)
    ).select_related('business').order_by('next_inspection_date')[:5]

    # Real chart data for business growth (last 6 months)
    from django.utils import timezone
    from django.db.models.functions import TruncMonth
    
    six_months_ago = timezone.now() - timedelta(days=180)
    growth_data = Business.objects.filter(created_at__gte=six_months_ago)\
        .annotate(month=TruncMonth('created_at'))\
        .values('month')\
        .annotate(count=Count('id'))\
        .order_by('month')
    
    labels = [d['month'].strftime('%b %Y') for d in growth_data]
    data = [d['count'] for d in growth_data]

    # If no growth data yet, show last 6 months empty
    if not labels:
        labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
        data = [0, 0, 0, 0, 0, 0]

    return render(
        request,
        "dashboards/manager.html",
        {
            "stats": stats,
            "recent_registrations": recent_registrations,
            "inspection_reminders": inspection_reminders,
            "labels": labels,
            "data": data,
        },
    )


@login_required
@transaction.atomic
def manager_business_register(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    if request.method == "POST":
        form = ManagerBusinessRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            # 1. Create User Account for Business Owner
            email = form.cleaned_data.get("owner_email")
            password = form.cleaned_data.get("owner_password")
            full_name = form.cleaned_data.get("owner_full_name")
            phone = form.cleaned_data.get("owner_phone")
            
            # Get or create business_owner role
            business_role, _ = Role.objects.get_or_create(role_name="business")
            
            # Split full name
            parts = full_name.strip().split(" ")
            first_name = parts[0]
            last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
            
            user = User.objects.create_user(
                username=email, # Email as username
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                role=business_role
            )
            
            # 2. Create Business
            business = form.save(commit=False)
            business.owner = user
            business.owner_phone = phone
            business.registration_number = _ensure_registration_number()
            business.status = 'ACTIVE' # Manager registrations are auto-approved for this final version
            business.save()
            
            AuditLog.objects.create(
                user=request.user,
                action=f"Registered new business: {business.business_name} (Owner: {user.username})",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, "Business registered successfully!")
            # Redirect to the same page to clear the form (fresh blank form)
            return redirect("manager_business_register")
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ManagerBusinessRegistrationForm()
    
    return render(request, "manager/business_register.html", {"form": form})


@login_required
def manager_tax_management(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    inspections = Inspection.objects.select_related('business').all().order_by('-inspection_date')
    taxes = Tax.objects.select_related('business', 'grade').all().order_by('-created_at')
    
    return render(request, "manager/tax_management.html", {
        "inspections": inspections,
        "taxes": taxes,
    })


@login_required
def manager_start_inspection(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    if request.method == "POST":
        form = ManagerInspectionForm(request.POST)
        if form.is_valid():
            inspection = form.save(commit=False)
            inspection.manager = request.user
            inspection.next_inspection_date = date.today() + timedelta(days=180)
            
            income = form.cleaned_data['estimated_income']
            size = form.cleaned_data['business_size']
            deadline = form.cleaned_data['payment_deadline']
            
            # Grade Mapping Logic
            # Large → Grade A, Medium → Grade B, Small → Grade C, Very Small → Grade D
            grade_name = "D"
            if size == "LARGE": grade_name = "A"
            elif size == "MEDIUM": grade_name = "B"
            elif size == "SMALL": grade_name = "C"
            elif size == "VERY_SMALL": grade_name = "D"
            
            grade = Grade.objects.get(name=grade_name)
            
            inspection.save()
            
            # Create Tax Record
            months = 6 if deadline == "6_MONTHS" else 12
            tax = Tax.objects.create(
                business=inspection.business,
                grade=grade,
                amount=grade.tax_amount,
                payment_deadline=deadline,
                due_date=date.today() + timedelta(days=30 * months)
            )
            
            msg = (
                f"You have been assigned a new tax.\n\n"
                f"Grade: {grade.name}\n"
                f"Amount: ${grade.tax_amount}\n"
                f"Due Date: {tax.due_date}\n\n"
                f"Please send the payment using the following details:\n"
                f"Company: Golis\n"
                f"Account Number: 513388\n\n"
                f"After payment, please upload proof in the system."
            )
            
            TaxNotification.objects.create(
                user=inspection.business.owner,
                tax=tax,
                message=msg
            )
            
            messages.success(request, f"Inspection completed for {inspection.business.business_name}. Grade {grade.name} assigned.")
            return redirect("manager_tax_management")
    else:
        form = ManagerInspectionForm()
        
    return render(request, "manager/start_inspection.html", {"form": form})


@login_required
def manager_business_inspect(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    business = get_object_or_404(Business, pk=pk)
    
    if request.method == "POST":
        form = InspectionForm(request.POST)
        if form.is_valid():
            income = form.cleaned_data['estimated_income']
            size = form.cleaned_data['business_size']
            deadline = form.cleaned_data['payment_deadline']
            notes = form.cleaned_data['notes']
            business_type = form.cleaned_data['business_type']
            
            # Grade Mapping Logic
            grade_name = "D"
            if size == "LARGE": grade_name = "A"
            elif size == "MEDIUM": grade_name = "B"
            elif size == "SMALL": grade_name = "C"
            elif size == "VERY_SMALL": grade_name = "D"
            
            grade = Grade.objects.get(name=grade_name)
            
            # Create Inspection Record
            Inspection.objects.create(
                business=business,
                manager=request.user,
                business_type=business_type,
                business_size=size,
                estimated_income=income,
                notes=notes,
                next_inspection_date=date.today() + timedelta(days=180) # 6 months
            )
            
            # Create Tax Record
            months = 6 if deadline == "6_MONTHS" else 12
            tax = Tax.objects.create(
                business=business,
                grade=grade,
                amount=grade.tax_amount,
                payment_deadline=deadline,
                due_date=date.today() + timedelta(days=30 * months)
            )
            
            # Notify Owner
            msg = (
                f"You have been assigned a new tax.\n\n"
                f"Grade: {grade.name}\n"
                f"Amount: ${grade.tax_amount}\n"
                f"Due Date: {tax.due_date}\n\n"
                f"Please send the payment using the following details:\n"
                f"Company: Golis\n"
                f"Account Number: 513388\n\n"
                f"After payment, please upload proof in the system."
            )
            
            TaxNotification.objects.create(
                user=business.owner,
                tax=tax,
                message=msg
            )
            
            messages.success(request, f"Business {business.business_name} inspected and graded {grade.name} successfully!")
            return redirect("manager_tax_management")
    else:
        form = InspectionForm(initial={
            'business_type': business.category,
        })
    
    return render(request, "manager/business_inspect.html", {"form": form, "business": business})


@login_required
def manager_tax_pending(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    # Pending payments for tax
    payments = Payment.objects.filter(status="PENDING").select_related("tax__business")
    return render(request, "manager/tax_pending.html", {"payments": payments})


@login_required
def manager_payment_approve(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    payment = get_object_or_404(Payment, pk=pk)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "approve":
            from django.utils import timezone
            from django.utils.crypto import get_random_string
            payment.status = "PAID"
            payment.approved_by = request.user
            payment.approval_date = timezone.now()
            if not payment.receipt_number:
                payment.receipt_number = f"REC-{timezone.now().year}-{get_random_string(8).upper()}"
            payment.save()
            
            tax = payment.tax
            tax.status = "PAID"
            tax.save()
            
            TaxNotification.objects.create(
                user=tax.business.owner,
                tax=tax,
                message=f"Your tax payment of ${payment.amount_paid} has been APPROVED. You can view and download your receipt from your dashboard."
            )
            messages.success(request, "Payment approved successfully.")
        elif action == "reject":
            payment.status = "REJECTED"
            payment.save()
            
            TaxNotification.objects.create(
                user=payment.tax.business.owner,
                tax=payment.tax,
                message=f"Your tax payment of ${payment.amount_paid} was REJECTED. Please check your proof of payment."
            )
            messages.warning(request, "Payment rejected.")
            
    return redirect("manager_tax_pending")


@login_required
def manager_payments_history(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    payments = TaxPayment.objects.filter(status="PAID").select_related("business")
    return render(request, "manager/payments_history.html", {"payments": payments})


@login_required
def manager_analytics(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    stats = {
        "total_businesses": Business.objects.count(),
        "active_licenses": License.objects.filter(status="ACTIVE").count(),
        "total_revenue": TaxPayment.objects.filter(status="PAID").aggregate(Sum("amount"))["amount__sum"] or 0
    }
    
    labels = ["Energy", "Retail", "Transport", "Services", "Other"]
    data = [15, 45, 20, 10, 10]
    
    return render(request, "manager/analytics.html", {
        "stats": stats,
        "labels": labels,
        "data": data
    })


@login_required
def manager_complaints(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    complaints = Complaint.objects.prefetch_related('additional_images').order_by("-created_at")
    
    search = request.GET.get("search", "")
    status_filter = request.GET.get("status", "")
    category_filter = request.GET.get("category", "")
    sort_by = request.GET.get("sort", "-created_at")
    
    if search:
        complaints = complaints.filter(
            models.Q(title__icontains=search) |
            models.Q(description__icontains=search) |
            models.Q(ticket_number__icontains=search)
        )
    
    if status_filter:
        complaints = complaints.filter(status=status_filter)
    
    if category_filter:
        complaints = complaints.filter(category=category_filter)
    
    if sort_by:
        complaints = complaints.order_by(sort_by)
    
    categories = Complaint.objects.values_list('category', flat=True).distinct()
    statuses = Complaint._meta.get_field('status').choices
    
    return render(request, "manager/complaints.html", {
        "complaints": complaints,
        "categories": categories,
        "statuses": statuses,
        "search": search,
        "status_filter": status_filter,
        "category_filter": category_filter,
        "sort_by": sort_by
    })


@login_required
def manager_complaint_status(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (request.user.is_superuser or is_manager):
        return HttpResponseForbidden("Access Denied")
    
    c = get_object_or_404(Complaint, pk=pk)
    if request.method == "POST":
        status = request.POST.get("status")
        if status in ["PENDING", "IN_PROGRESS", "RESOLVED", "REJECTED", "CLOSED"]:
            c.status = status
            c.save()
            messages.success(request, f"Complaint {c.ticket_number} status updated to {status}")
    return redirect("manager_complaints")


@login_required
def business_register(request):
    if request.method == "POST":
        form = BusinessRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            business: Business = form.save(commit=False)
            from django.contrib.auth import get_user_model, login, authenticate
            User = get_user_model()
            if not request.user.is_authenticated:
                email = form.cleaned_data.get("owner_email")
                password = form.cleaned_data.get("owner_password")
                full_name = form.cleaned_data.get("owner_full_name") or ""
                phone = form.cleaned_data.get("owner_phone") or ""
                if User.objects.filter(email__iexact=email).exists():
                    form.add_error("owner_email", "An account with this email already exists. Please login first.")
                    return render(request, "business/register.html", {"form": form})
                username_base = (email or "").split("@")[0] or get_random_string(6).lower()
                username = username_base
                i = 1
                while User.objects.filter(username__iexact=username).exists():
                    username = f"{username_base}{i}"
                    i += 1
                first_name = ""
                last_name = ""
                parts = [p for p in full_name.strip().split(" ") if p]
                if parts:
                    first_name = parts[0]
                    last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
                user = User(username=username, email=email, first_name=first_name, last_name=last_name)
                # assign business role if available
                try:
                    role = Role.objects.get(role_name__iexact="business")
                except Role.DoesNotExist:
                    role = Role.objects.create(role_name="business", permissions_json={})
                user.role = role
                user.set_password(password)
                user.email_verified = False
                user.save()
                _send_verification_email(user)
                # auto-login the newly created user
                auth_user = authenticate(request, username=email, password=password) or authenticate(request, username=username, password=password)
                if auth_user:
                    login(request, auth_user)
                business.owner_phone = phone
                business.owner = user
            else:
                business.owner = request.user
            business.registration_number = _ensure_registration_number()
            business.status = "PENDING"
            # compute file hashes
            def fhash(f):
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
            business.logo_hash = fhash(request.FILES.get("logo"))
            business.photo_hash = fhash(request.FILES.get("photo"))
            business.shop_image_hash = fhash(request.FILES.get("shop_image"))
            business.id_document_hash = fhash(request.FILES.get("id_document"))
            business.proof_location_hash = fhash(request.FILES.get("proof_location"))
            business.save()
            
            _notify(business.owner, "Business registered successfully. The form is now ready for next entry.", "success")
            
            if is_super_admin(request.user) or getattr(request.user.role, "role_name", "").lower() == "manager":
                return redirect("manager_business_register")
            return redirect("/business/register/?submitted=1")
    else:
        form = BusinessRegistrationForm()
    return render(request, "business/register.html", {"form": form})


def directory(request):
    from django.db.models import Q
    q = request.GET.get("q", "")
    status = request.GET.get("status")
    lic_num_sq = License.objects.filter(business=OuterRef("pk")).values("license_number")[:1]
    qs = Business.objects.all().annotate(
        has_license=Exists(License.objects.filter(business=OuterRef("pk"))),
        lic_number=Subquery(lic_num_sq),
    )
    if q:
        qs = qs.filter(Q(business_name__icontains=q) | Q(registration_number__icontains=q))
    if status == "ACTIVE":
        qs = qs.filter(license__status="ACTIVE")
    if status == "EXPIRED":
        qs = qs.filter(license__status="EXPIRED")
    return render(request, "public/directory.html", {"businesses": qs})


def verify_license(request, license_number: str):
    lic = get_object_or_404(License, license_number=license_number)
    return render(request, "public/verify.html", {"license": lic})


@login_required
def license_pdf(request, license_number: str):
    lic = get_object_or_404(License, license_number=license_number)
    if lic.business.owner != request.user and (not request.user.is_staff):
        raise Http404()
    return license_pdf_response(lic)


def complaint_new(request):
    if request.method == "POST":
        form = ComplaintForm(request.POST, request.FILES)
        if form.is_valid():
            c = form.save(commit=False)
            c.ticket_number = f"TKT-{get_random_string(8).upper()}"
            c.save()
            return redirect("/complaints/new/?submitted=1")
    else:
        form = ComplaintForm()
    return render(request, "complaints/new.html", {"form": form})


def submit_complaint(request):
    if request.method == "POST":
        form = AnonymousComplaintForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                c = form.save(commit=False)
                c.ticket_number = f"TKT-{get_random_string(8).upper()}"
                c.save()
                
                # If there's an image in the form (renamed from images to image)
                if 'image' in request.FILES:
                    ComplaintImage.objects.create(complaint=c, image=request.FILES['image'])
            
            messages.success(request, "Your complaint has been submitted successfully")
            return redirect("home")
    else:
        form = AnonymousComplaintForm()
    
    return render(request, "submit_complaint.html", {"form": form})


# JWT API (basic)
def _make_jwt(user):
    payload = {
        "sub": str(user.pk),
        "username": user.username,
        "role": getattr(getattr(user, "role", None), "role_name", "admin" if user.is_superuser else "citizen"),
        "iat": int(time.time()),
        "exp": int(time.time()) + settings.REST_JWT.get("ACCESS_TTL_SECONDS", 3600),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


@csrf_exempt
def api_token(request):
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed"}, status=405)
    username = request.POST.get("username") or request.POST.get("email")
    password = request.POST.get("password")
    from django.contrib.auth import authenticate

    user = authenticate(request, username=username, password=password)
    if not user:
        return JsonResponse({"detail": "Invalid credentials"}, status=401)
    return JsonResponse({"access": _make_jwt(user)})


@csrf_exempt
def api_verify(request):
    token = request.POST.get("token")
    try:
        decoded = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return JsonResponse(decoded)
    except Exception as e:
        return JsonResponse({"detail": "Invalid token"}, status=401)


def _notify(user, message, type_="info"):
    from .models import Notification
    Notification.objects.create(user=user, message=message, type=type_)


def _get_managers():
    return User.objects.filter(role__role_name__in=["Super Admin", "Dowladda Hoose Officer", "Municipal Officer", "Officer", "Manager"])


def _notify_managers(message, type_="info"):
    for m in _get_managers():
        _notify(m, message, type_)


def _make_email_token(user):
    return signing.dumps({"uid": user.pk, "email": user.email}, salt="email-verify")

def _send_verification_email(user):
    token = _make_email_token(user)
    link = f"http://localhost:8000/email/verify/{token}/"
    subject = "Verify your email"
    body = f"Hello {user.get_full_name() or user.username},\n\nPlease verify your email by clicking the link:\n{link}\n\nIf you did not request this, ignore this email."
    send_mail(subject, body, None, [user.email], fail_silently=True)

def business_verify_pending(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return render(request, "business/verify_pending.html", {"email": request.user.email, "verified": getattr(request.user, "email_verified", False)})

@login_required
def business_resend_verification(request):
    _send_verification_email(request.user)
    return redirect("business_verify_pending")

def verify_email(request, token: str):
    try:
        data = signing.loads(token, salt="email-verify", max_age=60 * 60 * 24)
    except Exception:
        return render(request, "business/verify_pending.html", {"email": "", "verified": False, "error": "Invalid or expired verification link."})
    User = get_user_model()
    user = User.objects.filter(pk=data.get("uid"), email=data.get("email")).first()
    if not user:
        return render(request, "business/verify_pending.html", {"email": "", "verified": False, "error": "Invalid verification link."})
    user.email_verified = True
    user.save()
    _notify(user, "Email verified successfully", "success")
    return render(request, "business/verify_success.html", {"email": user.email})

def api_check_email(request):
    email = request.GET.get("email", "")
    User = get_user_model()
    exists = False
    if email:
        exists = User.objects.filter(email__iexact=email).exists()
    return JsonResponse({"exists": exists})

def api_check_business_name(request):
    name = request.GET.get("name", "")
    exists = False
    if name:
        exists = Business.objects.filter(business_name__iexact=name).exists()
    return JsonResponse({"exists": exists})

@login_required
def admin_businesses(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    qs = Business.objects.select_related("owner").all().order_by("-created_at")
    return render(request, "admin/businesses.html", {"businesses": qs})


@login_required
def manager_businesses_records(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")

    q = request.GET.get("q", "")
    businesses = Business.objects.select_related("owner").all().order_by("-created_at")
    if q:
        businesses = businesses.filter(models.Q(business_name__icontains=q) | models.Q(registration_number__icontains=q))

    return render(request, "manager/businesses_records.html", {"businesses": businesses, "q": q})


@login_required
def manager_business_edit(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    business = get_object_or_404(Business, pk=pk)
    if request.method == "POST":
        form = ManagerBusinessRegistrationForm(request.POST, request.FILES, instance=business)
        if form.is_valid():
            form.save()
            messages.success(request, f"Business {business.business_name} updated successfully.")
            return redirect("manager_businesses_records")
    else:
        form = ManagerBusinessRegistrationForm(instance=business)
        # Pre-fill owner fields if it's an existing business
        if business.owner:
            form.initial["owner_full_name"] = business.owner.get_full_name() or business.owner.username
            form.initial["owner_email"] = business.owner.email
            form.initial["owner_phone"] = business.owner_phone
    
    return render(request, "manager/business_register.html", {"form": form, "edit_mode": True, "business": business})


@login_required
def manager_business_delete(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    business = get_object_or_404(Business, pk=pk)
    if request.method == "POST":
        name = business.business_name
        business.delete()
        messages.warning(request, f"Business {name} deleted.")
        return redirect("manager_businesses_records")
    return render(request, "admin/confirm_delete.html", {"object": business, "type": "Business"})


@login_required
@require_POST
@transaction.atomic
def admin_business_action(request, pk, action):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Access Denied")
    b = get_object_or_404(Business, pk=pk)
    if action == "approve":
        b.status = "APPROVED"
        b.save()
        _notify(request.user, f"Business '{b.business_name}' approved", "success")
        if not hasattr(b, "license"):
            lic = _issue_license_for_business(b)
        _notify(b.owner, "Your business has been approved", "success")
    elif action == "reject":
        b.status = "REJECTED"
        b.save()
        _notify(request.user, f"Business '{b.business_name}' rejected", "warning")
        _notify(b.owner, "Your business registration was rejected", "warning")
    elif action == "suspend":
        b.status = "REJECTED"
        b.save()
        _notify(request.user, f"Business '{b.business_name}' suspended", "danger")
        _notify(b.owner, "Your business has been suspended", "warning")
    return redirect("admin_businesses")


@login_required
def admin_tax(request):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    
    # Auto-mark overdue taxes
    Tax.objects.filter(status="PENDING", due_date__lt=date.today()).update(status="OVERDUE")
    
    taxes = Tax.objects.select_related('business', 'grade').all().order_by('-created_at')
    payments = Payment.objects.select_related('tax__business').all().order_by('-payment_date')
    audit_logs = AuditLog.objects.filter(action__icontains="Tax").order_by('-timestamp')[:20]
    
    # Reports
    stats = {
        "total_collected": Payment.objects.filter(status="PAID").aggregate(Sum('amount_paid'))['amount_paid__sum'] or 0,
        "pending_taxes": Tax.objects.filter(status="PENDING").aggregate(Sum('amount'))['amount__sum'] or 0,
        "overdue_taxes": Tax.objects.filter(status="OVERDUE").aggregate(Sum('amount'))['amount__sum'] or 0,
        "paid_taxes_count": Tax.objects.filter(status="PAID").count(),
    }
    
    # Business by Grade
    grade_distribution = Tax.objects.values('grade__name').annotate(count=Count('id')).order_by('grade__name')
    
    return render(request, "admin/tax.html", {
        "taxes": taxes,
        "payments": payments,
        "audit_logs": audit_logs,
        "stats": stats,
        "grade_distribution": grade_distribution
    })


@login_required
def admin_tax_edit(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    
    tax = get_object_or_404(Tax, pk=pk)
    old_data = f"Grade: {tax.grade.name}, Amount: {tax.amount}, Deadline: {tax.payment_deadline}, Due: {tax.due_date}, Status: {tax.status}"
    
    if request.method == "POST":
        form = TaxUpdateForm(request.POST, instance=tax)
        if form.is_valid():
            tax = form.save()
            new_data = f"Grade: {tax.grade.name}, Amount: {tax.amount}, Deadline: {tax.payment_deadline}, Due: {tax.due_date}, Status: {tax.status}"
            
            AuditLog.objects.create(
                user=request.user,
                action=f"Override Tax Record (ID: {tax.pk})",
                old_value=old_data,
                new_value=new_data,
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Tax record for {tax.business.business_name} updated successfully.")
            return redirect("admin_tax")
    else:
        form = TaxUpdateForm(instance=tax)
    
    return render(request, "admin/tax_override_form.html", {"form": form, "title": "Override Tax Record"})


@login_required
def admin_tax_delete(request, pk):
    if not is_super_admin(request.user):
        return HttpResponseForbidden("Access Denied")
    
    tax = get_object_or_404(Tax, pk=pk)
    if request.method == "POST":
        old_data = f"Business: {tax.business.business_name}, Grade: {tax.grade.name}, Amount: {tax.amount}"
        tax.delete()
        
        AuditLog.objects.create(
            user=request.user,
            action=f"Delete Tax Record (ID: {pk})",
            old_value=old_data,
            new_value="DELETED",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        
        messages.warning(request, "Tax record deleted.")
        return redirect("admin_tax")
    return render(request, "admin/confirm_delete.html", {"object": tax, "type": "Tax Record"})


@login_required
def admin_complaints(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Access Denied")
    complaints = Complaint.objects.select_related("citizen").prefetch_related('additional_images').order_by("-created_at")
    
    search = request.GET.get("search", "")
    status_filter = request.GET.get("status", "")
    category_filter = request.GET.get("category", "")
    sort_by = request.GET.get("sort", "-created_at")
    
    if search:
        complaints = complaints.filter(
            models.Q(title__icontains=search) |
            models.Q(description__icontains=search) |
            models.Q(ticket_number__icontains=search)
        )
    
    if status_filter:
        complaints = complaints.filter(status=status_filter)
    
    if category_filter:
        complaints = complaints.filter(category=category_filter)
    
    if sort_by:
        complaints = complaints.order_by(sort_by)
    
    categories = Complaint.objects.values_list('category', flat=True).distinct()
    statuses = Complaint._meta.get_field('status').choices
    
    return render(request, "admin/complaints.html", {
        "complaints": complaints,
        "categories": categories,
        "statuses": statuses,
        "search": search,
        "status_filter": status_filter,
        "category_filter": category_filter,
        "sort_by": sort_by
    })


@login_required
def business_notifications(request):
    notes = request.user.notification_set.order_by("-created_at")
    return render(request, "business/notifications.html", {"notifications": notes})

@login_required
def business_edit(request, pk: int):
    b = get_object_or_404(Business, pk=pk)
    if b.owner != request.user:
        return HttpResponse(status=403)
    from .forms import BusinessUpdateForm
    if request.method == "POST":
        form = BusinessUpdateForm(request.POST, request.FILES, instance=b)
        if form.is_valid():
            form.save()
            _notify(request.user, "Business information updated", "success")
            return redirect("business_dashboard")
    else:
        form = BusinessUpdateForm(instance=b)
    return render(request, "business/edit.html", {"form": form, "business": b})

@login_required
def admin_announcements(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    announcements = Announcement.objects.all().order_by("-created_at")
    return render(request, "admin/announcements.html", {"announcements": announcements})


@login_required
def admin_announcement_new(request):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    if request.method == "POST":
        form = AnnouncementForm(request.POST, request.FILES)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.author = request.user
            announcement.save()
            
            # Notify business owners
            business_owners = User.objects.filter(role__role_name__iexact="business")
            for owner in business_owners:
                _notify(owner, f"New City Announcement: {announcement.title}", "info")
                
            messages.success(request, f"Announcement '{announcement.title}' published successfully.")
            return redirect("admin_announcements")
    else:
        form = AnnouncementForm()
    return render(request, "admin/announcement_form.html", {"form": form, "title": "Create New Announcement"})


@login_required
def admin_announcement_edit(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    announcement = get_object_or_404(Announcement, pk=pk)
    if request.method == "POST":
        form = AnnouncementForm(request.POST, request.FILES, instance=announcement)
        if form.is_valid():
            form.save()
            messages.success(request, f"Announcement '{announcement.title}' updated successfully.")
            return redirect("admin_announcements")
    else:
        form = AnnouncementForm(instance=announcement)
    return render(request, "admin/announcement_form.html", {"form": form, "title": "Edit Announcement"})


@login_required
def admin_announcement_delete(request, pk):
    is_manager = getattr(request.user.role, "role_name", "").lower() == "manager"
    if not (is_super_admin(request.user) or is_manager):
        return HttpResponseForbidden("Access Denied")
    announcement = get_object_or_404(Announcement, pk=pk)
    if request.method == "POST":
        title = announcement.title
        announcement.delete()
        messages.warning(request, f"Announcement '{title}' deleted.")
        return redirect("admin_announcements")
    return render(request, "admin/confirm_delete.html", {"object": announcement.title, "type": "Announcement"})
