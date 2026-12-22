"""
Supprime le compte d'un membre à sa demande (RGPD) : `apps.accounts.account_removal`.

Simulation par défaut : adhésions (boutique, rôle), lignes supprimées, champs
auteur vidés. N'agit qu'avec `--execute` et `--confirm-email` (adresse du compte,
à la casse près) ; aucune saisie interactive. Refuse le propriétaire d'une
boutique et les comptes d'administration. N'affiche jamais l'adresse ni le nom.
Procédure : docs/exploitation/rgpd.md.

Usage :
    docker compose exec -T backend python manage.py delete_member_account <user_id>
    docker compose exec -T backend python manage.py delete_member_account \\
        <user_id> --execute --confirm-email "adresse@du.compte"
"""

from uuid import UUID

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.account_removal import (
    AccountNotFound,
    AccountRemovalPlan,
    AccountRemovalRefused,
    plan_account_removal,
    remove_member_account,
)


class Command(BaseCommand):
    help = "Supprime le compte d'un membre (RGPD) ; simulation sans --execute."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument('user_id', type=UUID)
        parser.add_argument(
            '--execute', action='store_true', help='Supprime pour de bon.'
        )
        parser.add_argument(
            '--confirm-email',
            default=None,
            help='Adresse du compte, obligatoire avec --execute.',
        )

    def handle(self, *args: object, **options: object) -> None:
        user_id = options['user_id']
        execute = bool(options['execute'])
        confirm_email = options['confirm_email']
        if execute and not confirm_email:
            raise CommandError('--execute exige --confirm-email "<adresse du compte>".')
        try:
            if execute:
                plan = remove_member_account(user_id, confirm_email)
            else:
                plan = plan_account_removal(user_id)
        except AccountNotFound:
            raise CommandError(f'Aucun compte {user_id}.') from None
        except AccountRemovalRefused as exc:
            raise CommandError(str(exc)) from None
        self._report(plan)

    def _report(self, plan: AccountRemovalPlan) -> None:
        self.stdout.write(f'Compte {plan.user_id}')
        self.stdout.write(f'Adhésions {"retirées" if plan.executed else "à retirer"} :')
        for shop_id, role in plan.memberships:
            self.stdout.write(f'  boutique {shop_id} ({role})')
        if not plan.memberships:
            self.stdout.write('  aucune')
        verb = 'supprimées' if plan.executed else 'à supprimer'
        self.stdout.write(f'Lignes {verb} :')
        for label, count in sorted(plan.counts.items()):
            if count:
                self.stdout.write(f'  {label}: {count}')
        self.stdout.write('Champs auteur vidés (lignes gardées) :')
        for label, count in sorted(plan.nulled.items()):
            if count:
                self.stdout.write(f'  {label}: {count}')
        if plan.executed:
            self.stdout.write(self.style.SUCCESS(f'Compte {plan.user_id} supprimé.'))
        else:
            self.stdout.write(
                'Simulation : rien n’a été modifié. Relancez avec --execute '
                '--confirm-email "<adresse du compte>".'
            )
