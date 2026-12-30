from django.urls import path

from .data_request_views import DataExportDownloadView, DataExportView
from .invoice_views import InvoiceExamplePdfView, InvoiceSettingsView
from .shop_deletion_views import ShopDeletionCancelView, ShopDeletionView

from .views import (
    AdminShopListView,
    OnboardingView,
    ShopDetailView,
    ShopLogoView,
    ShopMemberDetailView,
    ShopMemberListView,
)

urlpatterns = [
    path('', ShopDetailView.as_view(), name='shop-detail'),
    path('invoice-settings/', InvoiceSettingsView.as_view(), name='invoice-settings'),
    path(
        'invoice-settings/example/',
        InvoiceExamplePdfView.as_view(),
        name='invoice-example',
    ),
    path('data-exports/', DataExportView.as_view(), name='data-exports'),
    path(
        'data-exports/<uuid:pk>/download/',
        DataExportDownloadView.as_view(),
        name='data-export-download',
    ),
    path('deletion/', ShopDeletionView.as_view(), name='shop-deletion'),
    path(
        'deletion/cancel/',
        ShopDeletionCancelView.as_view(),
        name='shop-deletion-cancel',
    ),
    path('logo/', ShopLogoView.as_view(), name='shop-logo'),
    path('onboarding/', OnboardingView.as_view(), name='shop-onboarding'),
    path('members/', ShopMemberListView.as_view(), name='shop-members'),
    path(
        'members/<uuid:pk>/', ShopMemberDetailView.as_view(), name='shop-member-detail'
    ),  # noqa: E501
    path('admin/all/', AdminShopListView.as_view(), name='admin-shop-list'),
]
