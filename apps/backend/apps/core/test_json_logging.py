import json
import logging
import runpy

from django.conf import settings
from django.test import SimpleTestCase

from apps.core.json_logging import JsonFormatter
from apps.core.redaction import FILTERED


def _format(message: str, *args: object, exc: bool = False) -> dict[str, str]:
    record = logging.LogRecord(
        'apps.test', logging.ERROR, __file__, 1, message, args, None
    )
    if exc:
        try:
            raise ValueError('client awa@example.com')
        except ValueError:
            import sys

            record.exc_info = sys.exc_info()
    return json.loads(JsonFormatter().format(record))


class JsonFormatterTest(SimpleTestCase):
    def test_one_json_object_per_record(self) -> None:
        entry = _format('commande %s créée', 42)
        self.assertEqual(entry['level'], 'ERROR')
        self.assertEqual(entry['logger'], 'apps.test')
        self.assertEqual(entry['message'], 'commande 42 créée')
        self.assertTrue(entry['time'].endswith('+00:00'))
        self.assertNotIn('exc', entry)

    def test_message_is_masked(self) -> None:
        entry = _format(
            'GET /api/x?token=abc&page=2 par %s, %s',
            'awa@example.com',
            '+221 77 123 45 67',
        )
        self.assertEqual(
            entry['message'],
            f'GET /api/x?token={FILTERED}&page=2 par [email], [phone]',
        )

    def test_exception_is_kept_and_masked(self) -> None:
        entry = _format('échec', exc=True)
        self.assertIn('ValueError: client [email]', entry['exc'])
        self.assertNotIn('awa@example.com', json.dumps(entry))

    def test_share_link_token_is_masked(self) -> None:
        """Lien de partage (lot 11) : le jeton est dans le chemin."""
        token = 'kl_svu785U1f_rUKl-3WYNFlBwe1DXfYoGPJ1P-7cTU'
        entry = _format(
            '"GET /api/public/documents/%s/pdf/ HTTP/1.1" 200 · '
            'https://mizan.example/d/%s',
            token,
            token,
        )
        self.assertEqual(
            entry['message'],
            f'"GET /api/public/documents/{FILTERED}/pdf/ HTTP/1.1" 200 · '
            f'https://mizan.example/d/{FILTERED}',
        )

    def test_short_segments_are_kept(self) -> None:
        entry = _format('GET /d/abc/ puis /api/public/boutique/')
        self.assertEqual(entry['message'], 'GET /d/abc/ puis /api/public/boutique/')


class GunicornAccessLogTest(SimpleTestCase):
    """Ligne d'accès de gunicorn (absent de l'image de dev) : formatée par
    `JsonFormatter`, donc masquée. Record construit comme gunicorn 23
    (`access_log.info(access_log_format, atomes)`)."""

    def test_share_link_token_is_masked(self) -> None:
        conf = runpy.run_path(str(settings.BASE_DIR / 'gunicorn.conf.py'))
        logconfig = conf['logconfig_dict']
        access = logconfig['loggers']['gunicorn.access']
        handler = logconfig['handlers'][access['handlers'][0]]
        formatter = logconfig['formatters'][handler['formatter']]
        self.assertEqual(formatter['()'], 'apps.core.json_logging.JsonFormatter')
        self.assertFalse(access['propagate'])
        token = 'kl_svu785U1f_rUKl-3WYNFlBwe1DXfYoGPJ1P-7cTU'
        atoms = {'m': 'GET', 'U': f'/d/{token}', 's': '200', 'B': '512', 'M': '3'}
        record = logging.LogRecord(
            'gunicorn.access', logging.INFO, __file__, 1,
            conf['access_log_format'], (atoms,), None,
        )
        entry = json.loads(JsonFormatter().format(record))
        self.assertEqual(entry['message'], f'GET /d/{FILTERED} 200 512 3ms')
