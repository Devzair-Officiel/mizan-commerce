# URS — SaaS mobile-first pour commerçants

## 1. Résumé du projet

L'application est un SaaS mobile-first destiné aux petits commerçants qui gèrent aujourd'hui leur activité avec WhatsApp, des notes téléphone, du papier, des conversations dispersées et peu d'organisation centralisée.

L'objectif est de leur proposer une application simple, épurée et intuitive pour gérer :

- les produits ;
- le stock ;
- les clients ;
- les commandes ;
- les expéditions ;
- les notes et rappels ;
- la zakat commerciale ;
- les messages WhatsApp prêts à envoyer ;
- les publications Telegram (abandonnées, voir `docs/plan_avancement.md`) ;
- une page web publique de présentation ;
- un espace de mise en relation halal entre porteurs de projets et partenaires potentiels ;
- des fonctionnalités futures d'OCR et de détection visuelle.

L'application ne doit pas être pensée comme un ERP complexe, mais comme un assistant quotidien de commerce utilisable principalement depuis un téléphone.

---

## 2. Vision produit

### Objectif principal

Permettre à un commerçant de centraliser son activité dans une seule application simple :

> stock, ventes, clients, colis, notes, rappels, zakat, communication et présence en ligne.

### Positionnement

> Une application mobile simple pour gérer, présenter et développer son commerce depuis son téléphone.

### Problèmes résolus

- Informations dispersées dans WhatsApp, Notes, papier ou conversations.
- Manque de visibilité sur le stock réel.
- Commandes oubliées ou mal suivies.
- Clients et adresses difficiles à retrouver.
- Relances et paiements oubliés.
- Difficulté à préparer les colis.
- Calcul de zakat fait manuellement ou approximativement.
- Absence de page web simple pour présenter ses produits.
- Difficulté à publier régulièrement sur Telegram ou préparer ses messages WhatsApp.
- Difficulté à trouver des partenaires halal pour concrétiser des projets sans prêt à intérêt.

---

## 3. Périmètre fonctionnel global

L'application est organisée autour des modules suivants :

1. Authentification et compte utilisateur
2. Boutique / espace commerçant
3. Tableau de bord
4. Produits
5. Stock
6. Clients
7. Commandes
8. Expédition
9. Notes et rappels
10. Zakat commerciale
11. OCR
12. Détection d'objets / inventaire visuel
13. QR code / scan produit
14. Automatisations internes
15. Messages WhatsApp préparés
16. Publications Telegram
17. Page web publique / mini-site
18. Projets et partenariats halal
19. Exports
20. Sécurité et droits
21. Abonnement SaaS

---

# 4. URS — Authentification et compte

## URS-001 — Création de compte

**En tant que** commerçant,  
**je veux** créer un compte simplement,  
**afin de** commencer à utiliser l'application pour gérer mon activité.

### Critères d'acceptation

- L'utilisateur peut créer un compte avec email et mot de passe.
- L'utilisateur peut renseigner le nom de sa boutique.
- L'utilisateur peut se connecter après inscription.
- Un message d'erreur clair s'affiche si l'email est déjà utilisé.

---

## URS-002 — Connexion

**En tant que** commerçant,  
**je veux** me connecter rapidement à mon espace,  
**afin de** accéder à mes produits, clients, commandes et stock.

### Critères d'acceptation

- L'utilisateur peut se connecter avec email et mot de passe.
- L'utilisateur reste connecté sur son téléphone.
- Un message clair s'affiche si les identifiants sont incorrects.

---

## URS-003 — Mot de passe oublié

**En tant que** commerçant,  
**je veux** pouvoir réinitialiser mon mot de passe,  
**afin de** récupérer l'accès à mon compte si je l'oublie.

### Critères d'acceptation

- L'utilisateur peut demander un lien de réinitialisation.
- Le lien permet de définir un nouveau mot de passe.
- L'ancien mot de passe ne fonctionne plus après modification.

---

# 5. URS — Boutique / espace commerçant

## URS-004 — Création de boutique

**En tant que** commerçant,  
**je veux** créer ma boutique dans l'application,  
**afin de** gérer mes produits et mes ventes dans un espace dédié.

### Critères d'acceptation

- Une boutique est créée au moment de l'inscription.
- La boutique possède un nom.
- Les produits, clients et commandes sont rattachés à cette boutique.

---

## URS-005 — Modification des informations de boutique

**En tant que** commerçant,  
**je veux** modifier les informations de ma boutique,  
**afin de** garder mes données à jour.

### Critères d'acceptation

- L'utilisateur peut modifier le nom de la boutique.
- L'utilisateur peut modifier la devise.
- L'utilisateur peut modifier le pays.
- Les changements sont sauvegardés.

---

# 6. URS — Tableau de bord

## URS-006 — Voir le résumé du jour

**En tant que** commerçant,  
**je veux** voir un résumé de mon activité du jour,  
**afin de** savoir rapidement ce que je dois faire.

### Critères d'acceptation

- Le tableau de bord affiche les commandes à préparer.
- Il affiche les paiements en attente.
- Il affiche les produits en stock faible.
- Il affiche les rappels du jour.
- Il affiche un bloc Ventes (chiffre d'affaires : commandes non annulées, au fuseau de la boutique) sur 7 jours, 12 mois ou depuis l'ouverture de la boutique (un point par mois, ou par semaine avant deux mois d'activité) : courbe, total, évolution par rapport à la période précédente (7 jours et 12 mois), meilleur mois et moyenne mensuelle (12 mois).
- Au survol ou au clavier, chaque point de la courbe donne son montant et son nombre de commandes ; un tableau équivalent est lu par les lecteurs d'écran.
- La période choisie est gardée sur le compte de l'utilisateur.
- L'affichage est optimisé pour mobile.

---

## URS-007 — Accès rapide aux actions principales

**En tant que** commerçant,  
**je veux** accéder rapidement aux actions importantes,  
**afin de** gagner du temps sur téléphone.

### Critères d'acceptation

- Un bouton "Nouvelle vente" est visible depuis l'accueil.
- Un bouton "Ajouter produit" est accessible rapidement.
- Un bouton "Ajouter client" est accessible rapidement.
- Les boutons sont faciles à utiliser sur mobile.

---

# 7. URS — Produits

## URS-008 — Ajouter un produit

**En tant que** commerçant,  
**je veux** ajouter un produit,  
**afin de** suivre mon stock et mes ventes.

### Critères d'acceptation

- L'utilisateur peut saisir le nom du produit.
- L'utilisateur peut ajouter une photo.
- L'utilisateur peut saisir le prix d'achat.
- L'utilisateur peut saisir le prix de vente.
- L'utilisateur peut saisir la quantité initiale.
- Le produit apparaît dans la liste des produits.

---

## URS-009 — Prendre une photo produit depuis mobile

**En tant que** commerçant,  
**je veux** prendre une photo directement avec mon téléphone,  
**afin de** l'associer rapidement à un produit.

### Critères d'acceptation

- L'utilisateur peut ouvrir l'appareil photo depuis le formulaire produit.
- La photo est attachée au produit.
- La photo est visible sur la fiche produit.
- L'utilisateur peut remplacer la photo.

---

## URS-010 — Modifier un produit

**En tant que** commerçant,  
**je veux** modifier les informations d'un produit,  
**afin de** corriger ou mettre à jour mes données.

### Critères d'acceptation

- L'utilisateur peut modifier le nom.
- L'utilisateur peut modifier les prix.
- L'utilisateur peut modifier la photo.
- L'utilisateur peut modifier l'emplacement.
- Les modifications sont enregistrées.

---

## URS-011 — Désactiver un produit

**En tant que** commerçant,  
**je veux** désactiver un produit que je ne vends plus,  
**afin de** garder une liste propre sans perdre l'historique.

### Critères d'acceptation

- Le produit peut être marqué comme inactif.
- Le produit inactif n'apparaît plus dans les ventes par défaut.
- L'historique du produit reste consultable.

---

## URS-103 — Supprimer un article

**En tant que** commerçant,  
**je veux** supprimer un article créé par erreur,  
**afin de** garder un catalogue propre.

### Critères d'acceptation

- La suppression n'est possible que si l'article n'a jamais servi : aucune vente, aucun mouvement de stock autre que son stock initial.
- Sinon, l'article peut seulement être désactivé (URS-011), et un message l'explique.
- La suppression demande une confirmation.
- Un format qui a servi ne se supprime pas : il peut être retiré de la vente (URS-091).

---

## URS-012 — Rechercher un produit

**En tant que** commerçant,  
**je veux** rechercher rapidement un produit,  
**afin de** le retrouver sans perdre de temps.

### Critères d'acceptation

- La recherche fonctionne par nom.
- La recherche fonctionne par référence.
- Les résultats s'affichent rapidement.
- La recherche est utilisable sur mobile.

---

# 8. URS — Stock

## URS-013 — Voir le stock disponible

**En tant que** commerçant,  
**je veux** voir la quantité disponible de chaque produit,  
**afin de** savoir ce que je peux vendre.

### Critères d'acceptation

- Chaque produit affiche sa quantité disponible.
- Les produits en rupture sont visibles.
- Les produits en stock faible sont signalés.

---

## URS-014 — Ajouter une entrée de stock

**En tant que** commerçant,  
**je veux** ajouter une entrée de stock,  
**afin de** enregistrer un réassort fournisseur.

### Critères d'acceptation

- L'utilisateur choisit le produit.
- L'utilisateur saisit la quantité ajoutée.
- La quantité du produit augmente.
- Un mouvement de stock est créé.

---

## URS-015 — Ajouter une sortie de stock

**En tant que** commerçant,  
**je veux** enregistrer une sortie de stock,  
**afin de** corriger une perte, une casse ou une sortie hors commande.

### Critères d'acceptation

- L'utilisateur choisit le produit.
- L'utilisateur saisit la quantité retirée.
- L'utilisateur indique une raison.
- La quantité du produit diminue.
- Un mouvement de stock est créé.

---

## URS-016 — Historique des mouvements de stock

**En tant que** commerçant,  
**je veux** consulter l'historique du stock,  
**afin de** comprendre les entrées, sorties et corrections.

### Critères d'acceptation

- Chaque mouvement affiche une date.
- Chaque mouvement affiche le produit concerné.
- Chaque mouvement affiche la quantité.
- Chaque mouvement affiche la raison.
- Les mouvements liés à une commande sont identifiables.

---

## URS-017 — Alerte stock faible

**En tant que** commerçant,  
**je veux** être alerté quand un produit est presque épuisé,  
**afin de** le recommander à temps.

### Critères d'acceptation

- L'utilisateur peut définir un seuil d'alerte.
- Le produit apparaît dans "stock faible" quand le seuil est atteint.
- L'alerte est visible sur le tableau de bord.

---

# 9. URS — Clients

## URS-018 — Ajouter un client

**En tant que** commerçant,  
**je veux** enregistrer un client,  
**afin de** retrouver facilement ses informations.

### Critères d'acceptation

- L'utilisateur peut saisir le nom du client.
- L'utilisateur peut saisir le téléphone.
- L'utilisateur peut saisir l'adresse.
- L'utilisateur peut ajouter une note.
- Le client apparaît dans la liste des clients.

---

## URS-019 — Modifier un client

**En tant que** commerçant,  
**je veux** modifier les informations d'un client,  
**afin de** garder ses coordonnées à jour.

### Critères d'acceptation

- L'utilisateur peut modifier le nom.
- L'utilisateur peut modifier le téléphone.
- L'utilisateur peut modifier l'adresse.
- L'utilisateur peut modifier les notes.

---

## URS-020 — Voir l'historique d'un client

**En tant que** commerçant,  
**je veux** voir l'historique des commandes d'un client,  
**afin de** savoir ce qu'il a déjà acheté.

### Critères d'acceptation

- La fiche client affiche ses commandes.
- La fiche client affiche les montants commandés.
- La fiche client affiche les paiements en attente.
- La fiche client affiche la dernière commande.

---

## URS-021 — Marquer un client à relancer

**En tant que** commerçant,  
**je veux** marquer un client à relancer,  
**afin de** ne pas oublier de le contacter.

### Critères d'acceptation

- L'utilisateur peut créer un rappel lié au client.
- Le rappel apparaît dans le tableau de bord.
- Le rappel peut être marqué comme terminé.

---

# 10. URS — Commandes

## URS-022 — Créer une commande

**En tant que** commerçant,  
**je veux** créer une commande rapidement,  
**afin de** enregistrer une vente sans passer par mes notes ou WhatsApp.

### Critères d'acceptation

- L'utilisateur peut sélectionner ou créer un client.
- L'utilisateur peut ajouter un ou plusieurs produits.
- L'utilisateur peut modifier les quantités.
- Le total est calculé automatiquement.
- La commande est enregistrée.

---

## URS-023 — Créer une vente rapide sans client

**En tant que** commerçant,  
**je veux** créer une vente sans forcément enregistrer un client,  
**afin de** gérer les ventes rapides.

### Critères d'acceptation

- L'utilisateur peut créer une commande sans client.
- Les produits sont ajoutés normalement.
- Le stock est mis à jour.
- La vente apparaît dans l'historique.

---

## URS-024 — Calcul automatique du total

**En tant que** commerçant,  
**je veux** que le total de la commande soit calculé automatiquement,  
**afin de** éviter les erreurs.

### Critères d'acceptation

- Le total des produits est calculé.
- Les frais de livraison peuvent être ajoutés.
- Une remise peut être appliquée.
- Le total final est affiché clairement.

---

## URS-025 — Suivre le statut de paiement

**En tant que** commerçant,  
**je veux** suivre le paiement d'une commande,  
**afin de** savoir ce qui est payé ou non.

### Critères d'acceptation

- Une commande peut être "non payée".
- Une commande peut être "payée".
- Une commande peut être "acompte reçu".
- Les commandes non payées apparaissent dans le dashboard.

---

## URS-026 — Suivre le statut de préparation

**En tant que** commerçant,  
**je veux** suivre l'état de préparation d'une commande,  
**afin de** savoir ce que je dois préparer ou expédier.

### Critères d'acceptation

- Une commande peut être en brouillon.
- Une commande peut être à préparer.
- Une commande peut être préparée.
- Une commande peut être expédiée.
- Une commande peut être annulée.

---

## URS-027 — Réserver le stock à la commande

**En tant que** commerçant,  
**je veux** que le stock soit réservé quand une commande est à préparer,  
**afin de** savoir à tout moment ce qui est disponible et ce qui est déjà promis à un client.

### Critères d'acceptation

- Le stock est diminué lorsque la commande passe à "à préparer".
- Le stock est restauré si la commande est annulée.
- Un mouvement de stock est créé automatiquement.
- Une vente n'est jamais bloquée par le stock : un format peut passer en négatif ; il est signalé « à régulariser » jusqu'à la prochaine entrée ou correction.

---

## URS-101 — Modifier une commande

**En tant que** commerçant,  
**je veux** modifier une commande déjà enregistrée,  
**afin de** corriger une erreur ou suivre une demande du client sans recréer la commande.

### Critères d'acceptation

- Une commande « à préparer » ou « préparée » peut être modifiée ; une commande remise ou annulée ne peut plus l'être, et un message l'explique.
- L'utilisateur peut changer le client, ajouter ou retirer des articles, changer les quantités, la remise et les frais de livraison.
- La modification se fait sur le même écran que la création d'une commande.
- Chaque ligne vaut prix unitaire × quantité ; les totaux sont recalculés à l'enregistrement.
- Le stock réservé suit les changements de quantité.
- Quitter l'écran avec des changements non enregistrés demande une confirmation.
- Une facture déjà émise à partir de la commande n'est pas modifiée (URS-099).

---

# 11. URS — Expédition

## URS-028 — Ajouter les informations de livraison

**En tant que** commerçant,  
**je veux** enregistrer les informations de livraison d'une commande,  
**afin de** préparer l'expédition correctement.

### Critères d'acceptation

- L'utilisateur peut saisir ou récupérer l'adresse client.
- L'utilisateur peut choisir un mode de livraison.
- L'utilisateur peut ajouter une note de livraison.

---

## URS-029 — Générer une fiche colis

**En tant que** commerçant,  
**je veux** générer une fiche colis simple,  
**afin de** imprimer ou recopier les informations d'expédition.

### Critères d'acceptation

- La fiche contient le nom du client.
- La fiche contient l'adresse.
- La fiche contient le téléphone.
- La fiche contient le numéro de commande.
- La fiche peut être téléchargée en PDF.

---

## URS-030 — Enregistrer un numéro de suivi

**En tant que** commerçant,  
**je veux** enregistrer le numéro de suivi d'un colis,  
**afin de** retrouver facilement les informations d'expédition.

### Critères d'acceptation

- L'utilisateur peut saisir le transporteur.
- L'utilisateur peut saisir le numéro de suivi.
- Le suivi est visible dans la commande.

---

## URS-031 — Préparer un message WhatsApp de suivi

**En tant que** commerçant,  
**je veux** générer un message de suivi prêt à envoyer,  
**afin de** informer rapidement le client.

### Critères d'acceptation

- L'application génère un message avec le nom du client.
- Le message contient le numéro de suivi.
- L'utilisateur peut copier le message.
- L'utilisateur peut ouvrir WhatsApp avec le message prérempli.
- L'envoi reste manuel par l'utilisateur.

---

# 12. URS — Notes et rappels

## URS-032 — Créer une note libre

**En tant que** commerçant,  
**je veux** créer une note rapidement,  
**afin de** ne plus disperser mes informations dans plusieurs applications.

### Critères d'acceptation

- L'utilisateur peut créer une note texte.
- La note peut être retrouvée plus tard.
- La note affiche sa date de création.

---

## URS-033 — Lier une note à un client

**En tant que** commerçant,  
**je veux** lier une note à un client,  
**afin de** conserver les informations importantes au bon endroit.

### Critères d'acceptation

- Une note peut être attachée à un client.
- La note apparaît sur la fiche client.

---

## URS-034 — Lier une note à une commande

**En tant que** commerçant,  
**je veux** ajouter une note sur une commande,  
**afin de** conserver les détails particuliers de cette vente.

### Critères d'acceptation

- Une note peut être attachée à une commande.
- La note apparaît dans le détail de la commande.

---

## URS-035 — Créer un rappel

**En tant que** commerçant,  
**je veux** créer un rappel,  
**afin de** ne pas oublier une action importante.

### Critères d'acceptation

- L'utilisateur peut saisir un titre.
- L'utilisateur peut choisir une date et une heure (raccourcis : aujourd'hui 18 h, demain 9 h, lundi 9 h, dans une semaine).
- L'utilisateur peut choisir une catégorie : relance client, préparation, paiement, libre.
- Le rappel peut être lié à un client et à une de ses commandes non soldées ; il apparaît alors aussi sur la fiche du client et de la commande.
- Le rappel peut être attribué à un membre de l'équipe ; sans attribution, il est pour toute l'équipe. Le badge et l'accueil de chaque membre ne comptent que ses rappels et ceux de l'équipe.
- Le rappel apparaît sur le dashboard et dans la page Rappels (À faire, À venir, Terminés).
- Le rappel peut être modifié, reporté (dans 1 h, demain 9 h, lundi 9 h, une date au choix) et supprimé.
- Le rappel peut être marqué comme terminé, avec annulation possible depuis la notification.

---

# 13. URS — Zakat commerciale

## URS-036 — Définir une date de zakat

**En tant que** commerçant musulman,  
**je veux** définir ma date annuelle de zakat,  
**afin de** recevoir un rappel au bon moment.

### Critères d'acceptation

- L'utilisateur peut saisir une date annuelle.
- L'application affiche la prochaine échéance.
- Un rappel est généré avant cette date.
- Rappel par e-mail entre 7 jours et la veille du jour J, une seule fois par année, aux admins des boutiques qui ont la zakat : la date et un lien vers la zakat, aucun montant, dans la langue du compte. Activé par défaut, désactivable dans les réglages de la zakat ; l'accueil indique s'il est actif.

---

## URS-037 — Calculer la valeur du stock zakatable

**En tant que** commerçant,  
**je veux** calculer la valeur de mon stock destiné à la vente,  
**afin de** préparer mon calcul de zakat.

### Critères d'acceptation

- L'application récupère les produits actifs en stock.
- L'application calcule une valeur estimée du stock.
- L'utilisateur peut corriger manuellement le montant.

---

## URS-038 — Ajouter les liquidités

**En tant que** commerçant,  
**je veux** saisir l'argent disponible lié à mon activité,  
**afin de** l'inclure dans le calcul de zakat.

### Critères d'acceptation

- L'utilisateur peut saisir un montant.
- Le montant est pris en compte dans le calcul.
- Le montant peut être modifié.

---

## URS-039 — Ajouter les créances clients

**En tant que** commerçant,  
**je veux** ajouter les sommes que mes clients me doivent,  
**afin de** les intégrer au calcul si elles sont récupérables.

### Critères d'acceptation

- L'application peut proposer les commandes non payées.
- L'utilisateur peut confirmer ou corriger le montant.
- Le montant est ajouté au calcul.

---

## URS-040 — Ajouter les dettes court terme

**En tant que** commerçant,  
**je veux** saisir mes dettes commerciales court terme,  
**afin de** les déduire du calcul si applicable.

### Critères d'acceptation

- L'utilisateur peut saisir un montant.
- Le montant est déduit de l'assiette.
- Le montant peut être modifié.

---

## URS-041 — Afficher l'estimation de zakat

**En tant que** commerçant,  
**je veux** voir une estimation claire de ma zakat,  
**afin de** savoir quel montant préparer.

### Critères d'acceptation

- L'application affiche l'assiette zakatable.
- L'application affiche le calcul à 2,5 %.
- L'application indique clairement que le résultat est une estimation.
- L'utilisateur peut exporter le résultat.

---

## URS-105 — Calculer ma zakat personnelle (proposée)

**En tant qu'** administrateur d'une boutique,  
**je veux** une fiche de zakat qui m'est propre et que je peux modifier à tout moment,  
**afin de** calculer ma zakat sur ma part de la boutique, sans voir celle des autres.

### Critères d'acceptation

- Chaque fiche appartient à une personne : un autre administrateur de la même boutique ne la voit pas (404). Module réservé aux administrateurs.
- Un profil personnel conserve le jour J, le calendrier (hégirien ou grégorien), le seuil (or ou argent, prix du gramme et date de saisie) et la part détenue dans la boutique (0 < part ≤ 100 %, 100 % par défaut).
- La part s'applique à la trésorerie, au stock, aux créances et aux dettes de la boutique, pas aux autres biens.
- Sous 100 %, chaque créance saisie à la main et chaque dette se classe « Boutique » ou « Personnelle », choix obligatoire sans valeur par défaut ; une ligne personnelle compte en entier (part de 50 % et dette personnelle de 1 000 € → 1 000 € déduits) et porte la mention « personnelle » dans le justificatif. Une créance liée à une commande est toujours « Boutique ». Une ligne jamais classée vaut « Boutique » à 100 % seulement : si la part baisse, la fiche attend le choix pour chacune (lignes listées, rien de déduit d'ici là).
- « Marquer comme versée » depuis le résultat : date et montant modifiables, retour possible (« Revenir ») ; l'historique affiche « Versée le … », et les deux montants si la fiche a changé depuis. Consigné au journal, sans montant.
- Une seule fiche par personne et par année de hawl, calculée par le serveur ; une deuxième est refusée avec le lien vers la fiche existante.
- La fiche n'est jamais figée : toutes les étapes restent modifiables, même après le jour J. Deux enregistrements concurrents ne s'écrasent pas (conflit signalé).
- Le stock suit le catalogue jusqu'au jour J, puis reste figé sauf demande explicite de mise à jour.
- Le taux est de 2,5 % en année hégirienne et de 2,5775 % en année solaire ; le seuil vaut 85 g d'or ou 595 g d'argent au prix saisi.
- Création, suppression et téléchargement du justificatif sont consignés dans le journal d'audit, sans montant.
- Quand un membre quitte la boutique, son profil et ses fiches sont supprimés.

---

## URS-106 — Faire mes choix d'avis (proposée)

**En tant que** commerçant,  
**je veux** choisir moi-même l'avis retenu quand les écoles divergent,  
**afin que** le calcul suive ma position et non celle de l'application.

### Critères d'acceptation

- Choix proposés : calendrier, seuil (or ou argent), prix retenu pour le stock (vente ou achat), créances sûres (comptées chaque année ou versées à l'encaissement), dettes déduites (toutes, part due dans les 12 mois, aucune).
- Aucun choix n'est pré-rempli ni recommandé ; les options sont présentées dans un ordre fixe.
- Tant qu'un choix manque, le montant n'est pas calculé et l'application indique lequel ; sans prix du gramme, elle indique que le seuil est inconnu.
- Les choix du profil sont copiés dans la fiche à sa création, puis modifiables à tout moment dans la fiche ; ceux de la fiche la plus récente sont repris pour le calcul suivant. Une fiche plus ancienne ne change ni le profil ni les autres fiches.
- Créances versées à l'encaissement : même total qu'en les comptant chaque année (seuil comparé au même net) ; la zakat est séparée en « à verser maintenant », sur les actifs hors créances diminués des dettes, et « à verser à l'encaissement », pour le reste.
- Les créances douteuses ne sont jamais comptées.
- Chaque choix mène à sa fiche « Fondement » (tiroir sur ordinateur, feuille sur mobile) : la règle, les sources avec leur degré d'authenticité, les avis et qui les retient, « Votre choix » sur l'option retenue. Neuf fiches, aussi accessibles depuis l'accueil, les repères des autres biens et le résultat (les huit catégories de bénéficiaires).
- Les fiches résument les sources en style indirect : aucune citation ni texte original ; un hadith à l'authenticité discutée porte toujours son badge.

---

## URS-107 — Déclarer mes autres biens (proposée)

**En tant que** commerçant,  
**je veux** ajouter ce que je possède en dehors de la boutique,  
**afin d'**obtenir une estimation de ma zakat sur l'ensemble de mes biens.

### Critères d'acceptation

- L'utilisateur ajoute des lignes libres : argent personnel, autre commerce (sa part), immobilier, or et argent, biens à revendre, autre.
- Chaque ligne a un libellé, un montant et un interrupteur « Compté » ; seules les lignes comptées entrent dans la base.
- Les autres biens ne sont visibles que par leur auteur.
- Aucun libellé ni aucune catégorie ne fait référence à l'intérêt : une dette étalée s'appelle « paiement échelonné ».

---

## URS-108 — Suivre la zakat de mes créances à l'encaissement (proposée)

**En tant que** commerçant qui verse la zakat de ses créances à l'encaissement,  
**je veux** savoir, créance par créance, ce qui est encaissé et ce qu'il me reste à verser,  
**afin de** ne rien oublier ni verser deux fois.

### Critères d'acceptation

- Après le jour J, le résultat montre l'état de chaque créance différée : pas encore encaissée, choix à faire, reste à verser, versée, rien à verser (fiche sous le seuil), annulée, ignorée.
- Encaissé = montant de la créance − reste dû actuel de la commande, borné entre 0 et le montant ; une commande annulée n'est pas encaissée. Aucune date de paiement n'est affichée pour une commande ; une créance saisie à la main se déclare « Encaissée » avec sa date et son montant.
- Créance sûre : sa part de la zakat à l'encaissement de la fiche, au prorata du montant, devient due au prorata de l'encaissé ; rien sous le seuil ; les parts de plusieurs fiches s'additionnent.
- Créance douteuse encaissée : trois options (toutes les années passées, une seule année, nouvelle année), chacune avec qui la soutient et son montant, aucune cochée d'avance.
- « Marquer comme versée » et « Ignorer » s'écrivent une seule fois, même en cas de clics concurrents ; chaque geste peut être défait. Rien d'autre n'est écrit : tout se calcule à la lecture.
- L'accueil affiche « À verser à l'encaissement » seulement s'il y a quelque chose à faire ; le justificatif montre l'état à la date du document.
- Données propres à la personne et à la boutique ; journal d'audit sans montant.
- Limite : une créance saisie à la main n'est pas reliée d'une fiche à l'autre.

---

# 14. URS — OCR

## URS-042 — Importer une facture fournisseur

**En tant que** commerçant,  
**je veux** prendre en photo une facture fournisseur,  
**afin de** éviter de saisir toutes les informations à la main.

### Critères d'acceptation

- L'utilisateur peut prendre une photo depuis son téléphone.
- L'image est envoyée à l'application.
- L'image est associée à un document de type facture.
- Le traitement OCR peut être lancé.

---

## URS-043 — Extraire le texte d'une facture

**En tant que** commerçant,  
**je veux** que l'application lise le texte d'une facture,  
**afin de** récupérer les informations importantes.

### Critères d'acceptation

- L'OCR extrait le texte brut.
- Le texte extrait est affiché à l'utilisateur.
- L'utilisateur peut corriger le texte si nécessaire.

---

## URS-044 — Structurer les données d'une facture

**En tant que** commerçant,  
**je veux** que l'application identifie les produits, quantités et prix,  
**afin de** préparer une entrée de stock.

### Critères d'acceptation

- L'application propose une liste de produits détectés.
- L'application propose les quantités détectées.
- L'application propose les prix détectés.
- L'utilisateur doit valider avant enregistrement.

---

## URS-045 — Créer une entrée de stock depuis OCR

**En tant que** commerçant,  
**je veux** transformer une facture lue par OCR en entrée de stock,  
**afin de** gagner du temps lors des réassorts.

### Critères d'acceptation

- L'utilisateur peut valider les lignes détectées.
- Les quantités sont ajoutées au stock après validation.
- Des mouvements de stock sont créés.
- Les données OCR restent consultables.

---

## URS-046 — Extraire une adresse client depuis une image

**En tant que** commerçant,  
**je veux** extraire une adresse client depuis une capture ou une photo,  
**afin de** créer une commande plus rapidement.

### Critères d'acceptation

- L'utilisateur peut importer une image contenant une adresse.
- L'application propose un nom, téléphone et adresse.
- L'utilisateur valide ou corrige.
- Les données peuvent être associées à un client ou une commande.

---

## URS-109 — Scanner l'emballage d'un article pour pré-remplir sa fiche (proposée)

**En tant que** commerçant,  
**je veux** photographier l'emballage d'un article à la création de sa fiche,  
**afin de** ne pas recopier à la main son nom, sa marque, sa contenance et son code-barres.

### Critères d'acceptation

- Dans le formulaire de création d'un article (pas d'un service, pas en modification), un bouton « Scanner l'emballage » ouvre l'appareil photo ou la galerie en un seul geste.
- Le système lit le code-barres (EAN-8, EAN-12/UPC-A, EAN-13, EAN-14), le recherche dans une base publique (Open Food Facts), puis lit le texte de l'emballage ; une source moins fiable ne remplace jamais une valeur plus fiable.
- Le texte lu est structuré en marque, désignation, variante, allégations, contenance et code-barres ; rien n'est proposé qui ne soit imprimé sur l'emballage. Le nom proposé réunit marque, désignation, variante et contenance (sans la marque si c'est celle de la boutique) ; la description reprend les allégations, jamais la désignation.
- Après un premier scan, l'utilisateur peut ajouter une photo du dos (code-barres, contenance) : les deux sont relues ensemble, et un champ qui contient encore la valeur détectée est mis à jour.
- La structuration du texte par le fournisseur (« lecture avancée ») est plafonnée par mois et par boutique selon la formule (mois compté dans le fuseau de la boutique) ; la face et le dos d'un même scan comptent pour une seule lecture, et une lecture qui n'aboutit pas n'est pas décomptée. Plafond atteint : le texte est lu par les règles locales, avec le message « Lecture avancée indisponible ce mois-ci » et une proposition de mise à niveau, jamais une erreur bloquante. L'usage du mois apparaît dans Paramètres → Abonnement, seulement si le fournisseur est configuré.
- Si le nom reste incertain, une lecture par un fournisseur de vision externe peut être tentée, seulement s'il est configuré et dans la limite du quota mensuel de la formule ; quota atteint ou fournisseur indisponible : le résultat local est proposé avec un avertissement, jamais une erreur bloquante.
- Seuls les champs encore vides (ou encore égaux à une valeur détectée) sont pré-remplis ; chacun porte un badge « Détecté, à vérifier » retiré dès que l'utilisateur le modifie. Le prix n'est jamais proposé. Une unité de vente n'est proposée que sans ambiguïté.
- Rien n'est enregistré tant que l'utilisateur n'a pas relu et validé le formulaire.
- Ni l'image ni le texte lu ne sont stockés ou journalisés ; seul le code-barres part vers la base publique. Si le scan IA est activé, le texte lu part au fournisseur (sans image, sans conservation demandée) ; l'image de face ne lui est envoyée qu'en secours, si ce second niveau est activé, réduite et sans métadonnées (position GPS). Aucune donnée de la boutique n'est envoyée.
- Chaque scan est consigné dans le journal d'audit (boutique, membre, source utilisée), sans contenu.

---

# 15. URS — Détection d'objets / inventaire visuel

## URS-047 — Prendre une photo d'étagère

**En tant que** commerçant,  
**je veux** prendre une photo d'une étagère,  
**afin de** garder une trace visuelle de mon stock.

### Critères d'acceptation

- L'utilisateur peut prendre une photo.
- L'utilisateur peut nommer l'emplacement.
- La photo est sauvegardée.
- La photo est consultable plus tard.

---

## URS-048 — Associer une étagère à un emplacement

**En tant que** commerçant,  
**je veux** associer une photo à une étagère ou zone de stockage,  
**afin de** organiser mon inventaire.

### Critères d'acceptation

- L'utilisateur peut créer un emplacement.
- L'utilisateur peut lier une photo à cet emplacement.
- Les produits peuvent être rattachés à un emplacement.

---

## URS-049 — Détecter les produits visibles sur une photo

**En tant que** commerçant,  
**je veux** que l'application détecte les produits visibles sur une étagère,  
**afin de** m'aider à faire l'inventaire.

### Critères d'acceptation

- L'application analyse la photo.
- L'application propose une liste de produits détectés.
- L'application affiche un niveau de confiance.
- L'utilisateur doit valider ou corriger.

---

## URS-050 — Compter les articles visibles

**En tant que** commerçant,  
**je veux** que l'application estime le nombre d'articles visibles,  
**afin de** accélérer mon inventaire.

### Critères d'acceptation

- L'application propose une quantité par produit détecté.
- L'utilisateur peut modifier chaque quantité.
- Les quantités ne sont pas appliquées automatiquement.
- Un historique de détection est conservé.

---

## URS-051 — Mettre à jour le stock après validation humaine

**En tant que** commerçant,  
**je veux** valider les quantités détectées avant modification du stock,  
**afin de** éviter les erreurs de l'IA.

### Critères d'acceptation

- L'utilisateur voit les quantités proposées.
- L'utilisateur peut corriger les quantités.
- L'utilisateur valide l'inventaire.
- Le stock est modifié uniquement après validation.

---

# 16. URS — QR code / scan produit

## URS-052 — Générer un QR code produit

**En tant que** commerçant,  
**je veux** générer un QR code pour un produit,  
**afin de** le retrouver rapidement avec mon téléphone.

### Critères d'acceptation

- Chaque produit peut avoir un QR code.
- Le QR code peut être téléchargé ou imprimé.
- Le QR code renvoie vers la fiche produit.

---

## URS-053 — Scanner un QR code produit

**En tant que** commerçant,  
**je veux** scanner un QR code produit,  
**afin de** accéder rapidement à sa fiche.

### Critères d'acceptation

- L'utilisateur peut ouvrir le scanner depuis mobile.
- Le produit est reconnu.
- La fiche produit s'ouvre automatiquement.

---

## URS-054 — Modifier le stock après scan

**En tant que** commerçant,  
**je veux** scanner un produit puis ajouter ou retirer une quantité,  
**afin de** gérer mon stock plus rapidement.

### Critères d'acceptation

- Après scan, l'utilisateur peut choisir "entrée stock".
- Après scan, l'utilisateur peut choisir "sortie stock".
- Un mouvement de stock est créé.
- Le stock est mis à jour.

---

# 17. URS — Automatisations internes

## URS-055 — Rappel d'impayé

**En tant que** commerçant,  
**je veux** être alerté lorsqu'une commande reste impayée,  
**afin de** relancer le client.

### Critères d'acceptation

- Une commande non payée apparaît dans les alertes.
- L'utilisateur peut marquer le paiement comme reçu.
- L'utilisateur peut créer un rappel de relance.
- Un rappel automatique « Relancer {client} » est créé pour chaque commande impayée ou partiellement payée depuis plus de N jours (3 par défaut), une seule fois par commande : supprimé ou terminé, il n'est jamais recréé.
- Le propriétaire et les administrateurs peuvent désactiver ces relances ou changer le délai ; les employés voient le réglage sans pouvoir le modifier.
- Aucun message WhatsApp n'est jamais envoyé automatiquement.

---

## URS-056 — Rappel de commande à préparer

**En tant que** commerçant,  
**je veux** voir les commandes à préparer,  
**afin de** ne pas oublier d'envoyer un colis.

### Critères d'acceptation

- Les commandes à préparer apparaissent sur le dashboard.
- L'utilisateur peut changer leur statut.
- Les commandes préparées disparaissent de cette section.
- Chaque matin (heure de la boutique), un rappel automatique signale les commandes à préparer depuis plus de N jours (2 par défaut), au plus un par jour.
- Le propriétaire et les administrateurs peuvent désactiver ce rappel ou changer le délai.

---

## URS-057 — Résumé quotidien

**En tant que** commerçant,  
**je veux** recevoir ou consulter un résumé de ma journée,  
**afin de** savoir ce qui a été vendu et ce qui reste à faire.

### Critères d'acceptation

- Le résumé est envoyé par e-mail au propriétaire, dans sa langue, une fois par jour à l'heure choisie (8 h par défaut, heure de la boutique).
- Il est désactivé par défaut ; le propriétaire et les administrateurs peuvent l'activer.
- Le résumé affiche les commandes à préparer.
- Le résumé affiche les impayés (nombre et montant dû).
- Le résumé affiche les rappels du jour et ceux en retard.
- Les ventes du jour et les alertes stock restent consultables sur le dashboard (hors e-mail pour l'instant).

---

# 18. URS — Exports

## URS-058 — Exporter les commandes

**En tant que** commerçant,  
**je veux** exporter mes commandes,  
**afin de** les conserver ou les transmettre à mon comptable.

### Critères d'acceptation

- L'utilisateur peut exporter au format CSV.
- L'utilisateur peut filtrer par période.
- L'export contient les informations principales des commandes.
- Un même jeu de données donne trois rendus : CSV, PDF et message WhatsApp ; la période porte sur la date de création et les filtres de la page Commandes (statut, paiement, à encaisser, client, recherche, tri) s'appliquent.
- Les totaux (nombre, total, encaissé, reste dû) excluent les commandes annulées ; celles-ci restent listées avec leur statut si le filtre les inclut.
- Le reste dû d'une commande vaut max(0, total − encaissé) et le total du reste dû est la somme de ces valeurs. Un encaissement supérieur au total est un trop-perçu : colonne « Trop-perçu » dans le CSV ; ligne « Trop-perçu » (somme des excédents) dans le PDF et le message, seulement si elle est positive.
- Le PDF reprend l'en-tête des factures (logo, couleur, boutique) et indique la période, la date de génération, les totaux et « Page n sur N ». Au-delà de 1 000 commandes, le PDF est refusé et le CSV proposé. Sur mobile avec partage de fichiers, le PDF est préparé puis partagé ; ailleurs, il est téléchargé.
- Le message WhatsApp est un texte seul (gras, listes) : 15 commandes au plus, puis « … et N autres, détail dans le PDF ». Aucun envoi automatique : le commerçant ouvre WhatsApp ou copie le texte.
- Les rendus PDF et WhatsApp sont limités à 10 par minute et par utilisateur ; au-delà, un message invite à réessayer.
- Le nombre de commandes est affiché avant l'export. Chaque export est consigné dans le journal d'audit (format, période, filtres, nombre de lignes).
- Réservé à la formule Boutique et au-delà, aux membres qui ont accès aux commandes.

---

## URS-059 — Exporter le stock

**En tant que** commerçant,  
**je veux** exporter mon stock,  
**afin de** avoir une vision complète de mes produits.

### Critères d'acceptation

- L'utilisateur peut exporter la liste des produits.
- L'export contient les quantités.
- L'export contient les prix d'achat et de vente.
- L'export contient la valeur estimée du stock.
- Un même jeu de données donne trois rendus : CSV, PDF et message WhatsApp. Une ligne par format suivi (formats actifs des articles actifs), dans l'ordre et avec la recherche de l'onglet Niveaux.
- Deux périmètres : « Tout le stock » ou « À réapprovisionner » (négatif, rupture, stock faible) ; le filtre d'état de la liste pré-choisit le second. Le message WhatsApp liste toujours ce qui est à réapprovisionner : le choisir impose ce périmètre, repasser au CSV ou au PDF rétablit le précédent.
- La valeur estimée d'un format vaut max(0, quantité) × prix d'achat, arrondie au centime (comme la zakat). Un format sans prix d'achat est exclu de la valeur, et le nombre de ces formats est indiqué. Les totaux donnent le nombre de formats, la valeur estimée, les ruptures, les stocks faibles et les négatifs s'il y en a.
- Le PDF reprend l'en-tête des autres exports et indique la date de l'état du stock ; au-delà de 1 000 formats, il est refusé et le CSV proposé.
- Le message WhatsApp liste les négatifs, puis les ruptures et les stocks faibles, du plus bas au plus haut : 15 formats au plus, puis « … et N autres formats (liste complète en PDF ou CSV) ». Sans rien à réapprovisionner, il le dit, sans totaux. Aucun envoi automatique.
- Les rendus PDF et WhatsApp ont la même limite de débit que les commandes. Le nombre de formats est affiché avant l'export, et chaque export est consigné dans le journal d'audit (`stock_export` : format, périmètre, présence d'une recherche, nombre de lignes).
- Réservé à la formule Boutique et au-delà, aux membres qui ont accès au stock.

---

## URS-060 — Exporter le calcul de zakat

**En tant que** commerçant,  
**je veux** exporter mon calcul de zakat,  
**afin de** conserver une trace annuelle.

### Critères d'acceptation

- L'utilisateur peut générer un PDF.
- Le PDF affiche les valeurs utilisées.
- Le PDF affiche le montant estimé.
- Le PDF mentionne que le calcul est indicatif.
- Le PDF reprend les choix d'avis et la date de dernière modification ; il se télécharge à tout moment (`zakat-{année}.pdf`), depuis le résultat et l'historique.
- Seul l'auteur du calcul peut télécharger le PDF (introuvable pour toute autre personne, même admin de la boutique) ; chaque téléchargement est consigné.
- PDF en français ou en anglais selon la langue du compte (un compte en arabe le reçoit en français en attendant).

---

## URS-104 — Exporter l'activité d'un client (proposée)

**En tant que** commerçant,  
**je veux** exporter l'historique d'un client (commandes, paiements, expéditions, notes),  
**afin de** le conserver, le transmettre à mon comptable ou régler un litige.

### Critères d'acceptation

- Depuis la carte Activité de la fiche client, un bouton « Exporter » ouvre une fenêtre (par le bas sur mobile).
- L'utilisateur choisit le contenu (pré-coché selon le filtre affiché, avec le nombre de lignes de chaque type) et la période : tout l'historique, les 12 derniers mois ou des dates choisies (jours au fuseau de la boutique).
- Le nombre de lignes du fichier est annoncé avant le téléchargement.
- Le fichier est un CSV (UTF-8 avec BOM, séparateur « ; ») : date, type, référence, description, montant, statut, auteur, du plus récent au plus ancien ; en-têtes et séparateur décimal dans la langue de l'interface ; une formule saisie dans une note est neutralisée.
- Mêmes droits que l'activité (module Clients) ; seuls les clients de la boutique sont exportables.
- Chaque export est consigné dans le journal d'audit (format, types, période, nombre de lignes).
- Le format se choisit dans la même fenêtre : CSV (ci-dessus, inchangé ; à 360×640 sa fenêtre défile : comportement existant, non modifié), PDF ou message WhatsApp (sans défilement à 360×640). Le PDF et le message forment le relevé de compte du client : une ligne par commande créée dans la période (date, numéro, statut, paiement, total, encaissé, reste dû), les annulées exclues des totaux, avec le bloc d'identité du client et « Situation au JJ/MM/AAAA » (montants du jour) en en-tête. Ils ne contiennent jamais les notes, réservées au CSV ; la fenêtre l'indique.
- « À encaisser » sur la carte limite aussi le relevé aux commandes à régler. Le message liste toujours les commandes à régler, de la plus récente à la plus ancienne : 15 au plus, puis « … et N autres (liste complète en PDF ou CSV) ». Il s'ouvre dans WhatsApp vers le téléphone du client s'il en a un ; aucun envoi automatique.
- Le PDF est refusé au-delà de 1 000 commandes, et le CSV proposé ; en arabe, il est en français. Les rendus PDF et WhatsApp ont la même limite de débit que les autres exports ; réservés à la formule Boutique et au-delà.

---

# 19. URS — Sécurité et droits

## URS-061 — Séparer les données par boutique

**En tant que** propriétaire de boutique,  
**je veux** que mes données soient séparées des autres utilisateurs,  
**afin de** garantir la confidentialité de mon activité.

### Critères d'acceptation

- Un utilisateur ne peut voir que ses données.
- Les produits sont liés à une boutique.
- Les commandes sont liées à une boutique.
- Les clients sont liés à une boutique.

---

## URS-062 — Historiser les actions importantes

**En tant que** commerçant,  
**je veux** garder une trace des actions sensibles,  
**afin de** comprendre les changements faits dans mon stock ou mes commandes.

### Critères d'acceptation

- Les mouvements de stock sont historisés.
- Les changements de statut de commande sont historisés.
- Les suppressions critiques sont évitées ou remplacées par une désactivation.

---

## URS-063 — Sauvegarde des fichiers

**En tant que** commerçant,  
**je veux** que mes photos et documents soient sauvegardés,  
**afin de** ne pas perdre mes données.

### Critères d'acceptation

- Les photos produits sont stockées.
- Les factures importées sont stockées.
- Les fichiers restent accessibles depuis l'application.

---

## URS-102 — Gérer l'équipe de la boutique

**En tant que** propriétaire de boutique,  
**je veux** créer des comptes pour mes employés et choisir ce que chacun peut faire,  
**afin de** déléguer le travail sans partager mon propre accès.

### Critères d'acceptation

- La gestion d'équipe fait partie de la formule Boutique+.
- Sans Boutique+, l'ajout et la modification d'un membre sont refusés par le serveur.
- Seuls le propriétaire et les administrateurs accèdent à l'écran Équipe.
- L'administrateur crée un employé avec son nom, son e-mail et un mot de passe.
- Un membre est administrateur ou employé ; pour un employé, l'administrateur choisit les modules accessibles. La zakat et les paramètres ne sont jamais délégables.
- Le propriétaire ne peut pas être retiré ; un administrateur ne peut ni modifier ses propres droits ni se retirer lui-même.
- Sans Boutique+, l'écran Équipe affiche la carte « Disponible avec la formule Boutique+ », avec un lien vers l'abonnement, et, en dessous, la liste des membres en lecture seule avec la possibilité de les retirer.
- Si la boutique quitte Boutique+, ses employés et administrateurs (hors propriétaire) ne peuvent plus se connecter ; leurs comptes et leurs droits sont conservés et l'accès revient automatiquement quand la boutique reprend Boutique+.

---

# 20. URS — Abonnement SaaS

## URS-064 — Limiter l'offre gratuite

**En tant que** propriétaire du SaaS,  
**je veux** proposer une offre gratuite limitée,  
**afin de** permettre aux commerçants de tester l'application.

### Critères d'acceptation

- Le nombre de produits peut être limité.
- Le nombre de commandes mensuelles peut être limité.
- Le nombre de clients actifs peut être limité.
- L'utilisateur est informé lorsqu'il atteint une limite.

> Implémentation : formule Découverte (`free`), 30 articles actifs, 15 ventes par mois, 15 clients actifs (migration `subscriptions.0004_rename_plans`, `apps/subscriptions/limits.py`) ; jauges d'usage sur la page Abonnement. La création est bloquée au plafond, sans supprimer de données.

---

## URS-065 — Passer à une offre payante

**En tant que** commerçant,  
**je veux** passer à une offre payante,  
**afin de** débloquer plus de fonctionnalités.

### Critères d'acceptation

- L'utilisateur peut voir les offres disponibles.
- L'utilisateur peut choisir une offre.
- Les limites sont mises à jour après souscription.
- Le paiement passe par Stripe Billing, au mois ou à l'année ; la formule est active dès le paiement.
- La résiliation prend effet en fin de période ; le moyen de paiement et les factures se gèrent depuis le portail client.

---

## URS-100 — Bénéficier d'un essai gratuit de 14 jours sur Boutique

> Formules renommées par la migration `subscriptions.0004_rename_plans` : Boutique+ → Boutique (`boutique`), Gratuit → Découverte (`free`).

**En tant que** nouveau commerçant,
**je veux** essayer gratuitement la formule Boutique pendant 14 jours,
**afin de** découvrir l'ensemble des fonctionnalités avant de m'engager.

### Critères d'acceptation

- À la création d'un compte, une souscription en statut `trialing` sur le plan Boutique est automatiquement activée pour la boutique de l'utilisateur, avec une date de fin fixée à J+14.
- Aucune carte bancaire n'est demandée au moment de l'inscription.
- L'utilisateur peut voir, depuis ses réglages, la date de fin de son essai et la formule en cours.
- À l'expiration des 14 jours, si l'utilisateur n'a pas choisi de formule payante, la souscription bascule automatiquement sur le plan Découverte (`status='active'`, `plan='free'`).
- L'utilisateur reçoit une notification (email + in-app) au moins une fois avant la fin de l'essai.
- Une fois l'essai consommé pour un compte, la création d'une boutique supplémentaire ne déclenche pas un nouvel essai (le trial est lié au compte, pas à la boutique).
- Aucun débit n'est effectué tant que l'utilisateur n'a pas explicitement souscrit à une formule payante.
- Une fonction hors formule affiche une carte de mise à niveau avec un lien vers l'abonnement, jamais une erreur ; le serveur refuse les actions correspondantes.

---

# 20bis. URS — Variantes de produits (v1 — ajout)

## Règle générale

Un produit du catalogue est en fait un **article** (produit physique ou service). Chaque article possède au moins une **variante** qui porte le packaging concret, le prix de vente, le prix d'achat et le stock. Le commerçant pense en « pot de 250 g », « seau de 5 kg », « bouteille de 1 L » : c'est la variante. La quantité en stock compte des formats, pas le contenu cumulé.

---

## URS-089 — Ajouter une variante à un produit

**En tant que** commerçant,
**je veux** déclarer plusieurs conditionnements pour un même produit,
**afin de** vendre le même article en plusieurs formats sans dupliquer la fiche.

### Critères d'acceptation

- Je peux ajouter une variante en saisissant un nom de packaging (ex. « Pot 250 g »), une unité, une quantité de base, un prix de vente et éventuellement un prix d'achat.
- Un produit doit avoir au moins une variante active pour être vendable.
- Les commandes et le stock sont rattachés à une variante précise, pas au produit générique.

---

## URS-090 — Gérer prix et stock par variante

**En tant que** commerçant,
**je veux** que chaque variante porte son propre prix et sa propre quantité en stock,
**afin de** suivre indépendamment la rentabilité et la disponibilité de chaque format.

### Critères d'acceptation

- Le stock se compte en nombre de formats (ex. 50 bouteilles), pas en contenu total.
- Le contenu disponible est déductible (`stock_quantity × base_quantity`) mais affiché à titre indicatif.
- Le seuil d'alerte stock faible est configuré par variante.
- L'historique des mouvements de stock référence la variante, pas le produit.

---

## URS-091 — Désactiver une variante

**En tant que** commerçant,
**je veux** désactiver une variante qui n'est plus vendue,
**afin de** la masquer des sélections tout en gardant son historique.

### Critères d'acceptation

- Une variante désactivée n'apparaît plus dans les listes de sélection (création de commande).
- L'historique des commandes passées reste lisible.
- Tant qu'au moins une variante reste active, le produit reste vendable.

---

## URS-092 — Référencer un produit via son SKU ou code-barres

**En tant que** commerçant,
**je veux** pouvoir attribuer un SKU et/ou un code-barres à chaque variante,
**afin de** la retrouver vite et préparer le scan futur (QR / code-barres).

### Critères d'acceptation

- Les champs SKU et code-barres sont optionnels par variante.
- La recherche produit interroge aussi ces champs.
- L'unicité du SKU au sein d'une boutique est vérifiée si renseigné.

---

## URS-118 — Partager un stock commun entre plusieurs formats (proposée)

> Numéro : URS-111 à URS-117 sont réservées à la facturation (`docs/specs/spec_facturation_devis_pro.md`). Spécification : `docs/specs/spec_stock_commun.md`.

**En tant que** commerçant qui conditionne à la demande (miel, huile, épices en vrac),
**je veux** suivre une seule quantité de contenu (100 kg, 40 L) dans laquelle puisent plusieurs formats,
**afin de** vendre des seaux de 4, 7 ou 23 kg sans devoir dire combien de seaux de chaque taille j'ai.

### Critères d'acceptation

- Le choix se fait article par article : par défaut, chaque format a son propre stock. La question n'apparaît qu'à partir du deuxième format, en une phrase ; un article à un seul format ne change pas.
- Les deux modes peuvent coexister sur un article (seaux sur le stock commun, pots de 250 g comptés à la pièce).
- Chaque vente d'un format qui puise retranche son contenu du stock commun (un seau de 4 kg retranche 4 kg) ; le format est indisponible quand le stock commun est inférieur à son contenu. La vente n'est jamais bloquée, le stock négatif reste toléré.
- Entrées, pertes et inventaire se saisissent sur le stock commun, en unité de contenu ; un format qui puise n'a jamais de mouvement à lui.
- Le stock commun porte le prix d'achat par unité (dernier prix d'entrée), un prix de vente de référence par unité saisi par le commerçant (obligatoire, jamais déduit par Mizan) et le seuil d'alerte. Le prix par unité de chaque format est affiché à titre indicatif.
- Valeur du stock, zakat et exports comptent le stock commun une seule fois, au centime près, avec un seul arrondi.
- L'interface dit « stock commun » partout.

---

## URS-119 — Passer un article existant au stock commun (proposée)

**En tant que** commerçant dont l'article a déjà des formats avec du stock,
**je veux** regrouper le stock de certains formats dans un stock commun,
**afin de** passer au conditionnement à la demande sans ressaisir mon stock ni fausser sa valeur.

### Critères d'acceptation

- L'action « Passer au stock commun » est proposée sur la fiche d'un article de type produit qui a au moins deux formats et pas encore de stock commun, aux membres qui ont les droits du stock (mêmes droits que l'ajustement de stock).
- Je choisis l'unité du stock commun (kg, g, L, mL) et les formats à convertir ; pour chacun, je saisis son contenu, jamais prérempli sauf pour un format vendu au poids ou au volume. Un format d'une autre famille d'unités reste à stock propre, avec une phrase qui l'explique.
- Un aperçu calculé par le serveur montre, par format, le stock, le contenu et la quantité transférée (stock × contenu), puis le stock commun obtenu et les valeurs d'achat et de vente actuelles. Le prix d'achat par unité proposé est la moyenne pondérée des formats, modifiable ; les formats sans prix d'achat sont signalés. Le prix de vente de référence n'est jamais prérempli.
- Tant que des commandes à préparer ou préparées réservent les formats choisis, la conversion est impossible : leurs numéros (5 au plus) et leur nombre sont affichés, avec l'invitation à les expédier ou les annuler.
- Avant de confirmer, je vois les valeurs d'achat et de vente avant et après, calculées comme le serveur au centime près. Si l'une change, je dois cocher « J'ai pris connaissance de l'écart de valeur » ; sans écart, pas de case.
- L'écran dit clairement que l'opération est définitive : elle ne s'annule pas.
- Si le stock a changé entre l'aperçu et la confirmation, rien n'est enregistré : l'écran revient au choix des formats avec les nouveaux chiffres et « Le stock a changé pendant votre saisie : vérifiez les nouveaux chiffres. »
- La conversion est tout ou rien et l'historique des mouvements est conservé : chaque format est remis à zéro (« Transféré au stock commun ») et le stock commun reçoit la somme (« Reçu des formats »). Elle est consignée dans le journal d'audit, sans montant.

---

# 20ter. URS — Vue de stock agrégée (v1 — ajout)

## URS-093 — Consulter un tableau de bord stock

**En tant que** commerçant,
**je veux** une vue unique « Stock » regroupant les compteurs et les derniers mouvements,
**afin de** voir d'un coup d'œil l'état du stock sans naviguer entre les fiches produits.

### Critères d'acceptation

- La page affiche : nombre d'articles actifs, nombre d'articles en stock faible, nombre d'articles en rupture.
- La page affiche la liste des derniers mouvements (entrées, sorties, réservations, pertes, ajustements, libérations) avec date, type, variante et quantité.
- Des actions rapides permettent de saisir une entrée ou une sortie de stock depuis cette page.

---

# 20quater. URS — Facturation client (v1 — ajout)

## Règle générale

À partir d'une commande, le commerçant peut **émettre une facture client définitive**. Une facture est un document à valeur légale : ses montants et son numéro sont **immuables** après émission. Toutes les informations du vendeur et de l'acheteur sont **snapshottées** au moment de l'émission. Seul le statut peut évoluer (payée, annulée). L'application doit respecter les exigences de continuité de numérotation (FR : art. 242 nonies A CGI, EU : Directive TVA).

---

## URS-094 — Émettre une facture depuis une commande

**En tant que** commerçant,
**je veux** générer une facture client à partir d'une commande validée,
**afin de** disposer d'un document légal à remettre à mon client.

### Critères d'acceptation

- Le bouton « Émettre la facture » est disponible sur le détail de la commande quand aucune facture n'existe encore.
- Une commande n'a qu'une seule facture (relation 1-1).
- La facture est créée avec un snapshot complet des informations vendeur (nom, adresse, identifiant fiscal, mentions légales) et acheteur (nom, adresse, email, téléphone) au moment de l'émission.
- Les lignes de la facture sont issues des items de la commande, en HT, libellées avec le nom du produit et celui de la variante.
- Une commande sans items ne peut pas être facturée (refus explicite).

---

## URS-095 — Numéroter les factures de façon continue

**En tant que** commerçant,
**je veux** que mes factures soient numérotées de façon continue et non recyclée,
**afin de** respecter les exigences légales de numérotation.

### Critères d'acceptation

- Le numéro suit le format `fact-DDMMYY-NNNN` (préfixe fixe, date d'émission comme marqueur, compteur sur 4 chiffres minimum).
- Le compteur ne se remet jamais à zéro (ni à l'année, ni au mois).
- Le compteur est indépendant par boutique.
- L'émission concurrente de deux factures ne peut jamais produire deux fois le même numéro (verrou en transaction).
- Une facture annulée garde son numéro (pas de recyclage).

---

## URS-096 — Synchroniser le statut facture avec la commande

**En tant que** commerçant,
**je veux** que le statut de paiement de ma facture suive automatiquement celui de la commande,
**afin de** ne pas avoir à mettre à jour deux fois la même information.

### Critères d'acceptation

- Si la commande passe au statut « payé », la facture passe automatiquement à « payée ».
- Une facture payée le reste si la commande redevient « partielle » par un article ajouté après l'émission : le règlement couvre toujours ce qui a été facturé.
- Si la commande est annulée, la facture passe à « annulée » (sauf si déjà annulée).
- Si un paiement partiel est saisi sur la commande, le montant payé est synchronisé sur la facture (statut interne reste « émise »).
- Une facture déjà annulée n'est jamais réactivée (état terminal).
- Le bouton manuel « Marquer comme payée » n'apparaît que pour les factures sans commande liée (cas où la facture a été créée à part).

---

## URS-097 — Afficher l'état de paiement de façon granulaire

**En tant que** commerçant,
**je veux** voir clairement si la facture est non payée, partiellement payée, payée ou annulée,
**afin de** savoir au premier coup d'œil ce qui reste à encaisser.

### Critères d'acceptation

- La pastille de statut affiche l'un de ces quatre libellés : « Non payée », « Partiel — X €  », « Payée », « Annulée ».
- Le montant payé et le reste à payer sont affichés dans la zone des totaux quand un paiement partiel est enregistré.
- Le PDF reprend cette information de façon cohérente (en-tête + ligne supplémentaire sous le Total TTC).
- Le statut juridique stocké reste à trois valeurs (`issued`, `paid`, `cancelled`) — la 4ᵉ valeur (partiel) est dérivée à l'affichage.

---

## URS-098 — Calculer les totaux avec TVA, remise et frais de port

**En tant que** commerçant,
**je veux** que ma facture montre le détail sous-total HT, remise, frais de port, TVA et total TTC,
**afin de** disposer d'une facture conforme aux usages comptables.

### Critères d'acceptation

- Le sous-total HT correspond à la somme des lignes de la facture.
- La remise et les frais de port saisis sur la commande sont snapshottés sur la facture.
- La base imposable TVA = sous-total HT − remise + frais de port (règle FR/UE).
- Le taux de TVA appliqué est celui de la boutique au moment de l'émission (modifiable au cas par cas).
- Le total TTC = base imposable + TVA.
- Si une remise ou des frais de port sont à 0, les lignes correspondantes n'apparaissent pas dans le PDF ni dans l'UI.

---

## URS-099 — Garantir l'immutabilité d'une facture émise

**En tant que** commerçant,
**je veux** que les informations d'une facture émise ne puissent plus être modifiées,
**afin de** respecter la valeur probante du document.

### Critères d'acceptation

- Les montants, le numéro, les snapshots vendeur et acheteur d'une facture émise sont en lecture seule via l'API.
- Seul le statut peut évoluer (vers « payée » ou « annulée »).
- Annuler une facture ne supprime ni le document ni son numéro : seul un drapeau de statut est posé.
- Le PDF peut être régénéré à l'identique à tout moment, sans dépendance vis-à-vis de la commande ni du client liés.

---

## URS-110 — Créer une facture libre, sans commande (proposée)

**En tant que** commerçant ou prestataire,
**je veux** rédiger une facture sans passer par une commande, en brouillon, puis l'émettre,
**afin de** facturer une prestation, un séjour ou un forfait qui n'est pas une vente du catalogue.

### Critères d'acceptation

- « Nouvelle facture » (liste des factures) ouvre directement l'éditeur ; la facture reste un **brouillon** sans numéro tant qu'elle n'est pas émise, modifiable et supprimable.
- Le brouillon s'enregistre automatiquement pendant la saisie (« Enregistré à HH:MM ») ; si un autre appareil l'a modifié entre-temps, l'enregistrement est refusé et le brouillon est rechargé, sans écraser l'autre saisie.
- Chaque ligne porte une désignation, une description multiligne facultative, une quantité (décimale possible), une unité libre avec suggestions (nuit, heure, jour, semaine, trajet, personne, forfait, pièce) et un prix unitaire HT. Les lignes sont proposées depuis le catalogue et les lignes déjà facturées ; une ligne libre peut être enregistrée comme service du catalogue.
- Le client se choisit ou se crée depuis la facture (particulier ou professionnel, SIREN facultatif) ; il rejoint les clients de la boutique, dans la limite de la formule.
- Remise, frais de port, notes, délai de paiement et nature de l'opération (biens, services, mixte) sont réglables ; les totaux sont calculés par le serveur.
- À l'émission, une vérification signale ce qui manque : bloquant (aucune ligne, total nul, pas de client) ou recommandé pour une boutique en France (identité et adresse du vendeur, SIRET, n° de TVA, SIREN d'un client professionnel, mentions de pénalités). Une recommandation n'empêche pas d'émettre ; le texte ne promet jamais la conformité légale (« figure normalement sur une facture officielle en France »).
- L'émission attribue le numéro suivant de la séquence (`fact-DDMMYY-NNNN`), sans trou ni doublon même en cas de double clic ; elle fige les instantanés vendeur et acheteur et elle est consignée dans le journal d'audit, avec les recommandations ignorées.
- Une facture émise ne se supprime jamais (URS-099) ; une facture libre peut être marquée payée. Elle ne touche jamais au stock.
- Fonctionnalité de la formule Solo et au-delà (clé `invoices`), réservée aux membres qui ont le module Factures.

---

# 21. URS — Messages WhatsApp préparés

## Règle générale

L'application ne doit pas envoyer automatiquement de messages WhatsApp.

Elle doit uniquement :

- préparer un message ;
- permettre à l'utilisateur de le modifier ;
- permettre de le copier ;
- permettre d'ouvrir WhatsApp avec un message prérempli ;
- laisser l'utilisateur envoyer manuellement le message.

---

## URS-066 — Préparer un message WhatsApp

**En tant que** commerçant,  
**je veux** générer un message WhatsApp prêt à envoyer,  
**afin de** gagner du temps sans automatiser l'envoi.

### Critères d'acceptation

- L'application génère un message à partir d'un contexte : commande (modèle de son étape : confirmation, commande prête ou remise selon le mode de retrait, remerciement une fois réglée), relance d'impayé (accueil, fiche client, fiche commande, rappels), produit ou promotion.
- Le message est rendu dans la langue de l'utilisateur (fr, en, ar), avec les montants au format de la boutique et le numéro de commande isolé.
- Le propriétaire et les administrateurs choisissent le ton de la boutique : chaleureux (par défaut) ou professionnel (nom complet du client).
- Ils peuvent personnaliser le texte de chaque modèle (Paramètres › Messages WhatsApp) avec les informations `{client}`, `{commande}`, `{date}`, `{total}`, `{reste}`, `{articles}`, `{boutique}` ; une information inconnue est refusée ; « Rétablir » rend le texte du ton choisi.
- Un aperçu montre le texte sur la dernière commande de la boutique, ou sur un exemple fictif s'il n'y en a pas.
- Les boutons qui préparent un message ne sont proposés qu'aux membres qui ont le module « Messages ».
- L'utilisateur peut modifier le message.
- L'utilisateur peut copier le message.
- L'utilisateur peut ouvrir WhatsApp avec le message prérempli.
- L'envoi final reste manuel : rien n'est jamais envoyé automatiquement.

---

## URS-067 — Marquer un message WhatsApp comme envoyé

**En tant que** commerçant,  
**je veux** marquer un message comme envoyé,  
**afin de** garder une trace de mes relances et communications.

### Critères d'acceptation

- Le message peut être marqué comme envoyé ; ouvrir WhatsApp depuis la fenêtre du message préparé l'enregistre directement comme envoyé.
- La date d'envoi manuel est enregistrée, avec le texte réellement envoyé et le modèle utilisé.
- Le message reste consultable dans l'historique de la commande et de la fiche client.

---

# 22. URS — Publications Telegram

## URS-068 — Connecter un bot Telegram

**En tant que** commerçant,  
**je veux** connecter mon canal ou groupe Telegram,  
**afin de** programmer des publications depuis l'application.

### Critères d'acceptation

- L'utilisateur peut renseigner les informations nécessaires au bot.
- L'application peut vérifier que le bot a accès au canal ou groupe.
- L'utilisateur peut sélectionner une destination Telegram.
- Le bot doit avoir les droits nécessaires pour publier.

---

## URS-069 — Programmer une publication Telegram

**En tant que** commerçant,  
**je veux** programmer une publication Telegram,  
**afin de** communiquer régulièrement avec mes clients.

### Critères d'acceptation

- L'utilisateur peut saisir un message.
- L'utilisateur peut ajouter une image.
- L'utilisateur peut choisir une date ou une fréquence.
- L'application publie automatiquement à l'heure prévue.
- L'historique d'envoi est conservé.
- L'utilisateur peut désactiver la programmation.

---

# 23. URS — Page web publique / mini-site

## Objectif du module

Permettre au commerçant de créer une page publique simple depuis son interface admin, afin de présenter :

- sa boutique ;
- ses produits ;
- ses services ;
- ses tarifs ;
- ses photos ;
- ses liens de contact ;
- son catalogue simple.

La page publique doit être pensée comme une vitrine simple, pas comme un e-commerce complet au départ.

---

## URS-070 — Activer une page publique

**En tant que** commerçant,  
**je veux** activer une page web publique,  
**afin de** présenter ma boutique, mes produits ou mes services.

### Critères d'acceptation

- L'utilisateur peut activer ou désactiver sa page.
- Une URL publique est générée.
- La page est accessible sans connexion.
- La page peut être masquée à tout moment.

---

## URS-071 — Modifier les informations de la page

**En tant que** commerçant,  
**je veux** modifier les informations générales de ma page,  
**afin de** présenter correctement mon activité.

### Critères d'acceptation

- L'utilisateur peut modifier le nom affiché.
- L'utilisateur peut modifier le slogan.
- L'utilisateur peut modifier la description.
- L'utilisateur peut ajouter un logo.
- L'utilisateur peut ajouter une image de couverture.

---

## URS-072 — Personnaliser l'apparence de la page

**En tant que** commerçant,  
**je veux** personnaliser les couleurs et le thème de ma page,  
**afin de** avoir une page adaptée à mon image.

### Critères d'acceptation

- L'utilisateur peut choisir un thème.
- L'utilisateur peut choisir une couleur principale.
- L'utilisateur peut prévisualiser le résultat.
- Les changements sont visibles sur la page publique.

---

## URS-073 — Gérer les sections de la page

**En tant que** commerçant,  
**je veux** activer, désactiver et organiser les sections de ma page,  
**afin de** construire une page simple adaptée à mon activité.

### Critères d'acceptation

- L'utilisateur peut activer ou masquer une section.
- L'utilisateur peut modifier l'ordre des sections.
- L'utilisateur peut modifier les textes des sections.
- La page publique respecte l'ordre choisi.

---

## URS-074 — Afficher des produits sur la page publique

**En tant que** commerçant,  
**je veux** choisir les produits affichés sur ma page,  
**afin de** présenter mon catalogue à mes clients.

### Critères d'acceptation

- L'utilisateur peut sélectionner les produits visibles.
- Chaque produit affiche une photo.
- Chaque produit affiche un nom.
- Chaque produit affiche une description.
- Chaque produit peut afficher un prix.
- Chaque produit peut avoir un bouton de contact.

---

## URS-075 — Afficher des services sur la page publique

**En tant que** commerçant,  
**je veux** ajouter des services à ma page,  
**afin de** présenter une activité qui ne repose pas uniquement sur des produits.

### Critères d'acceptation

- L'utilisateur peut créer un service.
- Le service peut avoir un titre.
- Le service peut avoir une description.
- Le service peut avoir un prix ou une mention "sur devis".
- Le service peut être affiché ou masqué.

---

## URS-076 — Ajouter des boutons de contact

**En tant que** commerçant,  
**je veux** ajouter des boutons de contact sur ma page,  
**afin de** permettre aux clients de me contacter facilement.

### Critères d'acceptation

- L'utilisateur peut ajouter un bouton WhatsApp.
- L'utilisateur peut ajouter un bouton Telegram.
- L'utilisateur peut ajouter un bouton Instagram.
- L'utilisateur peut ajouter un bouton téléphone.
- L'utilisateur peut choisir le bouton principal.

---

## URS-077 — Prévisualiser la page publique

**En tant que** commerçant,  
**je veux** prévisualiser ma page avant de la publier,  
**afin de** vérifier son rendu.

### Critères d'acceptation

- L'utilisateur peut voir un aperçu mobile.
- L'utilisateur peut voir un aperçu desktop simple.
- Les modifications peuvent être sauvegardées en brouillon.
- La page publiée n'est modifiée qu'après validation.

---

## URS-078 — Commander un produit depuis la page

**En tant que** client final,  
**je veux** cliquer sur un produit et contacter le commerçant,  
**afin de** commander facilement.

### Critères d'acceptation

- Le bouton "Commander" ouvre WhatsApp ou un canal de contact choisi.
- Le message contient le nom du produit.
- Le message peut contenir le prix.
- Le commerçant reçoit une demande claire.
- Aucun paiement n'est géré par la page dans la version initiale.

---

# 24. URS — Projets et partenariats halal

## Objectif du module

Créer un espace de mise en relation entre :

- des porteurs de projets ;
- des commerçants cherchant un partenaire ;
- des personnes ayant des fonds, compétences ou ressources ;
- des personnes souhaitant construire un projet commun dans une logique halal.

Ce module ne doit pas être une plateforme de collecte d'argent, de prêt, de rendement garanti ou de conseil en investissement.

La plateforme facilite uniquement la mise en relation.

## Principes

La plateforme ne doit pas :

- collecter de fonds ;
- promettre un rendement ;
- signer de contrat pour les utilisateurs ;
- vendre des parts ;
- organiser de prêt à intérêt ;
- garantir la rentabilité ;
- conseiller juridiquement ou financièrement un utilisateur ;
- se présenter comme une plateforme de financement participatif.

La plateforme peut :

- permettre de présenter un projet ;
- permettre de présenter un besoin ;
- permettre d'indiquer une enveloppe indicative ;
- permettre de chercher un associé ou partenaire ;
- permettre d'échanger ;
- permettre de partager des documents ;
- permettre de signaler un projet douteux ;
- rappeler que les accords doivent se faire directement entre les parties.

---

## URS-079 — Créer une fiche projet

**En tant que** porteur de projet,  
**je veux** présenter mon idée ou mon commerce,  
**afin de** trouver des personnes intéressées pour échanger ou construire un partenariat.

### Critères d'acceptation

- L'utilisateur peut ajouter un titre.
- L'utilisateur peut décrire son projet.
- L'utilisateur peut choisir un secteur.
- L'utilisateur peut indiquer l'état du projet : idée, test, déjà lancé, développement.
- L'utilisateur peut indiquer un besoin : associé, partenaire, apport financier, compétence, mentor.
- L'utilisateur peut publier ou masquer la fiche.

---

## URS-080 — Indiquer le besoin recherché

**En tant que** porteur de projet,  
**je veux** expliquer ce dont j'ai besoin,  
**afin de** attirer les bonnes personnes.

### Critères d'acceptation

- L'utilisateur peut indiquer un montant indicatif si besoin.
- L'utilisateur peut expliquer l'usage prévu de ce montant.
- L'utilisateur peut préciser s'il cherche un associé actif, passif, commercial ou technique.
- L'utilisateur peut préciser qu'il ne souhaite pas de prêt à intérêt.
- Le montant affiché est présenté comme indicatif et non comme une collecte.

---

## URS-081 — Présenter un partenariat halal

**En tant que** porteur de projet,  
**je veux** préciser le type de partenariat envisagé,  
**afin de** respecter une logique sans usure et avec risque partagé.

### Critères d'acceptation

- L'utilisateur peut choisir "partenariat commercial".
- L'utilisateur peut choisir "association".
- L'utilisateur peut choisir "partage bénéfices/risques".
- L'utilisateur peut choisir "apport financier + implication".
- L'utilisateur peut ajouter une explication libre.
- Aucun rendement garanti n'est affiché par la plateforme.

---

## URS-082 — Créer un profil partenaire

**En tant que** personne intéressée,  
**je veux** créer un profil partenaire,  
**afin de** trouver des projets compatibles avec mes moyens et mes valeurs.

### Critères d'acceptation

- L'utilisateur peut indiquer une enveloppe indicative.
- L'utilisateur peut choisir des secteurs d'intérêt.
- L'utilisateur peut indiquer ses compétences.
- L'utilisateur peut préciser s'il veut être actif ou passif.
- L'utilisateur peut préciser sa zone géographique préférée.

---

## URS-083 — Explorer les projets

**En tant que** partenaire potentiel,  
**je veux** consulter les projets publiés,  
**afin de** trouver des opportunités de collaboration.

### Critères d'acceptation

- Les projets publiés sont visibles dans une liste.
- L'utilisateur peut filtrer par secteur.
- L'utilisateur peut filtrer par ville ou pays.
- L'utilisateur peut filtrer par type de besoin.
- L'utilisateur peut ouvrir une fiche projet détaillée.

---

## URS-084 — Manifester son intérêt

**En tant que** partenaire potentiel,  
**je veux** manifester mon intérêt pour un projet,  
**afin de** démarrer une discussion avec le porteur.

### Critères d'acceptation

- L'utilisateur peut cliquer sur "Je souhaite échanger".
- L'utilisateur peut envoyer un message.
- L'utilisateur peut indiquer une enveloppe indicative s'il le souhaite.
- Le porteur de projet reçoit une notification.
- Aucune transaction financière n'est réalisée sur la plateforme.

---

## URS-085 — Gérer les demandes de contact

**En tant que** porteur de projet,  
**je veux** consulter les personnes intéressées,  
**afin de** choisir avec qui discuter.

### Critères d'acceptation

- Le porteur voit les demandes reçues.
- Il peut accepter, refuser ou archiver une demande.
- Il peut répondre à la personne intéressée.
- L'historique des échanges est conservé.

---

## URS-086 — Encadrer clairement la mise en relation

**En tant que** plateforme,  
**je veux** afficher clairement mon rôle limité,  
**afin de** éviter toute confusion avec une plateforme de financement ou de conseil.

### Critères d'acceptation

- Un avertissement est affiché avant publication d'un projet.
- Un avertissement est affiché avant manifestation d'intérêt.
- Le texte précise que la plateforme ne collecte pas d'argent.
- Le texte précise que la plateforme ne promet aucun rendement.
- Le texte précise que les accords se font directement entre utilisateurs.
- Le texte précise que les utilisateurs doivent faire leurs propres vérifications.

---

## URS-087 — Contrôler la visibilité du projet

**En tant que** porteur de projet,  
**je veux** contrôler qui peut voir mon projet,  
**afin de** protéger mes informations sensibles.

### Critères d'acceptation

- Le projet peut être public.
- Le projet peut être privé.
- Le projet peut être visible seulement après validation du porteur.
- Certains documents peuvent être masqués.
- Le porteur peut retirer son projet à tout moment.

---

## URS-088 — Signaler un projet ou un profil

**En tant qu'utilisateur,**  
**je veux** signaler un projet ou un profil suspect,  
**afin de** protéger les autres utilisateurs.

### Critères d'acceptation

- Un bouton "signaler" est disponible.
- L'utilisateur peut choisir une raison.
- L'équipe admin reçoit le signalement.
- Le projet ou profil peut être suspendu temporairement.

---

# 25. Règles métier globales

## Stock

- Une commande à préparer réserve le stock.
- Une commande annulée libère le stock.
- Une commande expédiée confirme la sortie.
- Une correction manuelle doit toujours créer un mouvement de stock.

## Paiement

- Une commande peut être créée même si elle n'est pas payée.
- Une commande non payée doit apparaître dans les rappels.
- Une commande payée doit être historisée.

## Client

- Un client peut avoir plusieurs commandes.
- Un client peut avoir des notes.
- Un client peut être marqué à relancer.

## WhatsApp

- L'application ne doit pas envoyer automatiquement de messages WhatsApp.
- Elle prépare seulement les messages.
- L'utilisateur reste responsable de l'envoi manuel.

## Telegram

- L'application peut publier automatiquement via bot Telegram si le bot a les droits nécessaires.
- L'utilisateur doit pouvoir désactiver une publication programmée.
- Chaque publication doit être historisée.

## Page publique

- La page peut être activée ou désactivée.
- Les produits affichés sont choisis par le commerçant.
- Le stock exact ne doit pas forcément être affiché.
- Il est préférable d'afficher : disponible, stock limité, rupture.

## Zakat

- Le calcul doit être présenté comme une estimation.
- L'utilisateur doit pouvoir corriger les montants.
- Le calcul doit être historisé.

## OCR

- L'OCR propose des données.
- L'utilisateur valide avant enregistrement.
- L'OCR ne doit pas modifier le stock automatiquement sans confirmation.

## Détection visuelle

- L'IA propose un comptage.
- L'utilisateur confirme ou corrige.
- Le stock est modifié uniquement après validation humaine.

## Projets et partenariats halal

- La plateforme facilite uniquement la mise en relation.
- Elle ne collecte pas d'argent.
- Elle ne promet aucun rendement.
- Elle ne signe aucun contrat.
- Elle ne fournit pas de conseil financier ou juridique.
- Les utilisateurs sont responsables de leurs accords éventuels.

---

# 26. Modèle de données recommandé

## Entités principales

```text
User
Shop
Product
ProductImage
StockMovement
Customer
Order
OrderItem
Shipment
Note
Reminder
ZakatCalculation
UploadedDocument
OcrResult
Shelf
ShelfImage
DetectionResult
PreparedMessage
TelegramPublication
PublicPage
PublicPageSection
PublicProductVisibility
PublicService
ContactButton
Project
ProjectFundingLine
ProjectDocument
PartnerProfile
ProjectInterest
ProjectReport
```

---

## PreparedMessage

```text
id
shop_id
type
context_type
context_id
channel
recipient_name
recipient_phone
message
status
created_at
sent_manually_at
```

---

## TelegramPublication

```text
id
shop_id
destination_type
destination_id
message
media_url
scheduled_at
frequency
status
last_run_at
created_at
```

---

## PublicPage

```text
id
shop_id
slug
is_active
title
subtitle
description
logo_url
cover_image_url
theme_id
primary_color
secondary_color
created_at
updated_at
```

---

## PublicPageSection

```text
id
page_id
type
title
content
position
is_visible
settings_json
created_at
updated_at
```

---

## PublicProductVisibility

```text
id
page_id
product_id
is_visible
custom_title
custom_description
custom_price
badge
position
created_at
updated_at
```

---

## PublicService

```text
id
page_id
title
description
price_label
image_url
is_visible
position
created_at
updated_at
```

---

## ContactButton

```text
id
page_id
type
label
url
phone_number
message_template
is_primary
position
created_at
updated_at
```

---

## Project

```text
id
shop_id
owner_id
title
slug
sector
city
country
description
project_stage
need_type
indicative_amount
currency
funding_use_description
partnership_type
status
visibility
created_at
updated_at
```

---

## ProjectFundingLine

```text
id
project_id
label
amount
description
```

---

## ProjectDocument

```text
id
project_id
file_url
title
visibility
created_at
```

---

## PartnerProfile

```text
id
user_id
budget_min
budget_max
currency
preferred_sectors
preferred_countries
skills
involvement_type
description
created_at
updated_at
```

---

## ProjectInterest

```text
id
project_id
partner_profile_id
message
indicative_amount
status
created_at
updated_at
```

---

## ProjectReport

```text
id
project_id
reporter_id
reason
description
status
created_at
```

---

# 27. Roadmap recommandée

## V1 — Gestion interne

Objectif : résoudre le désordre quotidien du commerçant.

Fonctionnalités :

- Authentification
- Boutique
- Produits
- Photos produit
- Stock
- Clients
- Commandes
- Notes
- Rappels
- Zakat simple
- Sécurité de base
- Formats d'articles (variantes), références et codes-barres, stock commun entre formats
- Vue de stock agrégée
- Facturation client
- Modification d'une commande, suppression d'un article
- Équipe de la boutique

URS concernées :

```text
URS-001 à URS-041
URS-061 à URS-063
URS-089 à URS-099
URS-101 à URS-103
URS-105 à URS-108 (proposées)
URS-110 (proposée)
URS-118 et URS-119 (proposées)
```

---

## Transversal — Abonnement SaaS

Objectif : faire vivre les formules (Découverte, Solo, Boutique, Commerce+ ; ex-gratuite, Pro, Boutique+, migration `subscriptions.0004_rename_plans`) dès la V1, sans attendre une version donnée.

Fonctionnalités :

- Limites de l'offre gratuite
- Passage à une offre payante
- Essai gratuit de 14 jours sur Boutique (ex-Boutique+)

URS concernées :

```text
URS-064 à URS-065
URS-100
```

---

## V2 — Communication simple

Objectif : aider le commerçant à communiquer sans automatiser WhatsApp.

Fonctionnalités :

- Messages WhatsApp préparés
- Copier / ouvrir WhatsApp
- Historique des messages manuels
- Publication Telegram programmée
- Historique Telegram
- Rappels automatiques : impayés, commandes à préparer, résumé quotidien

URS concernées :

```text
URS-055 à URS-057
URS-066 à URS-069
```

---

## V3 — Page web publique

Objectif : permettre au commerçant d'avoir une vitrine simple.

Fonctionnalités :

- Activation page publique
- Thèmes simples
- Header
- Description boutique
- Produits visibles
- Services visibles
- Boutons WhatsApp / Telegram / Instagram
- Prévisualisation mobile

URS concernées :

```text
URS-070 à URS-078
```

---

## V4 — Catalogue avancé et exports

Objectif : améliorer la visibilité et l'exploitation des données.

Fonctionnalités :

- Filtres produits publics
- Badges promo / nouveauté / rupture
- Demande de commande depuis la page
- Formulaire de contact
- Statistiques de vues
- Exports commandes / stock / zakat, activité d'un client

URS concernées :

```text
URS-058 à URS-060, URS-104 (proposée)
```

---

## V5 — Projets et partenariats halal

Objectif : créer un espace de mise en relation pour construire des projets communs sans usure.

Fonctionnalités :

- Fiches projets
- Profils partenaires
- Besoins indicatifs
- Type de partenariat
- Manifestation d'intérêt
- Messagerie ou demande de contact
- Documents projet
- Signalement
- Avertissement clair sur le rôle limité de la plateforme

URS concernées :

```text
URS-079 à URS-088
```

---

## V6 — IA, OCR et inventaire assisté

Objectif : accélérer la saisie et aider à l'inventaire.

Fonctionnalités :

- OCR facture fournisseur
- OCR adresse client
- QR code / scan produit
- Reconnaissance produit
- Détection visuelle du stock
- Comptage assisté avec validation humaine

URS concernées :

```text
URS-042 à URS-054
URS-109 (proposée)
```

---

# 28. MVP recommandé

Pour lancer rapidement une première version, le MVP doit se concentrer sur :

```text
- créer un compte
- créer une boutique
- ajouter des produits avec photo
- suivre le stock
- ajouter des clients
- créer des commandes
- suivre les paiements
- créer des notes et rappels
- calculer une zakat indicative
```

Il ne faut pas commencer par l'IA, la détection visuelle ou la mise en relation.

Le cœur du produit doit d'abord résoudre le problème principal :

> aider le commerçant à arrêter de gérer son activité dans WhatsApp, Notes et papier.

---

# 29. Formulation courte du produit

L'application est un SaaS mobile-first pour petits commerçants. Elle permet de gérer les produits, le stock, les clients, les commandes, les colis, les notes, les rappels et la zakat depuis un téléphone.

Elle permet aussi de préparer des messages WhatsApp sans les envoyer automatiquement, de programmer des publications Telegram, de créer une page web publique pour présenter ses produits ou services, et plus tard de proposer un espace de mise en relation halal entre porteurs de projets et partenaires potentiels.

La plateforme ne collecte pas d'argent pour les projets, ne promet aucun rendement, ne signe aucun contrat et ne fait que faciliter la mise en relation.

---

# 30. Principes UX

- Mobile-first.
- Interface très simple.
- Peu de texte.
- Gros boutons.
- Actions rapides.
- Formulaires courts.
- Possibilité de corriger facilement.
- Photos et visuels importants.
- Toujours demander validation humaine pour les actions IA.
- Ne jamais automatiser WhatsApp.
- Ne jamais modifier un stock automatiquement depuis l'IA sans validation.

---

# 31. Contraintes importantes

## RGPD

L'application doit collecter uniquement les données nécessaires :

- données commerçant ;
- données client utiles à la commande ;
- données de livraison ;
- historique de commandes ;
- documents importés volontairement.

Elle doit prévoir :

- suppression ou anonymisation ;
- export des données ;
- séparation stricte des données par boutique ;
- consentement si utilisation marketing ;
- protection des documents sensibles.

## Sécurité

- Mots de passe hashés.
- Connexions sécurisées.
- Contrôle d'accès par boutique.
- Journalisation des actions sensibles.
- Stockage sécurisé des images et documents.
- Sauvegardes régulières.

## IA

- L'IA propose, l'utilisateur valide.
- Les résultats OCR ou détection doivent avoir un niveau de confiance si possible.
- Les erreurs doivent pouvoir être corrigées.
- Les décisions critiques ne doivent pas être automatiques.

---

# 32. Synthèse finale

Le projet peut évoluer en plusieurs couches :

```text
1. Gestion quotidienne du commerce
2. Communication assistée
3. Présence web publique
4. Mise en relation halal
5. IA et automatisation avancée
```

La priorité est de livrer rapidement une application utile, simple et mobile, avant d'ajouter les services plus avancés.

Le meilleur point de départ reste :

> produits + stock + clients + commandes + notes + rappels + zakat.
