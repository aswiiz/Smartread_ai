"""Default user and preferences."""
from django.test import TestCase

from app.accounts.models import UserPreference, get_default_user


class AccountTests(TestCase):
    def test_login_and_register_routes_removed(self):
        self.assertEqual(self.client.get("/accounts/login/").status_code, 404)
        self.assertEqual(self.client.get("/accounts/register/").status_code, 404)

    def test_default_user_can_be_created_and_preferred(self):
        user = get_default_user()
        pref, _ = UserPreference.objects.get_or_create(user=user)
        self.assertEqual(user.username, "default")
        self.assertEqual(pref.language, "en")
