from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .models import User

LOGIN_URL = '/api/auth/login/'
USERS_URL = '/api/users/'


def field_errors(response):
    """The project wraps DRF errors as {success, status_code, message, errors}."""
    data = response.data or {}
    return data.get('errors', data)


class AccountCreationTests(TestCase):
    """إنشاء الحسابات من لوحة الأدمن: الإيميل إجباري."""

    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username='admin',
            email='admin@astol.sa',
            password='Admin@123456',
            full_name='مدير النظام',
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )

    def _create_user(self, **overrides):
        payload = {
            'username': 'new.reporter',
            'email': 'new.reporter@astol.sa',
            'full_name': 'مراقب جديد',
            'role': 'REPORTER',
            'password': 'Reporter@123456',
            'is_active': True,
        }
        payload.update(overrides)
        return self.client.post(USERS_URL, payload, format='json')

    def test_admin_creates_reporter_with_email(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user()
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data['email'], 'new.reporter@astol.sa')
        self.assertEqual(res.data['role'], 'REPORTER')

        user = User.objects.get(username='new.reporter')
        self.assertTrue(user.check_password('Reporter@123456'))
        self.assertEqual(user.email, 'new.reporter@astol.sa')

    def test_admin_creates_operator_with_email(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(username='new.operator', email='new.operator@astol.sa', role='OPERATOR')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertTrue(User.objects.filter(username='new.operator', email='new.operator@astol.sa').exists())

    def test_email_is_required(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(email=None)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', field_errors(res))
        self.assertFalse(User.objects.filter(username='new.reporter').exists())

    def test_blank_email_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        for blank in ['', '   ']:
            res = self._create_user(email=blank)
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, blank)
            self.assertIn('email', field_errors(res))
        self.assertFalse(User.objects.filter(username='new.reporter').exists())

    def test_invalid_email_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(email='not-an-email')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', field_errors(res))

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(email='ADMIN@astol.sa')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', field_errors(res))

    def test_duplicate_username_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(username='admin')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', field_errors(res))

    def test_username_matching_another_email_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(username='admin@astol.sa', email='other@astol.sa')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', field_errors(res))

    def test_email_matching_another_username_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(username='other.user', email='admin')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', field_errors(res))

    def test_password_is_required_on_create(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(password=None)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', field_errors(res))

    def test_email_is_normalized(self):
        self.client.force_authenticate(user=self.admin)
        res = self._create_user(email='  New.Reporter@ASTOL.SA  ')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        self.assertEqual(res.data['email'], 'new.reporter@astol.sa')

    def test_operator_and_reporter_cannot_create_accounts(self):
        for role in [User.Role.OPERATOR, User.Role.REPORTER]:
            staff = User.objects.create_user(
                username=f'{role.lower()}.tester',
                email=f'{role.lower()}.tester@astol.sa',
                password='Tester@123456',
                full_name='مستخدم اختبار',
                role=role,
            )
            client = APIClient()
            client.force_authenticate(user=staff)
            res = client.post(USERS_URL, {
                'username': f'blocked.{role.lower()}',
                'email': f'blocked.{role.lower()}@astol.sa',
                'full_name': 'محاولة إنشاء',
                'role': 'REPORTER',
                'password': 'Reporter@123456',
            }, format='json')
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN, role)
        self.assertFalse(User.objects.filter(username__startswith='blocked.').exists())

    def test_anonymous_cannot_create_accounts(self):
        res = self._create_user()
        self.assertIn(res.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_toggle_active_without_resending_email(self):
        self.client.force_authenticate(user=self.admin)
        created = self._create_user().data

        res = self.client.put(f'{USERS_URL}{created["id"]}/', {'is_active': False}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertFalse(User.objects.get(pk=created['id']).is_active)
        # تعطيل الحساب ما يمسحش الإيميل
        self.assertEqual(User.objects.get(pk=created['id']).email, 'new.reporter@astol.sa')

    def test_update_to_duplicate_email_is_rejected(self):
        self.client.force_authenticate(user=self.admin)
        created = self._create_user().data
        res = self.client.put(f'{USERS_URL}{created["id"]}/', {'email': 'admin@astol.sa'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', field_errors(res))

    def test_admin_can_change_password_on_update(self):
        self.client.force_authenticate(user=self.admin)
        created = self._create_user().data
        res = self.client.put(f'{USERS_URL}{created["id"]}/', {'password': 'NewPass@12345'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertTrue(User.objects.get(pk=created['id']).check_password('NewPass@123456') is False)
        self.assertTrue(User.objects.get(pk=created['id']).check_password('NewPass@12345'))

    def test_users_list_shows_email(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(USERS_URL)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['results'][0]['email'], 'admin@astol.sa')


class LoginTests(TestCase):
    """الدخول باسم المستخدم أو البريد الإلكتروني + كلمة المرور."""

    def setUp(self):
        self.client = APIClient()
        self.reporter = User.objects.create_user(
            username='sara.reporter',
            email='sara.reporter@astol.sa',
            password='Reporter@123456',
            full_name='سارة الدوسري',
            role=User.Role.REPORTER,
        )

    def _login(self, identifier, password):
        return self.client.post(LOGIN_URL, {'username': identifier, 'password': password}, format='json')

    def test_login_with_username(self):
        res = self._login('sara.reporter', 'Reporter@123456')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertIn('access', res.data)
        self.assertEqual(res.data['user']['username'], 'sara.reporter')
        self.assertEqual(res.data['user']['role'], 'REPORTER')

    def test_login_with_email(self):
        res = self._login('sara.reporter@astol.sa', 'Reporter@123456')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
        self.assertEqual(res.data['user']['username'], 'sara.reporter')

    def test_login_with_email_is_case_insensitive(self):
        res = self._login('Sara.Reporter@ASTOL.SA', 'Reporter@123456')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)

    def test_login_with_username_is_case_insensitive(self):
        res = self._login('SARA.REPORTER', 'Reporter@123456')
        self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)

    def test_wrong_password_is_rejected(self):
        res = self._login('sara.reporter@astol.sa', 'WrongPass@123')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn('access', res.data)

    def test_unknown_identifier_is_rejected(self):
        for identifier in ['ghost', 'ghost@astol.sa', 'ghost.reporter']:
            res = self._login(identifier, 'Reporter@123456')
            self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED, identifier)
            self.assertNotIn('access', res.data)

    def test_empty_identifier_is_rejected(self):
        for identifier in ['', '   ']:
            res = self._login(identifier, 'Reporter@123456')
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, identifier)
            self.assertNotIn('access', res.data)

    def test_inactive_account_gets_clear_message(self):
        self.reporter.is_active = False
        self.reporter.save()
        res = self._login('sara.reporter@astol.sa', 'Reporter@123456')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn('معطل', str(res.data.get('message')))
        self.assertNotIn('access', res.data)

    def test_newly_created_account_can_log_in_with_username_and_email(self):
        admin = User.objects.create_user(
            username='admin2', email='admin2@astol.sa', password='Admin@123456',
            full_name='مدير ثاني', role=User.Role.ADMIN, is_staff=True, is_superuser=True,
        )
        client = APIClient()
        client.force_authenticate(user=admin)
        res = client.post(USERS_URL, {
            'username': 'omar.operator',
            'email': 'omar.operator@astol.sa',
            'full_name': 'عمر العتيبي',
            'role': 'OPERATOR',
            'password': 'Operator@123456',
            'phone': '0500000000',
            'department': 'الحركة',
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)

        for identifier in ['omar.operator', 'omar.operator@astol.sa']:
            login = self._login(identifier, 'Operator@123456')
            self.assertEqual(login.status_code, status.HTTP_200_OK, identifier)
            self.assertEqual(login.data['user']['role'], 'OPERATOR')

        # والحساب الجديد يقدر يدخل على بياناته هو
        token = self._login('omar.operator@astol.sa', 'Operator@123456').data['access']
        me = APIClient()
        me.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        res = me.get('/api/auth/me/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['email'], 'omar.operator@astol.sa')


class DemoAccountLoginTests(TestCase):
    """الحسابات التجريبية المرفوعة مع المشروع تدخل باليوزرنيم وبالإيميل."""

    def test_demo_accounts_have_emails_and_can_log_in(self):
        accounts = [
            ('admin', 'admin@astol.sa', 'Admin@123456'),
            ('operator', 'operator@astol.sa', 'Operator@123456'),
            ('reporter', 'reporter@astol.sa', 'Reporter@123456'),
        ]
        for username, email, password in accounts:
            User.objects.create_user(username=username, email=email, password=password, full_name=username)

        for username, email, password in accounts:
            for identifier in (username, email):
                res = APIClient().post(LOGIN_URL, {'username': identifier, 'password': password}, format='json')
                self.assertEqual(res.status_code, status.HTTP_200_OK, f'{identifier} / {password}')


class UserManagerGuardTests(TestCase):
    def test_create_user_requires_username(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(username='', email='x@astol.sa', password='Pass@123456')

    def test_create_user_requires_email(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(username='no.email', email='', password='Pass@123456')
        self.assertFalse(User.objects.filter(username='no.email').exists())

    def test_get_by_login_identifier_prefers_username(self):
        User.objects.create_user(username='dual', email='dual@astol.sa', password='Pass@123456', full_name='dual')
        found = User.objects.get_by_login_identifier('dual')
        self.assertEqual(found.username, 'dual')
        self.assertEqual(User.objects.get_by_login_identifier('DUAL@ASTOL.SA').username, 'dual')
        self.assertIsNone(User.objects.get_by_login_identifier('missing'))
