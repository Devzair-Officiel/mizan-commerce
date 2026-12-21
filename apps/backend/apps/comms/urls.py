from django.urls import path

from .document_email_views import DocumentEmailListCreateView, DocumentEmailPrepareView
from .document_link_views import (
    DocumentLinkListCreateView,
    DocumentLinkRevokeView,
    PublicDocumentPdfView,
)
from .views import (
    MessageComposeView,
    MessagePreviewView,
    MessageSettingsView,
    PreparedMessageDetailView,
    PreparedMessageListCreateView,
    PreparedMessageMarkSentView,
)

urlpatterns = [
    path(
        'document-emails/prepare/',
        DocumentEmailPrepareView.as_view(),
        name='document-email-prepare',
    ),
    path(
        'document-emails/',
        DocumentEmailListCreateView.as_view(),
        name='document-email-list',
    ),
    path(
        'document-links/',
        DocumentLinkListCreateView.as_view(),
        name='document-link-list',
    ),
    path(
        'document-links/revoke/',
        DocumentLinkRevokeView.as_view(),
        name='document-link-revoke',
    ),
    # Sans authentification : le jeton est la seule clé (lot 11).
    path(
        'public/documents/<str:token>/pdf/',
        PublicDocumentPdfView.as_view(),
        name='public-document-pdf',
    ),
    path('messages/settings/', MessageSettingsView.as_view(), name='message-settings'),
    path('messages/preview/', MessagePreviewView.as_view(), name='message-preview'),
    path('messages/compose/', MessageComposeView.as_view(), name='message-compose'),
    path(
        'messages/prepared/',
        PreparedMessageListCreateView.as_view(),
        name='prepared-message-list',
    ),
    path(
        'messages/prepared/<uuid:pk>/',
        PreparedMessageDetailView.as_view(),
        name='prepared-message-detail',
    ),
    path(
        'messages/prepared/<uuid:pk>/mark-sent/',
        PreparedMessageMarkSentView.as_view(),
        name='prepared-message-mark-sent',
    ),
]
