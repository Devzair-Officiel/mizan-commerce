from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.core.recaptcha import verify_recaptcha_token
from apps.customers.serializers import validated_phone

from .services import (
    WrongPassword, confirm_password, ensure_login_allowed, forget_login_failures,
)

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    recaptcha_token = serializers.CharField(write_only=True, required=False, allow_blank=True)  # noqa: E501

    class Meta:
        model = User
        fields = ('email', 'password', 'full_name', 'phone', 'recaptcha_token')

    def validate(self, attrs):
        token = attrs.get('recaptcha_token', '')
        if not verify_recaptcha_token(token, expected_action='register'):
            raise serializers.ValidationError(
                {'recaptcha_token': 'Vérification anti-bot échouée. Réessayez.'}
            )
        return attrs

    def create(self, validated_data):
        validated_data.pop('recaptcha_token', None)
        return User.objects.create_user(**validated_data)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            'id', 'email', 'full_name', 'phone', 'email_verified_at', 'created_at',
            'theme_mode', 'primary_color', 'background_theme',
            'primary_color_custom_hex', 'background_custom_hex', 'language',
            'sales_period', 'sidebar_collapsed',
        )
        read_only_fields = ('id', 'email_verified_at', 'created_at')

    def validate_phone(self, value: str) -> str:
        # Le profil envoie le numéro avec son indicatif (sélecteur de pays).
        return validated_phone(value)

    def validate(self, attrs):
        # Fusionne avec les valeurs existantes de l'instance (PATCH partiel).
        instance = self.instance
        primary_color = attrs.get(
            'primary_color',
            getattr(instance, 'primary_color', None) if instance else None,
        )
        primary_hex = attrs.get(
            'primary_color_custom_hex',
            getattr(instance, 'primary_color_custom_hex', None) if instance else None,
        )
        bg_theme = attrs.get(
            'background_theme',
            getattr(instance, 'background_theme', None) if instance else None,
        )
        bg_hex = attrs.get(
            'background_custom_hex',
            getattr(instance, 'background_custom_hex', None) if instance else None,
        )

        if primary_color == 'custom' and not primary_hex:
            raise serializers.ValidationError({
                'primary_color_custom_hex': (
                    'Ce champ est requis quand primary_color est « custom ».'
                ),
            })
        if bg_theme == 'custom' and not bg_hex:
            raise serializers.ValidationError({
                'background_custom_hex': (
                    'Ce champ est requis quand background_theme est « custom ».'
                ),
            })
        return attrs


class MeSerializer(UserSerializer):
    """`/api/me/` — étend `UserSerializer` avec l'appartenance boutique (rôle + modules)."""  # noqa: E501

    membership = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ('membership',)

    def get_membership(self, user):
        from apps.shops.models import ShopMember

        m = ShopMember.objects.filter(user=user).select_related('shop').first()
        if m is None:
            return None
        return {
            'shop_id': str(m.shop.id),
            'shop_name': m.shop.name,
            'role': m.role,
            'is_admin': m.is_admin,
            'permissions': list(m.permissions or []),
            # Onboarding : `onboarding_completed_at` null = wizard à présenter.
            'catalog_kind': m.shop.catalog_kind,
            'fulfillment_mode': m.shop.fulfillment_mode,
            'onboarding_completed_at': (
                m.shop.onboarding_completed_at.isoformat()
                if m.shop.onboarding_completed_at else None
            ),
        }


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, validators=[validate_password])  # noqa: E501


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, validators=[validate_password])  # noqa: E501


class LoginSerializer(TokenObtainPairSerializer):
    """Connexion JWT : blocage d'axes contrôlé avant le mot de passe (`LoginLocked`),
    échecs du couple (compte, adresse) effacés après un succès."""

    def validate(self, attrs: dict) -> dict:
        request = self.context['request']
        username = attrs[self.username_field]
        ensure_login_allowed(request, username)
        data = super().validate(attrs)
        forget_login_failures(request, username)
        return data


class PasswordConfirmationSerializer(serializers.Serializer):
    """Mot de passe redemandé avant une action irréversible (`confirm_password`).

    Laisse passer `LoginLocked` : la vue répond 429 (`login_locked_response`).
    """

    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_password(self, value: str) -> str:
        try:
            confirm_password(self.context['request'], value)
        except WrongPassword:
            raise serializers.ValidationError(
                'Mot de passe incorrect.', code='wrong_password'
            ) from None
        return value
