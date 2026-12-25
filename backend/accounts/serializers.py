from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from core.serializers import CleanNullFieldsMixin
from .models import User


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Login with the username OR the email address, plus the password.

    The request keeps the same "username" key for backward compatibility
    (the Angular login form sends it), but its value may be either the
    account username or the account email.
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['full_name'] = user.full_name
        token['email'] = user.email
        token['role'] = user.role
        token['department'] = user.department
        return token

    def validate(self, attrs):
        identifier = attrs.get(self.username_field)
        password = attrs.get('password') or ''

        user = User.objects.get_by_login_identifier(identifier)

        if user is None or not user.check_password(password):
            raise AuthenticationFailed(
                'اسم المستخدم/البريد الإلكتروني أو كلمة المرور غير صحيحة',
                code='authorization',
            )

        if not user.is_active:
            raise AuthenticationFailed(
                'هذا الحساب معطل، يرجى مراجعة مدير النظام',
                code='authorization',
            )

        # Authenticate against the real username so the rest of the
        # SimpleJWT pipeline (and any custom auth backend) works unchanged.
        attrs[self.username_field] = user.username

        data = super().validate(attrs)

        data['user'] = {
            'id': self.user.id,
            'username': self.user.username,
            'full_name': self.user.full_name,
            'email': self.user.email,
            'role': self.user.role,
            'phone': self.user.phone,
            'department': self.user.department,
            'is_admin': self.user.is_admin,
            'is_operator': self.user.is_operator,
            'is_reporter': self.user.is_reporter,
        }
        return data


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'full_name', 'role', 'role_display',
            'phone', 'department', 'is_active', 'date_joined', 'updated_at',
            'is_admin', 'is_operator', 'is_reporter'
        ]
        read_only_fields = ['id', 'date_joined', 'updated_at', 'is_admin', 'is_operator', 'is_reporter']


class UserCreateUpdateSerializer(CleanNullFieldsMixin, serializers.ModelSerializer):
    """
    Admin-only account management.

    - Creating an account (Admin / Operator / Reporter) requires the email
      and a password, not just a username.
    - Updating an account (e.g. activating or deactivating it) does not force
      the admin to resend the email.
    """

    password = serializers.CharField(write_only=True, required=False, allow_blank=False, min_length=6)
    email = serializers.EmailField(required=True, allow_blank=False, max_length=254)
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True, default="")
    department = serializers.CharField(required=False, allow_blank=True, allow_null=True, default="")

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'full_name', 'role',
            'phone', 'department', 'is_active', 'password'
        ]
        extra_kwargs = {
            'username': {'required': True, 'allow_blank': False, 'validators': []},
            'full_name': {'required': True, 'allow_blank': False},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance is not None:
            # Update: the email is only validated when it is actually sent.
            self.fields['email'].required = False
            self.fields['username'].required = False
            self.fields['full_name'].required = False
        else:
            # Create: an account without a password could never log in.
            self.fields['password'].required = True

    def _other_users(self):
        qs = User.objects.all()
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        return qs

    def validate_username(self, value):
        username = (value or '').strip()
        if not username:
            raise serializers.ValidationError('اسم المستخدم مطلوب')
        others = self._other_users()
        if others.filter(username__iexact=username).exists():
            raise serializers.ValidationError('اسم المستخدم ده مستخدم بالفعل، اختر اسمًا آخر')
        # Keep "login with username or email" unambiguous.
        if others.filter(email__iexact=username).exists():
            raise serializers.ValidationError('اسم المستخدم مطابق لبريد حساب آخر، اختر اسمًا مختلفًا')
        return username

    def validate_email(self, value):
        email = (value or '').strip().lower()
        if not email:
            raise serializers.ValidationError('البريد الإلكتروني مطلوب لإنشاء الحساب')
        others = self._other_users()
        if others.filter(email__iexact=email).exists():
            raise serializers.ValidationError('البريد الإلكتروني ده مستخدم بالفعل لحساب آخر')
        if others.filter(username__iexact=email).exists():
            raise serializers.ValidationError('البريد الإلكتروني مطابق لاسم مستخدم حساب آخر')
        return email

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        return User.objects.create_user(password=password, **validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=6)
