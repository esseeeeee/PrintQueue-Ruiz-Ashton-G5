"""Create one test account per role plus sample data for the core feature.

Usage:  python manage.py seed_demo
Safe to run more than once: existing accounts and data are reused, never duplicated.
Passwords can be overridden with DEMO_PASSWORD_ADMIN / _SHOP / _STUDENT environment variables.
"""
import io
from decimal import Decimal

from decouple import config
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from pypdf import PdfWriter

from accounts.models import User
from printing.models import Document, Payment, PrintOrder, PrintPrice, PrintShop

ACCOUNTS = [
    # username, email, first, last, role, password env var, default test password
    ("admin_demo", "admin.demo@printqueue.test", "Ada", "Admin", User.Role.ADMIN,
     "DEMO_PASSWORD_ADMIN", "AdminDemo#2026"),
    ("shop_demo", "shop.demo@printqueue.test", "Sam", "Shopowner", User.Role.SHOP_OWNER,
     "DEMO_PASSWORD_SHOP", "ShopDemo#2026"),
    ("student_demo", "student.demo@printqueue.test", "Stella", "Student", User.Role.STUDENT,
     "DEMO_PASSWORD_STUDENT", "StudentDemo#2026"),
]

PRICES = {
    ("Short", "Black & White"): "2.00", ("Short", "Full Color"): "8.00",
    ("A4", "Black & White"): "2.50", ("A4", "Full Color"): "9.00",
    ("Long", "Black & White"): "3.00", ("Long", "Full Color"): "10.00",
}

DOCUMENTS = [("Thesis-Chapter-1.pdf", 12), ("Lab-Report.pdf", 4), ("Reviewer-Midterms.pdf", 20)]


def make_pdf(pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class Command(BaseCommand):
    help = "Create test accounts (one per role) and sample shops, prices, documents and orders."

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for username, email, first, last, role, env_var, default_pw in ACCOUNTS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "first_name": first, "last_name": last, "role": role},
            )
            user.role = role
            user.is_staff = user.is_superuser = role == User.Role.ADMIN
            user.set_password(config(env_var, default=default_pw))
            user.save()
            users[role] = user
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account: {username}")

        owner, student = users[User.Role.SHOP_OWNER], users[User.Role.STUDENT]

        shop, _ = PrintShop.objects.get_or_create(
            owner=owner, name="Campus Print Hub",
            defaults={"location": "Ground floor, Main Building"},
        )
        PrintShop.objects.get_or_create(
            owner=owner, name="Library Copy Center", defaults={"location": "2nd floor, Library"},
        )
        prices = {}
        for (size, color), amount in PRICES.items():
            prices[(size, color)], _ = PrintPrice.objects.get_or_create(
                shop=shop, paper_size=size, color_option=color,
                defaults={"price_per_page": Decimal(amount)},
            )

        if PrintOrder.objects.filter(user=student).exists():
            self.stdout.write("Sample orders already exist - skipped.")
            return

        docs = []
        for name, pages in DOCUMENTS:
            doc = Document(user=student, file_name=name, page_count=pages)
            doc.file.save(f"demo-{name.lower()}", ContentFile(make_pdf(pages)), save=False)
            doc.save()
            docs.append(doc)

        S = PrintOrder.Status
        plan = [
            (docs[0], ("Short", "Black & White"), S.PENDING),
            (docs[1], ("A4", "Full Color"), S.PRINTING),
            (docs[2], ("Long", "Black & White"), S.READY),
            (docs[1], ("Short", "Black & White"), S.COMPLETED),
            (docs[0], ("A4", "Black & White"), S.CANCELLED),
        ]
        for doc, price_key, status in plan:
            order = PrintOrder.objects.create(
                user=student, shop=shop, document=doc, price=prices[price_key])
            if status == S.COMPLETED:
                order.status = S.READY
                order.save(update_fields=["status"])
                Payment.objects.create(order=order, amount_paid=order.total_amount, collected_by=owner)
            order.status = status
            order.save(update_fields=["status"])
        self.stdout.write(self.style.SUCCESS("Sample shops, prices, documents and orders created."))
