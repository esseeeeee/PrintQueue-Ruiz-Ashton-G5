import shutil
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import User
from printing.models import Document, Payment, PrintOrder, PrintPrice, PrintShop

TEMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class SeedDemoTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def test_creates_one_account_per_role_and_sample_data(self):
        call_command("seed_demo", stdout=open(tempfile.mktemp(), "w"))
        for role in User.Role.values:
            self.assertEqual(User.objects.filter(role=role, username__endswith="_demo").count(), 1)
        self.assertTrue(self.client.login(username="student_demo", password="StudentDemo#2026"))
        self.assertEqual(PrintShop.objects.count(), 2)
        self.assertEqual(PrintPrice.objects.count(), 6)
        self.assertEqual(Document.objects.count(), 3)
        self.assertEqual(
            set(PrintOrder.objects.values_list("status", flat=True)), set(PrintOrder.Status.values))
        self.assertEqual(Payment.objects.count(), 1)

    def test_running_twice_does_not_duplicate(self):
        for _ in range(2):
            call_command("seed_demo", stdout=open(tempfile.mktemp(), "w"))
        self.assertEqual(User.objects.count(), 3)
        self.assertEqual(PrintOrder.objects.count(), 5)
        self.assertEqual(Document.objects.count(), 3)
