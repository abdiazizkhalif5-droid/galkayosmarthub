import io
from datetime import date
from django.http import FileResponse
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
import qrcode
from django.core.files.base import ContentFile


def generate_qr_image(data: str):
    img = qrcode.make(data)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return ContentFile(buf.getvalue(), name="qr.png")


def license_pdf_response(license_obj):
    buf = io.BytesIO()
    p = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    p.setFont("Helvetica-Bold", 18)
    p.drawString(50, height - 80, "Gaalkacyo Smart Hub")
    p.setFont("Helvetica", 12)
    p.drawString(50, height - 120, f"License Number: {license_obj.license_number}")
    p.drawString(50, height - 140, f"Business: {license_obj.business.business_name}")
    p.drawString(50, height - 160, f"Issue Date: {license_obj.issue_date.isoformat()}")
    p.drawString(50, height - 180, f"Expiry Date: {license_obj.expiry_date.isoformat()}")
    p.drawString(50, height - 200, f"Status: {license_obj.status}")
    p.drawString(50, height - 240, "Scan the QR to verify")
    qr_img = qrcode.make(f"/verify/{license_obj.license_number}/")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    p.drawInlineImage(ImageReader(qr_buf), 50, height - 450, 200, 200)
    p.showPage()
    p.save()
    buf.seek(0)
    return FileResponse(buf, as_attachment=True, filename=f"license_{license_obj.license_number}.pdf")


def receipt_pdf_response(payment_obj):
    buf = io.BytesIO()
    p = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    business = payment_obj.tax.business
    owner = business.owner
    
    p.setFont("Helvetica-Bold", 20)
    p.drawCentredString(width / 2, height - 60, "Gaalkacyo Smart Hub")
    
    p.setFont("Helvetica-Bold", 16)
    p.drawCentredString(width / 2, height - 90, "Tax Payment Confirmation Receipt")
    
    p.setFont("Helvetica", 12)
    y = height - 130
    
    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, y, "Business Owner Information")
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(50, y, f"Full Name: {owner.first_name} {owner.last_name}")
    y -= 18
    p.drawString(50, y, f"Business Name: {business.business_name}")
    y -= 18
    p.drawString(50, y, f"Business ID: {business.registration_number}")
    y -= 18
    p.drawString(50, y, f"Phone Number: {owner.phone or business.owner_phone or '-'}")
    y -= 30
    
    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, y, "Tax Payment Details")
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(50, y, f"Tax Grade: Grade {payment_obj.tax.grade.name}")
    y -= 18
    p.drawString(50, y, f"Amount Paid: ${payment_obj.amount_paid}")
    y -= 18
    p.drawString(50, y, f"Payment Duration: {payment_obj.tax.get_payment_deadline_display()}")
    y -= 18
    p.drawString(50, y, "Payment Method: Golis Sahal")
    y -= 18
    p.drawString(50, y, f"Receipt Number: {payment_obj.receipt_number}")
    y -= 18
    p.drawString(50, y, f"Payment Date: {payment_obj.payment_date.date()}")
    y -= 18
    p.drawString(50, y, f"Due Date: {payment_obj.tax.due_date}")
    y -= 18
    p.drawString(50, y, f"Payment Status: PAID")
    y -= 30
    
    if payment_obj.approved_by:
        p.setFont("Helvetica-Bold", 12)
        p.drawString(50, y, "Manager Approval")
        y -= 20
        p.setFont("Helvetica", 11)
        p.drawString(50, y, f"Approved By: {payment_obj.approved_by.first_name} {payment_obj.approved_by.last_name}")
        y -= 18
        if payment_obj.approval_date:
            p.drawString(50, y, f"Approval Date: {payment_obj.approval_date.date()}")
    
    p.showPage()
    p.save()
    buf.seek(0)
    return FileResponse(buf, as_attachment=True, filename=f"receipt_{payment_obj.receipt_number}.pdf")
