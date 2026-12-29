"""Utilitaires de stockage partagés (S3 / OVH Object Storage).

Réutilisable par toute app qui upload des fichiers (logos, images produits,
PDF zakat, factures fournisseurs, etc.).
"""
from __future__ import annotations

import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def _get_s3_client():
    import boto3
    return boto3.client(
        's3',
        endpoint_url=settings.AWS_S3_ENDPOINT_URL,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
    )


def is_storage_configured() -> bool:
    return bool(settings.AWS_S3_ENDPOINT_URL and settings.AWS_ACCESS_KEY_ID)


def upload_fileobj(fileobj, object_key: str, content_type: str) -> str:
    """Upload un fichier vers le bucket privé. Retourne l'object_key."""
    s3 = _get_s3_client()
    s3.upload_fileobj(
        fileobj,
        settings.AWS_STORAGE_BUCKET_NAME,
        object_key,
        ExtraArgs={'ContentType': content_type, 'ACL': 'private'},
    )
    return object_key


def get_signed_url(
    object_key: str, expires_in: int = 3600, *, download_name: str | None = None
) -> str:
    """URL de lecture limitée dans le temps ; `download_name` (ASCII, sans
    guillemet) : le navigateur enregistre le fichier sous ce nom."""
    params = {'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': object_key}
    if download_name:
        params['ResponseContentDisposition'] = f'attachment; filename="{download_name}"'
    s3 = _get_s3_client()
    return s3.generate_presigned_url('get_object', Params=params, ExpiresIn=expires_in)


def download_bytes(object_key: str) -> bytes:
    """Télécharge intégralement un objet du bucket privé en mémoire.

    Usage prévu : lecture d'un document uploadé (facture) pour le renvoyer au
    service IA. Pour un POC single-image (< 10 Mo) tenir tout en RAM reste
    largement préférable à un fichier temporaire supplémentaire.

    Relève toute erreur boto3 telle quelle : le caller (tâche Celery) sait
    quoi en faire (log + mark_ocr_failed). On close explicitement le stream
    S3 même en cas d'exception via `try/finally` pour éviter de laisser une
    connexion ouverte sur le pool botocore.
    """
    s3 = _get_s3_client()
    response = s3.get_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=object_key)
    body = response['Body']
    try:
        return body.read()
    finally:
        body.close()


def delete_object(object_key: str) -> bool:
    """Supprime un fichier du bucket. Log l'erreur mais ne lève pas — usage
    typique: cleanup d'un fichier remplacé, où on ne veut pas faire échouer
    l'upload réussi à cause d'un nettoyage qui rate. Renvoie False sur échec."""
    if not object_key:
        return True
    try:
        s3 = _get_s3_client()
        s3.delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=object_key)
    except Exception:
        logger.exception('Échec de la suppression S3 pour la clé %s', object_key)
        return False
    return True


class StorageListError(Exception):
    """Le bucket n'a pas pu être listé (droit de lister absent, réseau…)."""


def list_object_keys(prefix: str) -> list[str]:
    """Clés du bucket sous `prefix` (pagination comprise).

    Lève `StorageListError` sur toute erreur : l'appelant décide de continuer
    sans le balayage (suppression des données d'une boutique).
    """
    try:
        s3 = _get_s3_client()
        pages = s3.get_paginator('list_objects_v2').paginate(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME, Prefix=prefix,
        )
        return [item['Key'] for page in pages for item in page.get('Contents', [])]
    except Exception as exc:
        raise StorageListError(type(exc).__name__) from exc


# Au moins 5 Mio par partie, sauf la dernière (S3) ; 10 000 parties au plus,
# soit 80 Gio par fichier.
PART_SIZE = 8 * 1024 * 1024
_PART_CHECKSUMS = frozenset({'ChecksumCRC32', 'ChecksumCRC32C', 'ChecksumCRC64NVME'})


class MultipartUpload:
    """Fichier écrit au fil de l'eau dans le bucket privé, par parties : jamais
    plus d'une partie en mémoire, aucun fichier temporaire.

    Rien n'existe sous `object_key` avant `complete()`. En cas d'échec, appeler
    `abort_multipart_upload` : les parties envoyées sont invisibles, mais facturées.
    """

    def __init__(self, object_key: str, content_type: str) -> None:
        self._s3 = _get_s3_client()
        self._target = {'Bucket': settings.AWS_STORAGE_BUCKET_NAME, 'Key': object_key}
        self._buffer = bytearray()
        self._parts: list[dict[str, object]] = []
        created = self._s3.create_multipart_upload(
            **self._target, ContentType=content_type, ACL='private'
        )
        self.upload_id: str = created['UploadId']
        self.size = 0

    def write(self, data: bytes) -> int:
        view = memoryview(data)
        for start in range(0, len(view), PART_SIZE):
            self._buffer += view[start : start + PART_SIZE]
            if len(self._buffer) >= PART_SIZE:
                self._send(PART_SIZE)
        return len(view)

    def flush(self) -> None:
        """Rien : une partie incomplète n'est envoyée que par `complete()`."""

    def _send(self, length: int) -> None:
        number = len(self._parts) + 1
        sent = self._s3.upload_part(
            **self._target,
            UploadId=self.upload_id,
            PartNumber=number,
            Body=bytes(self._buffer[:length]),
        )
        self.size += min(length, len(self._buffer))
        del self._buffer[:length]
        # Sommes de contrôle calculées par boto3 : à redonner à la fin.
        checks = {k: v for k, v in sent.items() if k in _PART_CHECKSUMS}
        self._parts.append({'PartNumber': number, 'ETag': sent['ETag'], **checks})

    def complete(self) -> None:
        if self._buffer:
            self._send(len(self._buffer))
        self._s3.complete_multipart_upload(
            **self._target,
            UploadId=self.upload_id,
            MultipartUpload={'Parts': self._parts},
        )


def abort_multipart_upload(object_key: str, upload_id: str) -> bool:
    """Supprime les parties d'un envoi interrompu. Comme `delete_object` :
    journalise sans lever, False sur échec ; envoi déjà terminé ou annulé : True."""
    from botocore.exceptions import ClientError

    try:
        _get_s3_client().abort_multipart_upload(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=object_key, UploadId=upload_id
        )
    except ClientError as exc:
        if exc.response.get('Error', {}).get('Code') == 'NoSuchUpload':
            return True
        logger.exception('Envoi interrompu non annulé pour la clé %s', object_key)
        return False
    except Exception:
        logger.exception('Envoi interrompu non annulé pour la clé %s', object_key)
        return False
    return True
