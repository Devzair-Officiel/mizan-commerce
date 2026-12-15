# Spécification — Stock commun d'un article (vrac et conditionnement à la demande)

> À placer dans `docs/specs/spec_stock_commun.md`. Document de travail pour Claude Code : à lire en entier avant le premier lot, puis lot par lot.
> Rédigée le 2026-12-08 à partir d'une lecture du dépôt (`apps/backend/apps/stock`, `products`, `orders`, `zakat`, `core`, `exports`, `public_pages` et `apps/frontend/components/products`) et d'une discussion avec le fondateur. Les points marqués **[À VÉRIFIER]** n'ont pas pu être confirmés dans le code : les contrôler avant d'écrire du code.

## 0. Objectif

Aujourd'hui le stock est compté **par format** (`ProductVariant.stock_quantity` = nombre de pots, de seaux…). Cela ne convient pas à un commerçant qui conditionne à la demande : il possède 100 kg de miel répartis dans des bidons de poids différents, et vend des seaux de 4, 7 ou 23 kg en transvasant. Il ne peut pas dire combien de seaux de 4 kg il « a ».

Objectif : permettre, **article par article et format par format**, de choisir :

1. **Stock par format** (comportement actuel, par défaut) : pots, bouteilles, pièces déjà conditionnées.
2. **Stock commun** : une quantité unique du contenu (100 kg, 500 gélules, 40 L) dont chaque vente de format retranche le contenu du format (un seau de 4 kg retranche 4 kg).

Le tout sans alourdir l'application : aucune nouvelle question tant qu'un article n'a qu'un format ; une seule question, en une phrase, quand il reçoit un deuxième format.

## 1. Constats vérifiés dans le code

| Constat | Conséquence |
|---|---|
| `ProductVariant.stock_quantity` est un cache : somme des `StockMovement` signés de la variante (`StockMovement._update_variant_cache`) | Le stock commun peut être une variante ordinaire : aucun nouveau mécanisme de cache |
| `StockMovement.variant` est obligatoire (`RESTRICT`) et toutes les lectures (niveaux, exports, zakat, tableau de bord) partent de `ProductVariant` | Garder le mouvement sur une variante évite de toucher au modèle des mouvements et à ces lectures |
| `create_movement()` est le seul point d'écriture ; il verrouille la ligne de la variante (`select_for_update`) | C'est ici que la vente d'un format est redirigée vers le stock commun |
| Les 5 appels de `orders/services.py` (réservation, libération, ajout, modification, retrait de ligne) passent tous par `create_movement` | Aucun changement dans les commandes |
| `ProductVariant.base_quantity` et `unit` existent déjà (« Quantité contenue par format ») mais sont descriptifs | Ils portent le contenu retranché ; `validate_base_quantity` existe dans les serializers |
| La vente n'est jamais bloquée par le stock ; le stock négatif est toléré | Même règle pour le stock commun |
| Les lectures qui comptent le stock par variante : `stock/services.py` (`stock_levels`, `build_levels_summary`), `products/services.py` (`STOCK_LEVELS`, `product_stock_totals`), `core/services.py` (`_qs_low_stock`), `zakat/services.py` (`_stock_variants`, `compute_stock_values`), `exports/stock_dataset.py` | Un format qui puise dans le stock commun a `stock_quantity = 0` en base : sans filtre, il serait compté « en rupture » et doublerait les valeurs |
| La zakat valorise « quantité × prix de vente » **et** « quantité × prix d'achat » (`_line_value` : `F(prix) * F('stock_quantity')`, formats actifs d'articles actifs à stock > 0), arrondit **une seule fois** la somme (`_round` : centime, `ROUND_HALF_UP`) et signale les formats sans prix d'achat (`formats_without_purchase_price`) | Le stock commun entre dans ces mêmes sommes, une seule fois, avec les mêmes règles d'arrondi et de signalement (voir § 4, « Règles de calcul ») |
| `docs/zakat_referentiel.md` (D5) : prix de vente au jour J (détail pour un détaillant, gros pour un grossiste) ou prix d'achat ; « formats sans prix : signalés, jamais ignorés en silence » ; aucune option recommandée | Le prix de vente du stock commun est choisi par le commerçant, jamais déduit par Mizan (décision 7) |
| `create_entry` remplace `purchase_price` du format par le prix de l'entrée (dernier prix d'achat) | Même règle pour le stock commun, par unité de contenu (décision 6) |
| `PublicCatalogVisibility` pointe une variante et lit `variant.is_out_of_stock` | La propriété du modèle doit tenir compte du stock commun |
| Le nom de la variante par défaut est stocké en français (`'Par défaut'`, voir `plan_avancement.md`) | Ne pas répéter l'erreur : le stock commun est identifié par un booléen, jamais par son nom |
| `ProductVariant.is_active`, `position` et la contrainte `unique_variant_packaging_per_product` s'appliquent à toutes les variantes | Le stock commun a un nom interne, jamais affiché |

## 2. Décisions produit validées

1. **Le choix se fait article par article, format par format.** Pas de réglage global de la boutique, pas de question à l'onboarding.
2. **Par format par défaut.** Un article à un seul format ne change pas. La question n'apparaît qu'à l'ajout du deuxième format.
3. **Une seule question, en une phrase** : « Chaque format a son propre stock » (pré-sélectionné) / « Un stock commun, réparti entre les formats ». Elle s'affiche dès le deuxième format quand l'unité de l'article est un poids, un volume ou une longueur (kg, g, L, mL, m) ; pour l'unité « pièce », un lien discret sous le tableau (« Ces formats partagent le même stock ? ») ouvre la même question (validé le 2026-12-09, lot 3). L'unité du stock commun est celle de l'article : tous ses formats l'ont, la question ne dépend donc pas du contenu.
4. **Modèle** : le stock commun est une variante ordinaire, marquée `is_stock_pool`. Un format qui puise dedans a `stock_source` vers elle. Un article a au plus un stock commun. Les deux modes peuvent coexister sur un article (miel : seaux sur le stock commun, pots de 250 g comptés à la pièce).
5. **Toute écriture de stock se fait sur le stock commun** (entrées, pertes, casse, usage interne, inventaire), en unité de contenu (kg, L, pièces). Seules les ventes (réservation, libération) passent par un format, converties automatiquement.
6. **Disponibilité d'un format qui puise** : indisponible quand le stock commun est inférieur à son contenu. Le seuil d'alerte et le prix d'achat sont portés par le stock commun, par unité de contenu. **Prix d'achat = dernier prix d'achat par unité** (validé le 2026-12-08) : chaque entrée avec un prix remplace le prix d'achat, comme pour les formats actuels (`create_entry`). Pas de coût moyen pondéré. **Exception, passage au stock commun (lot 5, validé le 2026-12-15)** : le prix d'achat proposé au départ est la moyenne pondérée des formats convertis, Σ (stock × prix d'achat) / Σ (stock × contenu), formats à stock > 0 avec un prix d'achat ; valeur de départ seulement, modifiable avant confirmation, remplacée par la prochaine entrée avec un prix. L'écran signale les formats sans prix d'achat (« leur stock sera valorisé au prix proposé »).
7. **Valeur de vente du stock commun (zakat, valeur du stock, exports)** (validé le 2026-12-08) : le commerçant saisit un **prix de vente de référence par unité de contenu** (par kg, par litre, par pièce), stocké dans `selling_price` du stock commun. Mizan n'en déduit aucun : il affiche seulement, à titre indicatif, le prix par unité de chaque format (ex. seau 4 kg : 12,50 €/kg ; seau 7 kg : 11,43 €/kg ; seau 23 kg : 10,00 €/kg) pour aider à choisir. Cela respecte D5 (« détail pour un détaillant, gros pour un grossiste », aucune option recommandée). Le prix de référence est **obligatoire et strictement positif** à la création du stock commun : jamais de valeur nulle silencieuse.
8. **Exactitude des calculs** : aucune division dans les chiffres de la zakat ni de la valeur du stock (le prix par unité affiché pour l'aide est de l'affichage seulement) ; une seule opération par ligne, `stock × prix` ; un seul arrondi, sur la somme (règle de l'existant) ; le stock commun n'est jamais compté deux fois ; le nombre de seaux estimé (« environ 25 seaux de 4 kg ») est indicatif et n'entre dans aucun calcul.
9. **Passage au stock commun plus tard** : action sur la fiche article, avec confirmation, qui convertit les stocks existants (§ lot 5). Le retour au stock par format est manuel.
10. **Vocabulaire** : « stock commun » partout dans l'interface, jamais « réserve » ni « pool ». Français au vouvoiement ; fr, en et ar.

## 3. Règles transverses (à respecter dans tous les lots)

- Quantités et prix en `Decimal`, jamais `float`. Conversions d'unités par table de facteurs `Decimal`.
- Aucune modification directe de `stock_quantity` : tout passe par `stock.services.create_movement()`.
- Tout queryset filtré par `shop_id` ; pas de lecture-puis-écriture hors verrou.
- **Ordre des verrous, sur tous les chemins** (validé le 2026-12-15, lot 5) : la ligne de l'article d'abord (`FOR NO KEY UPDATE`), puis les formats, stock commun compris, par id croissant. Aucun chemin ne verrouille un format puis l'article. Un mouvement verrouille la ligne qu'il écrit (le stock commun pour un format qui puise) ; les commandes trient leurs lignes par cette ligne (`orders.services._stock_items`) ; `update_product`, `sync_variants` et `check_variant_update` verrouillent formats et stock commun ensemble, par id. Le stock commun créé par la conversion reste invisible des autres transactions jusqu'au commit.
- Un format qui puise **n'a jamais de mouvement propre** : validation dans `create_movement` (erreur explicite) et dans les formulaires d'entrée, de sortie et d'inventaire.
- Fonctions de moins de 50 lignes ; la logique métier dans `services.py`, jamais dans les vues ni les serializers.
- Frontend : `typecheck`, `i18n:check`, `tokens:check`, `text:check` et `lint` avant tout commit ; un composant exporté par fichier ; pas de `useEffect` pour une action utilisateur.
- Ne modifier que les fichiers nécessaires ; pas de refonte annexe.

## 4. Modèle de données

### `ProductVariant` (migration `products/00xx`)

| Colonne | Type | Règle |
|---|---|---|
| `is_stock_pool` | BOOLEAN NOT NULL DEFAULT false | Cette variante est le stock commun de l'article |
| `stock_source` | FK vers `ProductVariant`, nullable, `on_delete=DO_NOTHING` (clé étrangère différée de PostgreSQL), `related_name='drawing_variants'` | Si renseigné, le format puise dans ce stock commun. Ni `PROTECT` ni `RESTRICT` : une clé vers la même table fait abandonner à Django le tri des suppressions (suppression d'une boutique en échec) ; le service refuse de supprimer un stock commun dont des formats puisent, et la base refuse toute suppression directe à la validation de la transaction |

Contraintes en base :
- `CheckConstraint` : un stock commun ne puise pas dans un autre (`NOT (is_stock_pool AND stock_source IS NOT NULL)`) ;
- `UniqueConstraint` partielle sur `product` quand `is_stock_pool` : un seul stock commun par article.

Contraintes vérifiées par le service (elles portent sur plusieurs lignes) : même boutique, même article, la source est un stock commun, contenu strictement positif, unités compatibles.

Le stock commun est créé avec `base_quantity = 1`, une `unit` (kg, L, piece, g, mL), `packaging_name` interne, `selling_price` = prix de vente de référence par unité (obligatoire, > 0, décision 7) et `is_active = true`. `stock_quantity` d'un format qui puise reste à 0 en base et n'est jamais lu : l'API expose une valeur calculée.

### Unités (`apps/stock/units.py`, nouveau)

Familles : masse (`g`, `kg`), volume (`mL`, `L`), pièces (`piece`), longueur (`m`). Le contenu d'un format exprimé dans l'unité du stock commun est `base_quantity × facteur(unité du format → unité du stock commun)`, avec des facteurs `Decimal` exacts (`1000`, `Decimal('0.001')`, jamais `float`). Deux unités de familles différentes sont refusées. **Précision** : la colonne `quantity` a 3 décimales ; si le contenu converti en a plus de 3 (ex. 0,5 g dans un stock en kg = 0,0005 kg), le format est **refusé avec un message clair** plutôt qu'arrondi : aucune quantité n'est jamais arrondie en silence.

### Règles de calcul (zakat, valeur du stock, exports)

Pour chaque ligne de stock :
- **Format qui a son propre stock** : inchangé (`stock_quantity × prix`, formats actifs d'articles actifs, stock > 0).
- **Stock commun** : une ligne par stock commun (article actif, stock commun actif, stock > 0), valeur de vente = `stock_quantity × selling_price` (prix de référence par unité), valeur d'achat = `stock_quantity × purchase_price` (dernier prix d'achat par unité), exclue et signalée si `purchase_price` est vide.
- **Format qui puise** : jamais compté (son stock en base est 0 et il est exclu par le filtre `own_stock()`).
- Stock commun à zéro ou négatif : exclu, comme aujourd'hui pour les formats.
- Pas d'arrondi par ligne : `stock (3 décimales) × prix (2 décimales)` est exact en `Decimal` ; seule la **somme** est arrondie au centime (`_round`, `ROUND_HALF_UP`), comme le fait déjà `compute_stock_values`.
- Signalement : un stock commun sans prix d'achat apparaît dans `formats_without_purchase_price` (avec son unité), jamais ignoré en silence.

**Exemple de référence** (à reprendre dans les tests) : article A en stock commun, 87,250 kg, prix de vente de référence 11,50 €/kg, dernier prix d'achat 8,00 €/kg ; article B par format, 10 pots à 30,00 € (achat 12,00 €).
- valeur de vente = 87,250 × 11,50 + 10 × 30,00 = 1003,375 + 300,00 = 1303,375 → **1303,38** (arrondi à la fin) ;
- valeur d'achat = 87,250 × 8,00 + 10 × 12,00 = 698,00 + 120,00 = **818,00** ;
- vente de 3 pots de 250 g depuis un stock commun en kg : sortie de 0,750 kg (stock : 87,250 → 86,500).

## 5. Lots

### Lot 1 — Backend : modèle et écriture du stock

- Migration et contraintes du § 4.
- `apps/stock/units.py` : table de facteurs, `content_in_unit(variant, unit)`, erreur claire si familles différentes.
- `ProductVariant` : propriétés `is_drawing` (puise dans un stock commun) et `available_quantity` (stock du stock commun ÷ contenu, **entier inférieur**, pour un format qui puise : 87,250 kg en seaux de 4 kg donnent 21 ; −0,750 kg donnent −1 ; `stock_quantity` sinon). `is_out_of_stock`, `is_low_stock`, `is_negative_stock` et `stock_state` des formats qui puisent se déduisent du stock commun : indisponible si stock < contenu ; négatif si stock < 0 ; faible si le stock commun est faible.
- `create_movement()` : si la variante puise, verrouiller le stock commun, convertir `quantité × contenu`, écrire le mouvement sur le stock commun avec le libellé « 2 × Seau 4 kg » dans `reason` (et `order_id` conservé). Refuser entrée, sortie manuelle, ajustement sur un format qui puise. `limit_to_available` ne s'applique qu'au stock commun.
- `products/services.py` : `set_stock_source(variant, pool)` et `create_stock_pool(product, unit, selling_price, ...)` avec toutes les validations, dont : prix de vente de référence strictement positif, contenu converti à 3 décimales au plus (sinon refus, jamais d'arrondi), unités de la même famille ; interdire de désactiver ou supprimer un stock commun dont des formats actifs puisent ; un stock commun n'est jamais supprimable tant que des formats puisent.
- Tests : conversion g/kg et mL/L, vente d'un format qui puise (réservation, libération à l'annulation, modification de quantité), refus d'un mouvement manuel sur un format qui puise, deux ventes concurrentes sur le même stock commun, contraintes de la base.

### Lot 2 — Backend : lectures et API

Découpé en **2a** (lectures et calculs : filtre `own_stock()`, zakat, exports, tableau de bord, recherche, page publique, refus des saisies sur un format qui puise, erreurs 400 de la création de commande) et **2b** (serializers de lecture et d'écriture des articles, refus de la vente directe du stock commun).

- **Filtre commun** : une méthode de queryset `ProductVariant.objects.own_stock()` (= `stock_source__isnull=True`) utilisée dans toutes les lectures qui comptent le stock : `stock_levels`, `build_levels_summary`, `STOCK_STATES` via `stock_levels`, `core/services._qs_low_stock`, `zakat/services._stock_variants`, `exports/stock_dataset.py`, `products/services` (`_active_variants` des niveaux d'article, `product_stock_totals`). Le stock commun y figure (ligne « Miel — stock commun »), pas les formats qui puisent. **[À VÉRIFIER]** la liste complète avec `grep -rn "stock_quantity" apps/backend` avant d'écrire.
- **Valeur du stock commun** : aucune nouvelle fonction de prix, aucun calcul dérivé. Le stock commun est une variante ordinaire (`selling_price` = prix de référence, `purchase_price` = dernier prix d'achat par unité) : `zakat._line_value` et `compute_stock_values` restent inchangés **dès que `_stock_variants` exclut les formats qui puisent** (filtre `own_stock()`). Les règles de calcul du § 4 s'appliquent telles quelles. Les lignes de la zakat (`_top_stock_lines`) et des exports portent aussi l'unité (kg, L, pièces) du stock commun.
- **Tests de calcul** (zakat) : l'exemple de référence du § 4 (1303,38 et 818,00) ; un format qui puise n'ajoute jamais de valeur ; stock commun à zéro et négatif exclus ; stock commun sans prix d'achat signalé dans `formats_without_purchase_price` et exclu de la valeur d'achat ; la valeur de vente du stock commun reste dans la somme même sans prix d'achat ; égalité de la valeur du stock entre la zakat, la page Stock (`purchase_value`) et l'export (test d'égalité existant à étendre) ; fiche figée après le jour J et `refresh_stock` (comportement inchangé) ; aucune fuite d'une autre boutique.
- **Serializers** : `ProductVariantSerializer` expose `is_stock_pool`, `stock_source` (id) et `available_quantity` ; pour un format qui puise, `stock_quantity` renvoie la quantité disponible calculée (le sélecteur de commande lit déjà ce champ pour avertir d'un stock négatif). `ProductSerializer` : la liste `variants` exclut le stock commun, qui sort dans un objet `stock_pool` (id, unité, stock, seuil, prix de vente de référence et prix d'achat par unité, état ; `null` sans stock commun). Les agrégats (prix min/max, nombre de formats, état) ne portent que sur les formats vendables. `GET /products/<id>/variants/` exclut aussi le stock commun. Le nom interne du stock commun ne sort jamais (`packaging_name` vide). Formats et stock commun préchargés : aucune requête par format. Aucun `fields = '__all__'`.
- **Écriture** : à la création et à la modification d'un article, une ligne de format accepte `uses_common_stock` (booléen) ; un objet `stock_pool` porte l'unité, le prix de vente de référence par unité (> 0), le stock initial, le seuil et le prix d'achat par unité. L'article ne contient jamais un format qui puise sans stock commun. Tout ou rien : une ligne refusée n'écrit ni article, ni stock commun, ni mouvement. Règles (lot 2b) :
  - `stock_pool` passe par `create_stock_pool` (création) et `check_variant_update` (modification) ; l'unité ne change jamais ; clé absente = rien ne change ; `null` refusé si un stock commun existe (« Le stock commun ne se supprime pas. ») ; `initial_stock` refusé sur un article existant (« Le stock commun se modifie par une entrée ou un inventaire. ») : un stock commun ajouté à un article existant démarre à 0 ; refusé sur un service ; refusé avec l'ancien appel à un seul `variant`.
  - Un **nouveau** format avec `uses_common_stock` est rattaché par `set_stock_source`, sans stock propre : `unit` et `base_quantity` obligatoires (contenu convertible dans l'unité du stock commun) ; `initial_stock`, `purchase_price` et `low_stock_threshold` refusés ; refusé sans stock commun.
  - Un format **existant** ne se rattache pas et ne se détache pas (conversion : lot 5).
  - `POST /products/<id>/variants/` refuse `uses_common_stock` : un format qui puise s'ajoute depuis la fiche article.
- **Saisie du stock commun** (lots 2b, 3 et 4, manuelle ou OCR) : toujours dans l'unité du stock commun (kg, L…), prix d'achat **par unité** (par kg), l'unité affichée à côté des champs. Jamais par conditionnement : une facture de 2 seaux à 230 € s'enregistre en kg au prix par kg, sinon la valeur d'achat (zakat) serait fausse (2 kg à 230 €/kg).
- **Entrées, sorties, inventaire** (`load_stock_variants`) : accepter le stock commun, refuser un format qui puise avec un message explicite.
- **Vente directe du stock commun refusée (lot 2b)** : le stock commun n'est pas un format vendable, son `selling_price` est un prix de référence qui sert à valoriser le stock. Toute ligne qui accepte une variante (commandes, devis, factures, page publique) refuse le stock commun avec le message « Le stock commun ne se vend pas : choisissez un format. » : 400 à la création d'une commande et à l'ajout d'une ligne (`add_item`) ; devis et factures n'ont pas de ligne liée à une variante, leurs suggestions de ligne excluent le stock commun ; page publique : lot 2a. Les refus métier du stock lèvent une `StockRuleError` (`apps/stock/errors.py`, dont hérite `UnitConversionError`) ; la création de commande n'attrape qu'elle (toute autre `ValueError` reste une 500).
- **OCR (lot 2b)** : les formats qui puisent ne sont jamais candidats (ni par la mémoire fournisseur) ; le stock commun est un candidat à part entière, qui expose `unit` et `is_stock_pool` et **ne préremplit ni la quantité ni le prix** (`prefill_quantity`, `prefill_unit_price` à `null`) ; une ligne de revue qui cible un format qui puise est refusée en 400.
- **Recherche des mouvements** : le stock commun ne se trouve pas par son nom interne. Pour vendre au poids, on crée un format « 1 kg » qui puise dans le stock commun. Le lot 2a l'exclut déjà des prix affichés (liste des articles, recherche, page publique) et du « dernier format actif ».
- **Page publique** : `select_related('stock_source')` sur le catalogue pour éviter une requête par format. **[À VÉRIFIER]** les requêtes du catalogue public.
- Journal d'audit : la création d'un stock commun (`stock_pool_created`) et le passage d'un format au stock commun (`variant_stock_source_set`), par `core/log_action`, avec l'unité et le contenu, jamais de montant.
- Tests : un test par lecture listée ci-dessus (un format qui puise n'est jamais compté deux fois), et l'API de lecture et d'écriture.

### Lot 3 — Frontend : formulaire article

- `StockModeChoice` (nouveau, un composant par fichier) : la question en une phrase, deux choix, affichée en tête de `ProductFormatsSection` selon la décision 3 (dès le deuxième format pour une unité mesurée, sur demande par un lien pour la pièce). Uniquement à la création : en modification, le mode est fixé.
- Mode **par format** : formulaire strictement inchangé (pas de colonne Contenu, `base_quantity` à 1 comme aujourd'hui).
- Mode **commun** :
  - les lignes de format (`FormatTableRow`, `FormatCard`) n'ont plus ni stock, ni prix d'achat, ni seuil ; elles gardent le nom, le prix de vente et une colonne **Contenu** dans l'unité de l'article (suffixe « kg »), obligatoire et strictement positive, sans sélecteur d'unité par ligne ;
  - `CommonStockSection` (nouveau) : « Stock total » (création) dans l'unité de l'article, seuil d'alerte, **prix de vente de référence par unité** (obligatoire) et prix d'achat **par unité**, l'unité affichée à côté de chaque champ (« kg », « € / kg ») ; dessous, en lecture seule, le prix par unité de chaque format (« Seau 4 kg : 12,50 € / kg ») et l'estimation « environ 25 seaux de 4 kg » (arrondie à l'entier inférieur, jamais utilisée dans un calcul) ;
  - marge par format : (prix de vente − prix d'achat par unité × contenu) / prix de vente (ex. seaux de 4, 7 et 23 kg à 50, 80 et 230 €, achat 6,50 €/kg : 48 %, 43 %, 35 %).
- Schéma Zod (`productFormSchema.ts`, `useProductFormats.ts`, `useSaveProduct.ts`) : `stock_mode`, stock commun, `uses_common_stock` par nouveau format ; le stock initial passe au stock commun.
- En modification : stock actuel du stock commun en lecture seule, avec le lien « Entrée de stock » ; unité non modifiable ; un format existant ne se rattache pas et ne se détache pas.
- **Limite V1** : en modification, un nouveau format d'un article en stock commun puise automatiquement dans le stock commun ; on n'ajoute pas par le formulaire un format compté à part (la coexistence des deux modes de la décision 4 reste possible par l'API).
- Messages de refus du serveur : un seul fichier de correspondance texte du serveur → clé de traduction (`lib/hooks/useServerMessage.ts`, espace `server_messages`), repli sur le texte brut si aucune correspondance (jamais de clé technique affichée).
- Backend : un stock commun sans format en vente qui y puise est refusé (« Ajoutez au moins un format qui puise dans le stock commun. ») ; retirer de la vente ou supprimer le dernier format qui puise est refusé.
- Textes `articles.form.*` en fr, en, ar ; `npm run i18n:check`.
- **Le lot 3 n'est pas déployable seul** : les écrans d'entrée de stock ne proposent pas encore le stock commun avec un prix d'achat par unité (lot 4). Déployer les lots 3 et 4 ensemble.

### Lot 4 — Frontend : stock, commande, tableau de bord

- Page Stock (`components/stock/levels/*`) : une ligne « Article — stock commun » avec le total ; pas de ligne pour les formats qui puisent ; état et seuil du stock commun.
- Entrée, sortie, inventaire (`useStockEntryForm`, `useStockExitForm`, `StockVariantOptions`, `QuickEntryForm`) : le sélecteur propose le stock commun (quantité dans son unité), jamais un format qui puise ; quantité et prix d'achat par unité, l'unité affichée à côté des champs ; le libellé dit explicitement « Prix d'achat par unité » (« par kg », reporté du lot 3).
- Import de facture (OCR) : un candidat `is_stock_pool` impose la saisie dans son unité (`unit`) et du prix par unité, sans préremplissage (`prefill_quantity` et `prefill_unit_price` à `null`) ; les autres candidats reprennent ces deux valeurs.
- Sélecteur de commande (`variantPick.ts`, `VariantView`, `DesktopInlineVariants`, `QuickAddProductForm`) : lit `stock_quantity` renvoyé par l'API ; le format indisponible s'ajoute quand même (la vente n'est jamais bloquée) avec l'avertissement habituel.
- `LowStockList` du tableau de bord : lit les niveaux filtrés du lot 2.
- Audits Playwright concernés : `stock`, `orders`, `articles` (**[À VÉRIFIER]** les noms exacts dans `apps/frontend/e2e/README.md`) ; ajouter un cas « article en stock commun ».

**Décisions du lot 4** (étape 0 validée) :

- **Règle transverse** : aucun écran n'additionne `stock_quantity` ou `stock_total` d'un article en stock commun ; un format qui puise affiche `available_quantity` (estimation) et ne se somme jamais. L'unité s'affiche à côté d'une quantité de stock commun, jamais pour la pièce (B3) ; la quantité d'un format compté à part reste un nombre de formats.
- **B1** : chaque ligne de stock commun des niveaux porte `drawing_formats` (`[{packaging_name, available_quantity}]`, formats actifs), chargés par prefetch (nombre de requêtes testé).
- **B2** : la recherche des niveaux trouve le stock commun par le code-barres, la référence ou le nom d'un format qui puise (mention « via Seau 5 kg ») ; le nom interne du stock commun n'est plus cherchable. Sur un stock commun, la quantité n'est **jamais** préremplie (ni à 1, ni par une douchette : un seau scanné vaut 5 kg, pas 1) : le champ quantité reçoit le focus. Même règle pour `?variant=` vers un format qui puise et pour le rapprochement OCR (`prefill_*` toujours nuls).
- **C1** : la notification d'une entrée (et celle d'`InvoiceEntryReview`) donne un total par unité (« 12 pièces · 25 kg ») ; affichage inchangé si tout est en pièces.
- **C2** : libellé « Prix d'achat par kg » (par pièce, par litre… selon l'unité), suffixe « € / kg » ; l'arrondi au centime n'est mentionné que si l'écart dépasse un centime (question 3).
- **D1 — Limite V1** : deux formats du même stock commun dans une même vente sont comparés chacun séparément au stock commun pour l'avertissement de stock insuffisant (question 2) ; la vente n'est jamais bloquée.
- **E1** : la quantité du stock faible du tableau de bord se formate par i18n (unité comprise), avec test.
- **F1** : un nouveau rapprochement OCR écrase toujours l'ancien. **F2** : l'audit `stock` est étendu ; nouvel audit `common-stock-pages` (fiche, Stock, tableau de bord, sélecteur de commande et page publique, où le stock commun n'apparaît jamais).

Découpage : **lot 4a** = fiche article, pages Stock (lecture, recherche, mouvements), tableau de bord, backend B1/B2 (commit backend séparé) ; **lot 4b** = entrées (C), commande (D), OCR et audit `stock` (F).

**Notes du lot 4b** :

- **D1, ce que voit le commerçant** : un format qui puise affiche « Environ N disponibles » (N = `available_quantity`, entier inférieur) dans le sélecteur de commande, mobile et desktop ; l'avertissement de stock insuffisant est indicatif et ne bloque jamais la vente. Limite V1 : deux formats du même stock commun dans une même vente (2 seaux de 4 kg + 3 pots de 1 kg sur 10 kg) sont chacun comparés aux 10 kg, sans cumul ; la vente passe, le stock commun devient négatif et s'affiche « à régulariser ».
- **C2, arrondi au centime** : la mention « Écart de … avec le total lu » n'existe que dans l'import de facture (`InvoicePoolHint`), seul écran qui connaît un montant total (celui lu sur la facture). L'entrée à la main et l'entrée rapide n'ont pas de total de référence : rien n'y est mentionné (aucun montant inventé).
- **Comptages de la page Stock** : `build_levels_summary` renvoie `levels` (lignes de la page, le stock commun en est une) et `formats` (formats suivis : comptés à part + qui puisent ; le stock commun n'est pas un format). L'en-tête « N formats suivis » lit `formats`.
- **Liste des articles** : `stock_unit` (unité du stock commun, `null` sinon) ; `total_stock` d'un article en stock commun est le stock commun seul (« 20 kg »), jamais additionné aux pièces d'un format compté à part.
- **Audit de cohérence des valeurs** (`audit-stock-values`, boutique réservée `e2e-values@example.com`, sans article) : l'exemple de référence du § 4 donne 818,00 (achat) sur la page Stock, la fiche article et la zakat, 1303,38 (vente) dans la zakat ; cas du demi-centime 47,765 kg × 17,00 = 812,005 → 812,01. **Écart constaté puis corrigé** : la colonne « Valeur » de la ligne sur la page Stock (desktop) affichait 812,00 au lieu de 812,01 — `purchase_value` de `StockLevelSerializer` (`apps/stock/serializers.py`) était un `DecimalField` sans `rounding`, DRF arrondissait donc au pair (`ROUND_HALF_EVEN`), alors que la carte du haut, la fiche, la zakat et l'export arrondissent en `ROUND_HALF_UP`. Le champ porte désormais `rounding=ROUND_HALF_UP` (test `StockLevelValueRoundingTest`) ; l'audit passe 20/20. La valeur de vente n'est affichée que par la zakat (ni la page Stock ni la fiche n'en ont).
- **À corriger à part** (constatés pendant le lot, hors périmètre) :
  - export du stock : le total « formats » compte les lignes (`Count('pk')` sur les niveaux) — le stock commun y compte pour un format et les formats qui puisent n'y comptent pas, à l'inverse de l'en-tête de la page Stock ;
  - arabe : virgule latine en dur dans la ligne de mouvement (« Stock commun, … ») ;
  - `CatalogItem` : « Rupture » et « Sur devis » en dur (hors `t()`) ;
  - page publique : prix formatés en `fr-FR` quelle que soit la langue.

### Lot 5 — Passage d'un article existant au stock commun, documentation

- Les formats d'un article existant ont tous `base_quantity = 1` (le formulaire ne demande le contenu qu'en mode commun) : la conversion **demande le contenu de chaque format** avant de l'exécuter.
- Service `convert_to_common_stock` (`apps/products/conversion.py`), tout ou rien : crée le stock commun, y inscrit par un ajustement « Reçu des formats » (pas une entrée : rien n'a été acheté) la somme `stock × contenu` des formats choisis (négatifs compris ; aucun mouvement si elle est nulle), neutralise le stock propre de chaque format par un ajustement « Transféré au stock commun », puis renseigne `stock_source`. L'historique des mouvements est conservé. Action sur la fiche article avec confirmation.
- La conversion refuse de s'exécuter tant que des commandes à préparer ou préparées ont réservé les formats choisis (le refus liste 5 numéros au plus) ; une commande expédiée ne bloque pas : annulée ensuite, sa libération crédite le stock commun de quantité × contenu. `set_stock_source` n'est appelé que par ce service.
- Confirmation : le client renvoie le stock attendu de chaque format et les valeurs d'achat et de vente « avant » vues à l'aperçu ; le service les relit sous verrou et refuse au moindre écart (409 `stale`). Écart de valeur non nul : case « J'ai pris connaissance de l'écart de valeur » obligatoire. Aucune annulation. Mêmes rôles que l'ajustement de stock. Les associations OCR mémorisées vers un format converti sont ignorées, ni modifiées ni supprimées.
- Mise à jour de `docs/schema_base_donnees.md` (§ `product_variants`, sémantique du stock), de `docs/urs_saas_commercant_mobile.md` (nouvelles user stories), de `docs/plan_avancement.md` (voir § 7) et de `CLAUDE.md` (règle : un format qui puise n'a jamais de mouvement propre).
- Mise à jour de `docs/zakat_referentiel.md` (§ 5, ligne « Stock ») : « Σ quantité × prix (D5), formats actifs à stock > 0 ; un stock commun compte une seule fois, à son prix de référence par unité saisi par le commerçant (vente) ou au dernier prix d'achat par unité (achat) ». Lire ce document en entier avant de toucher au module zakat.

## 6. Composants et patterns à réutiliser

- `create_movement`, `adjust_to_count`, `create_entry`, `create_exit` (`apps/backend/apps/stock/services.py`) : ne rien dupliquer, rediriger dans `create_movement`.
- `FormSection`, `FormField`, `FIELD_CONTROL`, `StockEntryButton`, `useFormatNumber` pour l'interface.
- Les tests de concurrence et de stock existants dans `apps/backend/apps/stock/tests.py` comme modèle.

## 7. Lignes à ajouter dans `docs/plan_avancement.md`

### Lot 9 — Stock commun (vrac et conditionnement à la demande)

- [ ] Lot 1 — Modèle (`is_stock_pool`, `stock_source`), unités compatibles, redirection dans `create_movement`
- [ ] Lot 2 — Lectures (niveaux, tableau de bord, zakat, exports, page publique) et API
- [ ] Lot 3 — Formulaire article : question du stock commun et section Stock adaptée
- [ ] Lot 4 — Pages Stock, sélecteur de commande, tableau de bord
- [ ] Lot 5 — Conversion d'un article existant, documentation

## 8. Questions ouvertes (à trancher avant ou pendant le lot concerné)

1. **Traçabilité des ventes** : le libellé « 2 × Seau 4 kg » est dans `reason`. Faut-il une colonne `StockMovement.via_variant` pour filtrer l'historique par format ? Proposition : non en V1, le lien avec la commande suffit.
2. **Plusieurs lignes d'une même commande sur un même stock commun** : l'avertissement de stock négatif compare chaque ligne séparément. Proposition : accepter cette limite en V1, la vente n'est jamais bloquée. **Tranchée** : limite V1 acceptée (lot 4, D1).
3. **Prix d'achat par unité arrondi au centime** : `purchase_price` a 2 décimales ; un seau de 7 kg payé 80,00 € donne 11,43 €/kg (réel : 11,428571…), soit un écart de 0,001 € par kg. Limite acceptée en V1, identique à celle des formats actuels ; l'écran d'entrée la mentionne seulement si l'écart dépasse un centime. Passer `purchase_price` à 4 décimales serait une évolution séparée, touchant tout le stock. **Tranchée** (lot 4, C2).
4. **Casse d'un seau** : une perte se saisit sur le stock commun, en kg (décision 5). Faut-il un raccourci « perte d'un seau de N kg » ? Proposition : non en V1.
