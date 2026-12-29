"""Envoi par parties vers le bucket privé (`MultipartUpload`)."""

from __future__ import annotations

from collections.abc import Iterator
from unittest import mock

import pytest

from .storage import (
    PART_SIZE,
    MultipartUpload,
    abort_multipart_upload,
    get_signed_url,
)
from .testing import FakeBucket


@pytest.fixture
def bucket() -> Iterator[FakeBucket]:
    fake = FakeBucket()
    with mock.patch('apps.core.storage._get_s3_client', return_value=fake):
        yield fake


@pytest.mark.parametrize('writes', [[3], [PART_SIZE], [PART_SIZE * 2 + 5], [5, 7] * 3])
def test_content_is_rebuilt_from_its_parts(
    bucket: FakeBucket, writes: list[int]
) -> None:
    upload = MultipartUpload('exports/a.zip', 'application/zip')
    chunks = [bytes([65 + i]) * size for i, size in enumerate(writes)]
    for chunk in chunks:
        assert upload.write(chunk) == len(chunk)
    assert 'exports/a.zip' not in bucket.objects
    upload.complete()
    assert bucket.objects['exports/a.zip'] == b''.join(chunks)
    assert upload.size == sum(writes)


def test_a_part_never_exceeds_the_part_size(bucket: FakeBucket) -> None:
    upload = MultipartUpload('exports/a.zip', 'application/zip')
    upload.write(b'x' * (PART_SIZE * 3 + 1))
    upload.write(b'x' * (PART_SIZE - 1))
    sizes = [len(part) for part in bucket.uploads[upload.upload_id].values()]
    assert sizes == [PART_SIZE] * 4


def test_abort_drops_the_parts_and_can_be_repeated(bucket: FakeBucket) -> None:
    upload = MultipartUpload('exports/a.zip', 'application/zip')
    upload.write(b'x' * PART_SIZE)
    assert abort_multipart_upload('exports/a.zip', upload.upload_id)
    assert bucket.uploads == {}
    assert abort_multipart_upload('exports/a.zip', upload.upload_id)
    bucket.broken.add('abort_multipart_upload')
    assert not abort_multipart_upload('exports/a.zip', upload.upload_id)


def test_signed_url_can_name_the_download(bucket: FakeBucket) -> None:
    assert 'filename' not in get_signed_url('a.zip')
    assert 'filename="b.zip"' in get_signed_url('a.zip', 60, download_name='b.zip')
