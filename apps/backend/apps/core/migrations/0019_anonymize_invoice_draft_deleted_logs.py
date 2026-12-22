from django.db import migrations

ACTION = 'invoice_draft_deleted'
LABEL = 'Brouillon'


def anonymize_draft_deletion_logs(apps, schema_editor):
    """Retire le nom du client des anciennes lignes « brouillon supprimé ».

    `delete_draft_invoice` journalise désormais `Brouillon` ; les lignes d'avant
    portaient le nom du client. Les autres actions ne sont pas touchées. Sans
    effet si on la relance.
    """
    AuditLog = apps.get_model('core', 'AuditLog')
    AuditLog.objects.filter(action=ACTION).exclude(object_repr=LABEL).update(
        object_repr=LABEL
    )


class Migration(migrations.Migration):
    dependencies = [
        ('core', '0018_alter_auditlog_action'),
    ]

    operations = [
        migrations.RunPython(anonymize_draft_deletion_logs, migrations.RunPython.noop),
    ]
