# Projet de modification des CGV (§ 3, § 8 et § 14)

**Projet non publié.** Les conditions en vigueur sont celles de [cgv.md](cgv.md)
(22 décembre 2026), affichées sur `/cgv`. Rien ici ne s'applique aux clients
avant la relecture par un juriste et le préavis de 30 jours, prévus au lot 12d.

Objet : décrire la suppression de la boutique et du compte depuis l'application,
le délai de 7 jours, le téléchargement des données et la renonciation au temps
d'abonnement déjà payé. Seuls les § 3, § 8 et § 14 changent ; la numérotation et
les autres articles restent identiques.

## § 3. Votre compte

**Texte en vigueur**

> Vous fournissez des informations exactes. Vos identifiants sont confidentiels : ne les communiquez à personne.
>
> Le propriétaire de la boutique répond des membres qu'il ajoute à son équipe. Il est le seul à gérer l'abonnement.

**Texte proposé**

> Vous fournissez des informations exactes. Vos identifiants sont confidentiels : ne les communiquez à personne.
>
> Le propriétaire de la boutique répond des membres qu'il ajoute à son équipe. Il est le seul à pouvoir gérer l'abonnement, télécharger les données de la boutique et demander sa suppression.
>
> Un membre de l'équipe peut demander la suppression de son propre compte, sans l'accord du propriétaire, qui en est informé une fois la suppression faite. Les ventes, documents et autres données qu'il a saisis pour la boutique y restent.

## § 8. Durée, renouvellement et résiliation

Titre proposé : « Durée, renouvellement, résiliation et suppression ».

**Texte en vigueur**

> L'abonnement, mensuel ou annuel, est reconduit automatiquement.
>
> Vous pouvez le résilier à tout moment, en ligne, depuis Mizan (page Abonnement) ou depuis le portail de facturation. La résiliation prend effet à la fin de la période déjà payée : vous gardez un accès complet jusque-là. Vous pouvez l'annuler avant cette date.

**Texte proposé** (les deux premiers paragraphes sont inchangés)

> L'abonnement, mensuel ou annuel, est reconduit automatiquement.
>
> Vous pouvez le résilier à tout moment, en ligne, depuis Mizan (page Abonnement) ou depuis le portail de facturation. La résiliation prend effet à la fin de la période déjà payée : vous gardez un accès complet jusque-là. Vous pouvez l'annuler avant cette date.
>
> Résilier l'abonnement ne supprime pas votre boutique : elle repasse sur Découverte et vos données sont conservées.
>
> Le propriétaire peut demander la suppression de sa boutique depuis Mizan, lorsque l'application le propose, ou par e-mail à support@mizan-commerce.com. L'abonnement en cours doit d'abord être résilié. Demandée depuis Mizan, la suppression a lieu 7 jours plus tard et peut être annulée jusque-là ; pendant ce délai, le paiement, le changement de formule et l'ajout de membres sont suspendus. Demandée par e-mail, elle a lieu dans un délai d'un mois au plus.
>
> La suppression est définitive et met fin au contrat. Elle efface les données de la boutique, votre compte et ceux de ses membres, sauf s'ils servent dans une autre boutique.
>
> S'il vous reste du temps d'abonnement déjà payé après la date prévue pour la suppression, celle-ci n'est programmée qu'après votre renonciation expresse à ce temps, dont la date de fin vous est indiquée. L'abonnement prend alors fin avec la boutique et ce temps n'est pas remboursé (§ 11). Si vous annulez la demande avant la suppression, votre renonciation est sans effet.

## § 14. Données personnelles

**Texte en vigueur** (dernière puce de la liste)

> - à la fin du contrat, il les efface ou vous les restitue.

**Texte proposé** (remplace cette puce ; le reste de l'article est inchangé)

> - il vous permet d'effacer l'un de vos clients depuis sa fiche ; les commandes et les documents comptables émis sont conservés ;
> - il vous permet de télécharger vous-même une copie des données de votre boutique tant qu'elle existe ; chaque archive reste disponible 48 heures ;
> - à la fin du contrat, lorsque la boutique est supprimée, il efface ces données ; elles disparaissent ensuite de ses sauvegardes au bout de 30 jours environ.

Paragraphe proposé, juste après la liste :

> Avant de demander la suppression, téléchargez les données et les factures que vous devez conserver : elles ne pourront plus vous être restituées ensuite.

## Points à soumettre au juriste

1. **Renonciation au temps payé (§ 8 et § 11).** Est-elle valable entre professionnels, y compris pour un abonnement annuel dont il reste plusieurs mois ? Dans l'application, elle prend la forme d'une case à cocher propre, non cochée d'avance, qui donne la date de fin de la période payée. La date de l'accord est conservée 5 ans.
2. **Annulation tardive.** Si un incident reporte la suppression après l'arrêt de l'abonnement chez Stripe, et que le propriétaire annule, l'abonnement ne revient pas. La dernière phrase du § 8 (« votre renonciation est sans effet ») oblige alors à rembourser ou à rétablir le temps payé. Aujourd'hui, ces cas sont signalés au support, qui convient d'une solution avec le client.
3. **Ouverture avant l'entrée en vigueur.** La suppression depuis l'application peut-elle être ouverte avant ces nouvelles conditions ? Arguments pour : la renonciation est expresse et séparée, et le § 11 en vigueur exclut déjà le remboursement. À confirmer.
4. **Restitution (§ 14, art. 28.3.g du RGPD).** Le texte fait reposer la restitution sur le téléchargement par le propriétaire avant la suppression. Est-ce suffisant, notamment si l'éditeur suspend l'accès (§ 17) ?
5. **Factures du commerçant.** La suppression efface les factures qu'il a émises, alors qu'il doit les conserver. L'avertissement du § 14, répété dans l'application avant la demande, suffit-il ?
6. **Départ d'un membre (§ 3).** Le propriétaire n'est prévenu qu'une fois la suppression faite. Cette information est-elle suffisante ?

## Publication (lot 12d)

1. Faire relire ce projet avec les articles déjà signalés dans `cgv.md` (14, 16, 17 et 19), puis reporter les corrections ici.
2. Fixer la date d'entrée en vigueur : au moins 30 jours après l'information des clients (§ 18).
3. Informer les clients par e-mail ou dans l'application : résumé des changements, date d'entrée en vigueur, droit de résilier.
4. À cette date, et pas avant, modifier ensemble `docs/legal/cgv.md` et `apps/frontend/app/(marketing)/cgv/page.tsx`, date de mise à jour comprise.
5. Supprimer ce fichier, une fois son contenu repris.
