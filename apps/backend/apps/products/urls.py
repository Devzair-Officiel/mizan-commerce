from django.urls import path
from .views import (
    ProductListCreateView, ProductDetailView, ProductDeactivateView, ProductReactivateView,  # noqa: E501
    ProductImageUploadView, ProductImageSignedUrlView, ProductSummaryView,
    ProductImageDetailView, ProductImageFileView,
    ProductFacetsView, ProductVariantListCreateView, ProductVariantDetailView,
    ProductFromInvoiceLineView, ProductConversionPreviewView, ProductConversionView,
)

urlpatterns = [
    path('', ProductListCreateView.as_view(), name='product-list'),
    path('summary/', ProductSummaryView.as_view(), name='product-summary'),
    path('facets/', ProductFacetsView.as_view(), name='product-facets'),
    path('from-invoice-line/', ProductFromInvoiceLineView.as_view(), name='product-from-invoice-line'),  # noqa: E501
    path('<uuid:pk>/', ProductDetailView.as_view(), name='product-detail'),
    path('<uuid:pk>/deactivate/', ProductDeactivateView.as_view(), name='product-deactivate'),  # noqa: E501
    path('<uuid:pk>/common-stock-conversion/preview/', ProductConversionPreviewView.as_view(), name='product-conversion-preview'),  # noqa: E501
    path('<uuid:pk>/common-stock-conversion/', ProductConversionView.as_view(), name='product-conversion'),  # noqa: E501
    path('<uuid:pk>/reactivate/', ProductReactivateView.as_view(), name='product-reactivate'),  # noqa: E501
    path('<uuid:pk>/images/', ProductImageUploadView.as_view(), name='product-image-upload'),  # noqa: E501
    path('<uuid:pk>/images/<uuid:image_pk>/', ProductImageDetailView.as_view(), name='product-image-detail'),  # noqa: E501
    path('<uuid:pk>/images/<uuid:image_pk>/file/', ProductImageFileView.as_view(), name='product-image-file'),  # noqa: E501
    path('<uuid:pk>/images/<uuid:image_pk>/url/', ProductImageSignedUrlView.as_view(), name='product-image-url'),  # noqa: E501
    path('<uuid:pk>/variants/', ProductVariantListCreateView.as_view(), name='product-variant-list'),  # noqa: E501
    path('<uuid:pk>/variants/<uuid:variant_pk>/', ProductVariantDetailView.as_view(), name='product-variant-detail'),  # noqa: E501
]
