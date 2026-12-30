# Design principles — Mizan

> Lu quand on revoit le design d'une page. Garder court.

## 1. Posture
Je suis un designer produit mobile-first. Je raisonne ergonomie avant esthétique :
- **Qui fait quoi en 1 tap ?** L'action principale est unique et évidente.
- **Pouce-friendly** : zones tappables dans la moitié basse de l'écran, ≥ 44px.
- **1 décision par écran**. Si l'écran demande 2 choix simultanés → BottomSheet.
- **Le moindre détail compte** : alignement pixel, tabular-nums pour les chiffres,
  espacement régulier (gap-3/4/5, pas de valeurs arbitraires).
- **Interface en français : vouvoiement.** Impératifs (« Ajoutez », « Contactez »),
  possessifs et pronoms (« votre boutique », « vos clients ») : jamais de tutoiement.
  Vérifié par `npm run i18n:check` sur `fr.json`.

## 2. Tokens (jamais de couleur brute pour l'identité)
- Identité : `--primary`, `--card`, `--background`, `--muted`, `--foreground`,
  `--muted-foreground`, `--border`, `--destructive` (via Tailwind: `bg-primary`,
  `text-foreground`, etc.).
- Neutres : jamais de gris de palette (`zinc-*`, `neutral-*`, `slate-*`, `gray-*`, `stone-*`) ni de
  `bg-white`/hexadécimal dans l'app : `bg-card`, `bg-muted`, `text-muted-foreground`, `border-border`…
  Garde-fou : `npm run tokens:check` (exceptions documentées dans `scripts/check-tokens.mjs` :
  vitrine publique à thème clair fixe, pastilles de ThemeToggle/ColorPicker).
- Signaux sémantiques uniquement (red/amber/green) : danger, attente, succès.
  Toujours en paire light/dark. Pour du texte normal (≥ 12px) : `text-amber-700 dark:text-amber-400`
  et `text-red-700 dark:text-red-400`. Pour les grandes métriques ou les badges : `text-amber-600`/`text-red-600`.
  Ne jamais utiliser `-500` sur fond clair (contraste insuffisant WCAG).
- **Exception — icônes sur fond de swatch fixe** : les icônes incrustées dans un swatch de couleur (ThemeToggle, ColorPicker) sont évaluées contre la couleur du swatch lui-même, pas contre le thème actif. Pas de paire `dark:` requise sur ces icônes précises.
- Rayons : `rounded-2xl` cartes, `rounded-full` boutons d'action, `rounded-xl` chips.
- **Libellés de bouton** : un libellé de bouton ne revient jamais à la ligne — `whitespace-nowrap` obligatoire. Si le label est trop long à 360 px, le raccourcir (troncature `truncate` en dernier recours). Le composant `<Button>` applique déjà `whitespace-nowrap` ; les `<button>` natifs doivent l'ajouter manuellement.

## 3. Hiérarchie typo
- Heading section : `text-xs font-semibold uppercase tracking-wide text-muted-foreground`
- Titre item : `text-sm font-semibold text-foreground`
- Sous-titre : `text-xs text-muted-foreground`
- Métrique : `text-2xl/3xl/4xl font-bold tabular-nums`
- Jamais de `font-weight` inférieur à 500 sur du texte critique.

## 4. Patterns canoniques (page de référence : Clients + Détail client)
- **Hero card** : avatar/icône + nom + badge contextuel + barre d'actions principales.
- **Nom d'un client** : un client s'affiche toujours par son nom complet (`display_name`), jamais par `name` seul (liste, fiche, commandes, accueil, recherche, sélecteur, messages). Ses initiales suivent la règle de l'aperçu du formulaire : `customerInitials(first_name, name)` (prénom + dernier mot du nom ; sans prénom, les deux premiers mots du nom).
- **Stats** : grille 2 colonnes en haut, **cards cliquables = filtres**.
- **Listes** : `rounded-2xl border bg-card` englobant, rows `divide-y divide-border`.
- **Bandes d'en-tête** : tout titre de carte (`SectionCard`, `SettingsCard`…) et tout en-tête de colonnes de tableau est une bande `header-band` (utilitaire de `globals.css` : fond `bg-muted`), séparée du contenu par `border-b border-border`. Une carte titrée qui contient directement un tableau garde les deux bandes, avec leur bordure entre elles. Jamais de bande `bg-muted/40` ni de titre de carte sans bande. Liens et actions de la bande en `text-primary` (« Tout voir », « Ajouter un format ») : au moins 4,5:1 sur `bg-muted` dans tous les thèmes, clair et sombre. Textes secondaires et signaux gardent leurs classes habituelles (`text-muted-foreground`, `text-amber-700 dark:text-amber-400`…) : la bande les remplace par une nuance plus contrastée (texte à 72 %, signaux -800 / -300) pour rester au-dessus de 4,5:1.
- **Listes longues d'une fiche** : une liste dans une fiche (activité, historique, commandes du client, mouvements d'un article, messages, notes) affiche 5 éléments, puis un bouton pleine largeur « Voir plus (N restantes) » qui en charge 10 de plus (`ShowMoreList` + `useShowMoreQuery`). Le serveur pagine par fenêtre (`limit`, `offset`, `count`) : jamais tout l'historique. Quand une page dédiée existe (commandes du client, mouvements de stock), un lien « Voir tout » dans la bande d'en-tête la complète. Les filtres de la carte (puces de l'activité) repartent de 5.
- **Empty state** : icône ronde `bg-muted` + titre + sous-titre, jamais une ligne sèche.
- **Loading** : skeleton `bg-muted animate-pulse`, jamais "Chargement…" seul.
- **Actions secondaires** : BottomSheet, pas de menu déroulant.
- **Confirmation destructive** : `confirm()` natif tant qu'on n'a pas de Dialog stylé.
- **Notifications** : `notify.success` / `notify.error` (`lib/notify.ts`, sonner, un seul `AppToaster` dans le layout) pour **confirmer une action terminée** ou **signaler une erreur** ; jamais pour une information qui doit rester visible (elle reste dans la page). Jamais de `window.alert()`.
- **Feedback tactile** : `active:scale-95` ou `active:scale-[0.98]` partout.

## 5. Avant de proposer un redesign (checklist)
1. Quelle action principale ? Est-elle unique et au-dessus du fold pouce ?
2. Les infos secondaires sont-elles regroupées ou dispersées ?
3. Y a-t-il un état vide / chargement / erreur ?
4. Les chiffres sont-ils en `tabular-nums` et alignés à droite ?
5. Y a-t-il des couleurs brutes au lieu des tokens ?
6. Tap targets ≥ 44px ? Espacement ≥ 12px entre éléments cliquables ?
7. Light + dark testés mentalement ?
8. Le pattern existe-t-il déjà ailleurs (Clients/Détail client) ? Suivre, ne pas inventer.
9. Pour une action destructive : le focus par défaut est-il sur l'option non-destructive, et la fermeture est-elle bloquée pendant l'exécution ?

## 6. Quand l'utilisateur partage une capture
1. Identifier l'action principale et la friction principale (1 phrase).
2. Lister 2-4 problèmes UX concrets (pas du goût, du fonctionnel).
3. Proposer un redesign en s'appuyant sur les patterns canoniques (§4).
4. Pas de nouveau composant si un existant peut faire le job.
5. Coder seulement après validation des principes proposés.

## 7. Grand écran (≥ lg)

- **Sidebar** : fixe, `inset-s-0` (logique RTL), en vitre dépolie (`bg-sidebar/45 backdrop-blur-2xl backdrop-saturate-150`, reflet clair en haut et arête lumineuse sur le bord, tokens `--sidebar-*` calés sur ceux du thème) sur la couche d'ambiance fixe de l'app (`body::before` : halos doux sauge et miel `--ambient-sage` / `--ambient-honey`, plus deux halos nets `--ambient-orb-*` sous la sidebar, plus petits en rail, desktop seulement, retournés en RTL — ce sont eux que la vitre floute). Deux largeurs, préférence gardée sur le compte (`sidebar_collapsed`) : **déployée** 272 px (`w-68`) et **rail** 80 px (`w-20`), le contenu suit (`AppContent`). En-tête sans bordure ni fond, séparé par l'espacement : avatar et nom de la boutique, `PlanBadge`. « Nouvelle commande » teinté (`bg-primary/12`, texte primary rapproché du texte courant (60 / 40) pour 4,5:1). Bouton replier/déplier (`SidebarEdgeToggle`) : rond de 28 px (zone de 44 px) à cheval sur le bord, à mi-hauteur, chevron qui pivote de 180°, visible au survol de la sidebar et au focus clavier (toujours au doigt), `aria-expanded`, raccourci Ctrl+B. Déployée : lignes à plat de 36 px (`h-9`, une seule ligne), titres de groupe (Vendre, Suivi, Compte) `text-[0.9375rem] font-bold`, items indentés de 10 px dessous, Accueil à plat ; sous-menu en accordéon à un niveau (filet `border-s`, sous-items de 32 px), chevron seulement sur une entrée à sous-menu ; survol d'une entrée non active : 3 px vers l'intérieur (`translate-x-0.75`, inversé en RTL, `motion-safe`) et fondu du fond, 150 ms ease-out, entrée active immobile ; tout tient sans défilement à 1440×900 (Abonnement visible) ; pied fixe d'une ligne (`SidebarFooter` : avatar, nom, rôle, « ⋯ » qui ouvre le menu du compte au-dessus). Rail : icônes de 44 px nommées (`aria-label`), « + » rond, filet entre groupes, sous-menu en flyout translucide (Base UI Menu, `side="inline-end"`, ouvert au survol, au clic et au clavier), avatar en bas avec le menu du compte. Entrée active : `bg-sidebar-accent text-sidebar-accent-foreground font-semibold`, icône `text-primary`.
- **Contenu** : conteneur `max-w-400 mx-auto pt-8`, marges latérales progressives `lg:px-8 xl:px-12 2xl:px-16` (32 / 48 / 64 px) pour que le contenu respire sur grand écran. Le conteneur fournit le padding latéral desktop ; TopBar et pages utilisent `p-4` / `px-4`, jamais de `lg:px-*` dans une page. Pages formulaires pas encore migrées (settings, profil, édition produit) : ajouter `max-w-3xl mx-auto w-full` sur leur div ou form racine pour éviter l'étirement sur très grand écran ; une page au gabarit de formulaire (§ 11) prend `max-w-280`.
- **TopBar desktop** : non-sticky, pas de blur/border, titre `text-[28px] font-semibold tracking-tight` aligné à gauche, lien retour au-dessus du titre, barre de recherche `h-11 w-80 rounded-full bg-card border border-border` à droite. Le breadcrumb reste mobile uniquement (`lg:hidden`).
- **Propriétés logiques** : toujours `ms/me/ps/pe/start/end` (jamais `ml/mr/pl/pr/left/right`) pour le support RTL.
- **Action de création** : chaque page de liste porte sa propre action de création dans l'en-tête, à droite du titre (« Nouvelle commande », « Nouveau client »…), voir §9. « Nouvelle commande » reste dans la sidebar comme raccourci global. Une seule CTA principale par écran : pas d'autre bouton primaire dans la page.
- **Bandeau unique** : la formule courante (`SidebarPlanBadge` : ligne « Abonnement » du groupe Compte, pastille essai, formule ou essai terminé) vit dans la sidebar desktop ; l'en-tête n'en montre que la pastille. Ne jamais afficher deux bandeaux d'information simultanément : `ShopNotice` choisit, suppression de la boutique d'abord, puis abonnement.
- **Couleur réservée aux signaux** : les titres de section de la sidebar sont neutres (`text-sidebar-foreground`), jamais `text-primary`. La couleur primaire reste réservée aux états actifs et aux signaux.
- **Menu compte ancré** : dans le rail, l'avatar ouvre le menu du compte (Base UI Menu `side="inline-end"`) et, sidebar déployée, « ⋯ » du pied (`side="top"`) ouvrent le même popover translucide `SidebarAccountMenu` : formule, Apparence (clair/sombre/système, Palettes de couleurs vers le tiroir), langue, Se déconnecter. Il remplace le BottomSheet pour les actions de compte — exception au pattern §4 « Actions secondaires : BottomSheet ».
- **Filtres en menu** : sur grand écran, les filtres d'une liste s'ouvrent dans un Base UI Menu (`FilterMenuButton`) — autre exception au §4. Sur mobile, ils restent dans la feuille « Filtres ».
- **`hideSearch` sur TopBar** : passer `hideSearch` sur toute page qui possède son propre champ de recherche (Commandes, Catalogue, Clients) et sur toute page de création/édition (Nouvelle commande, nouveau produit/client, édition produit/client). La recherche globale reste visible sur le tableau de bord et les pages de détail sans champ local.

## 8. Navigation mobile (< lg)

Trois types d'écrans — règle fixe :

| Type | Contenu TopBar gauche | Barre du bas |
|------|-----------------------|--------------|
| **Page de rubrique** (accueil, commandes, clients, catalogue, factures, stock, rappels, notes, zakat, paramètres) | Menu burger | Visible |
| **Page de détail** (une commande, un client, un article, une facture, un calcul…) | Flèche retour (`back`) | Visible |
| **Écran de saisie** (nouvelle vente, création/modification, entrée/sortie de stock, import facture) | Flèche retour (`back`) | **Visible** |

Application :
- Passer `back` sur les pages de détail et de saisie. La barre du bas est toujours visible — même sur les écrans de saisie.
- Sur les écrans de saisie, la `MobileSubmitBar` se place juste au-dessus de la barre du bas (`bottom: calc(3.5rem + env(safe-area-inset-bottom, 0px))`), version compacte (`py-2`, bouton `h-11`). Le contenu de la page conserve assez de `pb` pour ne pas être caché derrière les deux barres.
- **Garde de saisie** : si l'utilisateur a commencé à saisir (articles ou client renseignés), quitter par la barre du bas, le BurgerMenu ou la flèche retour déclenche une confirmation native (`window.confirm`). La page appelle `registerDirtyChecker` à l'effet et `unregisterDirtyChecker` au démontage.
- **Plus de fil d'Ariane sur mobile** : le `<Breadcrumb>` est supprimé ; la flèche retour suffit.
- **Formule dans le menu** : `MenuPlanBadge` vit exclusivement dans le BurgerMenu. Un seul point d'accès, jamais deux bandeaux simultanés.
- **Barre du bas** : 5 emplacements fixes (Accueil, Clients, Vendre au centre, Commandes, Catalogue). `bg-card border-t`. Onglet actif : icône dans pastille `bg-secondary`, libellé `text-primary font-semibold`. « Vendre » : bouton `h-14 w-14`, `ring-4 ring-card`, `-mt-7` → `/orders/new` direct. Badge : style neutre `bg-muted text-foreground` avec liseré `border-card`.
- **BurgerMenu** : `bg-card`, entièrement défilable (pas de pied fixe). En-tête avec carré `M` bg-primary + nom boutique. Groupes issus de `lib/navigation.tsx`, sans les entrées déjà dans la barre du bas. Badge Stock : `bg-destructive/10 text-destructive`. Badge Rappels : `bg-muted text-foreground`.

## 9. Gabarit des pages de liste

Référence : Commandes (`docs/maquettes/model-commandes.html`). S'applique à Clients, Articles et services, Stock, Rappels, Factures. Composants génériques dans `components/list/` et `components/ui/StatCard.tsx` ; état dans l'URL via `lib/hooks/useListUrlState.ts`.

Cinq zones, dans cet ordre, espacées de `gap-5` sur desktop :

1. **En-tête** — `TopBar` avec `hideSearch`. À gauche : titre + nombre total en sous-titre (« 50 commandes »). À droite : l'action de création de la page, `ListCreateButton` (`h-11 rounded-full`, primaire, icône `Plus`).
2. **Indicateurs** — grille de 3 `StatCard` (`gap-4`). Libellé `text-[0.8125rem]` muted, pastille d'icône 30 px, valeur `26px font-bold`, sous-texte muted. Ton `neutral | amber | green | red` pour la pastille ; `toneValue` colore aussi la valeur (montant à encaisser). Une carte cliquable **applique un filtre** à la liste (`onClick` + `pressed`, bouton bascule) ; un second clic le retire. Pas de carte purement décorative.
3. **Barre d'outils** — `ListToolbar` (`role="search"`). Recherche à gauche, largeur fixe ~21rem, `h-10 rounded-full`, libellé masqué visuellement (`sr-only`), placeholder qui dit quoi chercher. Puis un `FilterMenuButton` par filtre (« Statut : Tous ▾ ») : Base UI Menu à choix unique (`Menu.RadioGroup`). Chaque option reprend la couleur du tableau, fournie par la page (`dotClassName` pour une pastille de 8px, `badgeClassName` pour un badge), suivie de son nombre de résultats (`count`, `tabular-nums`, atténuée à 0 mais cliquable) ; l'option choisie porte une coche à droite et un libellé `font-semibold`. Filtre actif : le bouton montre la pastille ou le badge choisi, prend un fond `bg-secondary/60` et une croix distincte (« Retirer le filtre Statut ») qui le retire sans ouvrir le menu. **Jamais de `<select>` natif.** Lien « Effacer les filtres » seulement si un filtre est actif (il garde le tri). À droite, le tri courant en toutes lettres (« Trié par date, plus récentes d'abord »).
4. **Tableau** — `DataTable` avec colonnes déclarées (`key` = champ de tri DRF, `header`, `align`, `sortable`, `firstDirection`, `primary`, `cell`). En-têtes en bande `header-band` (§4), `text-xs font-semibold` en casse normale, couleur `color-mix(in srgb, var(--foreground) 72%, var(--muted))`. En-tête triable = bouton : flèche sur la colonne triée, double flèche discrète (opacité 60 %) sinon ; `aria-sort` sur le `th` ; un clic inverse le sens. Dates et montants commencent en décroissant. Ligne entière cliquable vers le détail (`hover:bg-muted/50`, curseur main) ; la cellule `primary` contient le vrai lien (clavier, clic droit, ctrl+clic). Ligne inactive (annulée, archivée) en `text-muted-foreground`. Cellules `px-5 py-3.5`, montants `text-end tabular-nums`.
5. **Pied** — `DataTablePagination` dans la carte du tableau : « 1 à 20 sur 50 » à gauche ; à droite précédente, pages numérotées (ellipse au-delà de 7 pages, jamais pour cacher une seule page), suivante. Page courante `bg-secondary` + `aria-current="page"`.

**URL = état.** Recherche, filtres, tri et page vivent dans l'URL : un lien depuis l'Accueil (`/orders?due=true`) ouvre la liste filtrée, et le bouton retour restaure l'état précédent. Filtres, tri et page ajoutent une entrée d'historique ; la recherche remplace l'entrée courante après 300 ms de pause. Le tri par défaut n'apparaît pas dans l'URL. Changer un filtre ou le tri revient à la page 1.

**Backend.** Chaque liste expose ses `ordering_fields` ; un statut se trie dans l'ordre du parcours (annotation `Case/When`), pas alphabétiquement, avec un départage stable par date. Les indicateurs viennent d'un endpoint `GET /api/<app>/summary/` (service + vue fine), avec la même définition que le filtre qu'ils appliquent. Les nombres des menus viennent de `GET /api/<app>/facets/` : mêmes paramètres que la liste, chaque menu compté avec tous les filtres sauf le sien.

**Équivalent mobile (< lg).** Même logique que le desktop, même déclaration de filtres : la page décrit une seule fois ses options (libellé, pastille ou badge, nombre — ex. `useOrderFilterOptions`), que le menu desktop et la feuille mobile affichent tous deux via `FilterOptionContent`.

1. **En-tête** — titre + nombre total en sous-titre. La création est **toujours en haut à droite** : `ListCreateButton` devient un bouton icône « + » de 44 px (`aria-label` = libellé complet), même quand la barre du bas propose déjà l'action (« Vendre »). Pas de recherche globale.
2. **Indicateurs** — les mêmes `StatCard` qu'en desktop, cliquables, en grille de 2 colonnes (`gap-3`) ; avec un nombre impair, la dernière prend toute la largeur (`max-lg:*:last:odd:col-span-2`). Cartes compactes (padding réduit, valeur `text-[1.625rem]`).
3. **Barre d'outils** — `ListMobileToolbar` : recherche `flex-1 h-11 rounded-full` + bouton « Filtres » avec le nombre de filtres actifs en pastille. Dessous, chaque filtre actif en étiquette (même pastille ou badge que dans les menus) avec une croix « Retirer le filtre … » ; puis le tri courant sur une ligne `text-xs` muted (« Trié par date, plus récentes d'abord »).
4. **Feuille Filtres** — `ListFilterSheet` (BottomSheet) + un `FilterSheetSection` par filtre puis « Trier par » : même rendu que les menus desktop (pastilles, badges, nombres à droite, coche sur l'option choisie, options à 0 atténuées), lignes ≥ 48 px, boutons radio natifs (flèches au clavier). **Validation explicite** : les choix sont un brouillon, réinitialisé à l'ouverture ; rien n'est appliqué au tap. Pied fixe : « Réinitialiser » (bouton texte, vide les filtres et garde le tri, comme « Effacer les filtres ») et « Voir les N … » (primaire, N tiré des facets pour le brouillon), qui applique tout en une seule navigation et ferme. Les facets ne sont interrogées que feuille ouverte.
5. **Liste** — cartes au vocabulaire du tableau : pastille + libellé de statut, badge de paiement identique (composant partagé avec la cellule, ex. `OrderPaymentBadge`, avec « X € dus » sous un paiement partiel), ligne inactive en `text-muted-foreground`. Groupées par date quand le tri est par date, liste simple sinon, avec « Charger plus ».

Le tri et les filtres utilisent les mêmes paramètres d'URL que le desktop.

## 10. Gabarit des pages de détail

Référence : Détail d'une commande (`docs/maquettes/detail-commande-a-traiter.html`, `detail-commande-remise.html`). Composants dans `components/orders/detail/`, cartes sur `components/ui/SectionCard.tsx` (titre en casse normale `text-[0.9375rem] font-semibold` dans une bande `header-band`, slot ou lien à droite).

1. **En-tête desktop** — lien retour vers la liste (« Commandes ») au-dessus du titre. Titre « Commande {numéro} » + badge de statut (pastille + libellé, mêmes couleurs que la liste). Sous-titre : « Créée {aujourd'hui | hier | le date} à {heure} par {auteur} ». À droite, dans cet ordre : « Modifier » (outline, seulement si l'objet est modifiable), « ⋯ » (44 px, `aria-label` « Plus d'actions »), puis l'action principale. Pas de recherche globale.
2. **Action principale adaptative** — un seul bouton primaire, calculé par un hook (`useOrderPrimaryAction`) selon l'état : étape suivante du parcours, sinon « Encaisser {reste} », « Réactiver » (avec confirmation), « Émettre la facture », sinon rien. Une carte dont le geste est déjà l'action principale n'en montre pas de doublon (`collectIsPrimary`, `issueIsPrimary`).
3. **Menu « ⋯ »** — les actions secondaires sont déclarées **une seule fois** (`useOrderMenuActions`) et rendues en Base UI Menu sur desktop, en BottomSheet sur mobile. Chaque action n'apparaît que si elle est possible et jamais si elle est déjà l'action principale. Actions destructives après un séparateur, en rouge, toujours avec `ConfirmDialog`. Pas de « zone sensible » ni de lien d'action en bas de page.
4. **Deux colonnes** — `grid-cols-[minmax(0,1fr)_20rem]`, `25rem` dès `xl`, `gap-5`. **À gauche l'objet** (suivi du statut, contenu, notes, historique) ; **à droite les personnes et l'argent** (client, paiement, facture, messages), colonne `sticky top-6`. Suivi en stepper horizontal : coche verte = passé, anneau ambre = en cours, cercle vide = à venir, étape rouge si annulé ; l'heure de chaque étape vient de l'historique. Une erreur récente se corrige sur place (« Remise par erreur ? Revenir à … »).
5. **Équivalent mobile (< lg)** — `TopBar` : flèche retour, numéro en titre, « ⋯ » à droite (feuille d'actions). Badge de statut en tête du contenu. Une seule pile, réordonnée par `max-lg:order-*` (colonnes en `contents`) : Suivi, Client, Articles, Paiement, Facture, Notes, Historique. L'action principale passe dans un `FloatingActionBar variant="button"` (`h-12` pleine largeur) ; le contenu réserve `pb-28` en dessous.

Couleurs : tokens et paires de signal uniquement (`text-amber-700 dark:text-amber-400`, fonds `bg-*-500/10`). Pas de séparateur « · » : une virgule ou une ligne à part.

## 11. Gabarit des pages de formulaire

Références : formulaires article et client, création et modification (`components/products/form/`, `components/customers/form/`), maquettes `docs/maquettes/formulaire-article.html`, `docs/maquettes/formulaire-article-formats.html` et `docs/maquettes/formulaire-client.html`. S'appliquera aux formulaires rappel, note et réglages. Composants génériques dans `components/form/` (un par fichier, ≤ 80 lignes). Les formulaires de stock (entrée, sortie, inventaire) gardent pour l'instant l'ancien gabarit (`FormCard`, `FormRequiredSection`, `FormCollapsibleSection`).

**Formulaires : sur desktop, cartes en deux colonnes, tout visible ; sur mobile, cartes empilées, les facultatives repliables avec leur résumé.**

1. **Page** — conteneur centré `mx-auto w-full max-w-280` (70rem) autour de `TopBar` et du formulaire. `TopBar` avec `hideSearch` : lien retour qui **nomme l'objet** (« ← Amine Benchekroun » en modification, « ← Clients » en création), titre, sous-titre (en création : ce qui est obligatoire ; en modification : contexte, « Client depuis {mois année}, {N} commandes »). Le retour passe par `useBackOr(fallback)` ; `TopBar` applique déjà la garde « quitter sans enregistrer ».
2. **Colonnes** — `FORM_COLUMNS` : à partir de `lg`, colonne principale (`minmax(0,1fr)`, ~2/3) et colonne latérale (`20rem`, `22.5rem` dès `xl`) ; chaque colonne (`FORM_COLUMN`) empile ses cartes. Sous `lg`, les colonnes disparaissent (`contents`) et les cartes s'empilent dans **l'ordre propre à chaque formulaire**, donné par `max-lg:order-N` (article : Informations, Photo, Prix, Stock, Vente, Référence ; client : Identité, Contact, Adresse, Notes).
3. **Cartes** — `FormSection` : `rounded-2xl border bg-card overflow-hidden`. **En-tête en bande** `header-band` (§4) avec `border-b border-border`, `px-5 py-3.5` (`FormSectionHeading`) : icône lucide déclarée par la carte (`icon`) dans une pastille `size-9 rounded-[0.625rem] bg-card text-primary shadow-xs` ; titre `text-[1.0625rem] font-semibold` ; à droite du titre « Obligatoire » (badge `h-6 bg-secondary text-secondary-foreground text-xs`) ou « Facultatif » (même forme, `h-5.5 border bg-card text-muted-foreground text-[0.6875rem] font-semibold`), puis les liens d'en-tête (`action`, `text-[0.8125rem] font-semibold text-primary`) ; la phrase d'explication facultative est **dans la bande**, sous le titre. Le corps (`p-5`, `gap-4`) ne contient que les champs. Icônes : Informations `Tag`, Prix `Wallet`, Stock `Package`, Photo `ImageIcon`, Vente `ShoppingBag`, Références `Barcode`, Identité `UserRound`, Contact `Phone`, Adresse `MapPin`, Notes internes `StickyNote`. **Desktop : aucune carte repliée, tout est visible.** **Mobile** : les cartes obligatoires restent ouvertes ; les facultatives (`collapse`) se replient — **la bande est l'en-tête cliquable** (`<button>` dans un `<h2>` teinté, `aria-expanded`, `aria-controls`), chevron à droite, sans bordure basse quand la carte est repliée (elle se réduit à sa bande) ; une carte repliable n'a pas de liens d'en-tête (pas de lien dans un bouton) ; repliée, la ligne sous le titre montre le **résumé** du contenu si la carte est remplie (`text-foreground`), sinon son explication. Toutes repliées à l'ouverture. Les champs restent montés : valeurs et refs survivent au repli. `useFormSections(sectionDuChamp, setFocus, ouvertes)` porte l'état ; `reveal(champ)` ouvre la carte du champ en erreur et lui donne le focus.
4. **Champs** — `FormField` : libellé au-dessus (`text-[0.8125rem] font-medium`), astérisque rouge décoratif (`aria-hidden`) pour les obligatoires annoncés par `aria-required`, aide puis erreur sous le champ (`text-red-700 dark:text-red-400`), reliées par `aria-describedby`, `aria-invalid` sur le champ en erreur. Le champ prend `FIELD_CONTROL` (`h-11 rounded-xl border bg-card`, focus visible aux couleurs du thème) ou `FIELD_TEXTAREA` ; lecture seule : `FIELD_READONLY` dans un `<output>`. Champs côte à côte : `FIELD_ROW` (`auto-fit`, min `11.25rem`). **Aucun `<select>` natif** : `FormSelect` (Base UI Select) au même style. Texte libre en `dir="auto"` ; téléphone et e-mail en `dir="ltr"`.
5. **Actions** — `FormActions`, **sous les colonnes, sans cadre ni fond**. Le `<form>` englobe les cartes et les actions. Desktop : à gauche « Modifications non enregistrées » avec pastille ambre quand le formulaire diffère de l'enregistré ; à droite « Annuler » en bouton texte puis le bouton principal, **désactivé tant que rien n'a changé** en modification. Mobile : `FloatingActionBar variant="button"` avec le seul bouton principal ; le formulaire réserve `pb-28`. « Annuler » passe par `useFormLeave(dirty, onLeave)`.
6. **Validation et retour** — React Hook Form + Zod (messages traduits). Les erreurs 400 du serveur (`errors.{champ}`) s'affichent **sous le champ concerné**, carte ouverte et focus sur le champ ; une erreur sans champ est notifiée (`notify.error`, message générique). Après enregistrement : notification et `router.replace` vers la fiche de l'objet.
7. **Photos** — toujours **carrées** : recadrage 1:1 (`ImageCropDialog`) avant l'ajout, affichage `object-cover` dans un cadre `aspect-square` à fond `bg-muted` (formulaire, fiche, listes, catalogue de commande, page publique).
8. **Tableau de lignes dans une carte (formats d'un article)** — un article a un format par défaut : cartes Prix et Stock, et dans l'en-tête de Prix le lien « + Plusieurs formats (tailles, contenances…) » (`HEADER_LINK`). Le lien remplace Prix et Stock par **« Formats et prix »** (`ProductFormatsSection`, icône `Tag`), dont le format existant devient la première ligne, avec un nom à saisir (le nom technique par défaut n'est jamais affiché). **Desktop** : tableau pleine largeur de la carte (`-mx-5 -mt-5`, en-tête `header-band`, `min-w-155` avec défilement horizontal), champs `h-10 rounded-[0.625rem]`, une ligne par format : Format*, Prix de vente*, Prix d'achat, Stock initial (stock actuel en lecture seule avec « + Entrée » pour un format enregistré), Seuil, puis « ⋯ » (`DetailActionsMenu compact`). Les erreurs d'une ligne vont sur une sous-ligne pleine largeur (pas dans la cellule étroite). **Mobile** : une carte empilée par format, mêmes champs, « ⋯ » en fenêtre du bas ; jamais tableau et cartes montés ensemble (un champ ne s'enregistre qu'une fois). Sous le tableau : « + Ajouter un format » (bouton pilule en pointillé) et le total du stock initial ; encadré de marge sur la plage des lignes (« Marge de 58 à 60 % selon le format ») ; raccourcis en pilules qui recopient la première ligne (« Même prix pour tous les formats », « Même seuil pour tous »). Le menu « ⋯ » porte ce qui ne tient pas dans la ligne (référence et code-barres, dans une fenêtre du bas), le retrait de la vente et la suppression (« Supprimer » seulement si le format n'a jamais servi) ; la dernière ligne en vente ne se retire ni ne se supprime. « Revenir à un format unique » s'affiche dans l'en-tête quand il ne reste qu'une ligne. Les cartes latérales disent ce qui change (Vente : « La même pour tous les formats » ; Références : « se règlent par format, depuis le menu « ⋯ » »). Le bouton principal compte les lignes en création (« Créer l'article et ses 3 formats »). Tout s'enregistre **en un seul appel, tout ou rien**.

Audits : `docker compose run --rm e2e npm run audit:customer-form`, `audit:product-form` et `audit:product-formats` ; bandes et contrastes des en-têtes : `audit:header-bands` (voir `apps/frontend/e2e/README.md`).
