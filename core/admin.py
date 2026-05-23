from django.contrib import admin
from .models import Role, User, Business, License, TaxPayment, Complaint, Notification, Feedback, AuditLog

admin.site.register(Role)
admin.site.register(User)
admin.site.register(Business)
admin.site.register(License)
admin.site.register(TaxPayment)
admin.site.register(Complaint)
admin.site.register(Notification)
admin.site.register(Feedback)
admin.site.register(AuditLog)

