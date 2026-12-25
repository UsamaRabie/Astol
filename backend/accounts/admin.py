from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """
    Django admin for the custom user model.
    The email is a required field here as well, so an account created from
    /admin/ can never be saved without it.
    """

    ordering = ('-date_joined',)
    list_display = ('username', 'email', 'full_name', 'role', 'is_active', 'is_staff')
    list_filter = ('role', 'is_active', 'is_staff', 'is_superuser')
    search_fields = ('username', 'email', 'full_name', 'department')
    readonly_fields = ('last_login', 'date_joined', 'updated_at')

    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('البيانات الأساسية', {'fields': ('full_name', 'email', 'phone', 'department', 'role')}),
        ('الصلاحيات', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('التواريخ', {'fields': ('last_login', 'date_joined', 'updated_at')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'full_name', 'role', 'password1', 'password2', 'is_active'),
        }),
    )
