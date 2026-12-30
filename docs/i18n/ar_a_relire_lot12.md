# Arabe à relire : lot 12 (données personnelles)

Textes arabes des lots 12e, 12c-1, 12c-2, 12c-4 et 12c-5, pas encore relus par un
arabophone. État au 30 décembre 2026 : 186 textes.

**Comment répondre** : donner le numéro de la ligne et le texte corrigé. Une ligne
sans remarque est considérée comme bonne. La dernière colonne sert seulement à
reporter la correction dans `apps/frontend/messages/ar.json` (12c-1-01 : aussi
dans `apps/backend/apps/exports/texts.py`, clé `erased_customer`).

**Comment lire les textes**

- Ne pas traduire ce qui est entre accolades (`{name}`, `{date}`, `{size}`) : l'application y met un nom, une date ou une taille. Leur place dans la phrase peut changer.
- `#` est remplacé par un nombre. Les textes qui en dépendent ont une forme par nombre (**1**, **2**, **3 à 10**…), à vérifier chacune.
- Le français est le texte affiché dans l'application, pas une traduction mot à mot de l'arabe.

**Pour voir les écrans** : passer l'application en arabe. Les demandes de
suppression (12c-4 et 12c-5) ne s'ouvrent que si `SHOP_DELETION_ENABLED` est actif ;
sinon, leurs cartes affichent seulement les textes 12c-4-13 et 12c-5-08. Les e-mails de ces lots n'existent
qu'en français et en anglais : rien à relire.

## Points à trancher en premier

Doutes relevés en préparant la liste, sans avis d'arabophone à ce jour.

- **Tutoiement ou pluriel de politesse** : la zakat (12e) et la confirmation de l'écran Équipe s'adressent à une seule personne (« موافقتك »), comme le reste du module zakat. Les lots 12c utilisent le pluriel (« متجركم »). Faut-il unifier ? L'écart se voit sur l'écran « Accès suspendu » : le texte existant est au singulier (« وصولك »), la carte ajoutée juste dessous au pluriel (12c-5-01 et suivants).
- **12c-1-22** : « واحد آخر » est au masculin, mais la ligne sert aussi pour des factures (« فاتورة », féminin).
- **12e-26** et **12e-21** : « البيانات » doit désigner les justificatifs de zakat (« بيان » ailleurs dans l'application), mais peut se lire « les données ».
- **12e-26** : « حسابه » désigne ici le calcul de zakat ; ne se confond-il pas avec le compte de l'utilisateur ?
- **« Programmé »** se dit de trois façons : « مجدوَل » (12c-4-36, 12c-5-31), « مقرر » (12c-4-10, 12c-5-10) et, dans l'abonnement (lot 5), « مُبرمج ». Laquelle garder ?
- **12c-4-48** et **12c-5-14** : « إلغاء الحذف » annule la suppression. Est-ce clair, sachant que « إلغاء » sert aussi à résilier l'abonnement (12c-4-14) ?
- **Effacer ou supprimer** : « محو » pour un client et pour la zakat, « حذف » pour une boutique ou un compte (et pour la zakat supprimée avec lui, 12c-5-21). L'écart est voulu en français ; est-il naturel en arabe ? Les deux verbes se mêlent dans 12e-15 (« سيُحذف », alors que le bouton dit « محو »).
- **12c-4-22** : le propriétaire renonce à un temps payé, sans remboursement. « أتنازل » doit être sans équivoque, car cet accord est enregistré.

## Lot 12e : accord pour la zakat

### Zakat, écran d'accord (menu Zakat, première visite)

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12e-01 | موافقتك قبل البدء | Votre accord avant de commencer | Titre de l'écran | `zakat.consent.title` |
| 12e-02 | الزكاة تتعلّق بممارستك الدينية، والقانون يعدّها من البيانات الحسّاسة. لا يسجّلها ميزان إلا بموافقتك. | La zakat touche à votre pratique religieuse : la loi en fait une donnée sensible. Mizan ne l'enregistre qu'avec votre accord. | Introduction | `zakat.consent.lead` |
| 12e-03 | ما يسجّله ميزان: يوم حسابك، واختياراتك في الآراء، وحساباتك، ومدفوعاتك، والبنود الشخصية التي تضيفها. | Ce que Mizan enregistre : votre jour J, vos choix d'avis, vos calculs, vos versements et les lignes personnelles que vous ajoutez. | Liste, 1er point | `zakat.consent.what` |
| 12e-04 | لا يرى هذه البيانات أحد غيرك: أعضاء المتجر الآخرون، أيًّا كان دورهم، لا يطّلعون عليها. | Ces données ne sont visibles que par vous : les autres membres de la boutique, quel que soit leur rôle, n'y ont pas accès. | Liste, 2e point | `zakat.consent.who` |
| 12e-05 | تُستعمل لحساباتك فقط، ولرسالة تنبيه بالبريد الإلكتروني قبل يوم حسابك إن فعّلتها. | Elles servent uniquement à vos calculs et, si vous l'activez, à un rappel par e-mail avant votre jour J. | Liste, 3e point | `zakat.consent.use` |
| 12e-06 | يمكنك سحب موافقتك في أي وقت من إعدادات الزكاة، فيُمحى كل شيء. | Vous pouvez retirer votre accord à tout moment dans les réglages de la zakat : tout est alors effacé. | Liste, 4e point | `zakat.consent.withdraw_hint` |
| 12e-07 | أوافق على أن يسجّل ميزان هذه البيانات لحساب زكاتي. | J'accepte que Mizan enregistre ces données pour calculer ma zakat. | Case à cocher | `zakat.consent.accept` |
| 12e-08 | متابعة | Continuer | Bouton | `zakat.consent.submit` |
| 12e-09 | لمعرفة المزيد، اطّلع على سياسة الخصوصية (بالفرنسية). | Pour en savoir plus, consultez notre politique de confidentialité. | Sous le bouton, avec le lien vers la politique | `zakat.consent.policy` |
| 12e-10 | تعذّر تسجيل موافقتك. تحقّق من اتصالك ثم أعد المحاولة. | Votre accord n'a pas pu être enregistré. Vérifiez votre connexion puis réessayez. | Message si l'enregistrement échoue | `zakat.consent.error` |
| 12e-11 | توجد بيانات زكاة سابقة | Des données zakat existent déjà | Compte ayant utilisé la zakat avant l'accord : titre de l'encart | `zakat.consent.pending_title` |
| 12e-12 | بدأت استعمال الزكاة قبل أن يطلب ميزان موافقتك. وافق لتستعيد حساباتك، أو امحُ هذه البيانات. | Vous avez commencé à utiliser la zakat avant que Mizan demande votre accord. Donnez-le pour retrouver vos calculs, ou effacez ces données. | Même encart, texte | `zakat.consent.pending_body` |
| 12e-13 | محو بيانات الزكاة | Effacer mes données zakat | Même encart, bouton ; puis bouton de la confirmation | `zakat.consent.erase` |
| 12e-14 | محو بيانات الزكاة؟ | Effacer vos données zakat ? | Confirmation d'effacement, titre | `zakat.consent.erase_title` |
| 12e-15 | سيُحذف يوم حسابك واختياراتك وحساباتك نهائيًا. | Votre jour J, vos choix et vos calculs seront supprimés définitivement. | Confirmation d'effacement, texte | `zakat.consent.erase_body` |
| 12e-16 | مُحيت بيانات الزكاة. | Vos données zakat ont été effacées. | Message après l'effacement | `zakat.consent.erase_done` |

### Zakat, réglages (Zakat › Réglages, carte « Votre accord »)

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12e-17 | موافقتك | Votre accord | Titre de la carte | `zakat.settings.consent_title` |
| 12e-18 | وافقت في {date}. سحبها يمحو كل بيانات الزكاة. | Accord donné le {date}. Le retirer efface toutes vos données zakat. | Texte de la carte | `zakat.settings.consent_since` |
| 12e-19 | سحب موافقتي | Retirer mon accord | Bouton de la carte | `zakat.settings.withdraw` |
| 12e-20 | سحب موافقتك؟ | Retirer votre accord ? | Confirmation, titre | `zakat.settings.withdraw_title` |
| 12e-21 | **0** : سيُمحى يوم حسابك واختياراتك نهائيًا.<br>**1** : سيُمحى يوم حسابك واختياراتك وحسابك نهائيًا. نزّل بيانه أولًا إن أردت الاحتفاظ به.<br>**2** : سيُمحى يوم حسابك واختياراتك وحساباك نهائيًا. نزّل بيانَيهما أولًا إن أردت الاحتفاظ بهما.<br>**3 à 10** : سيُمحى يوم حسابك واختياراتك و# حسابات نهائيًا. نزّل أولًا البيانات التي تريد الاحتفاظ بها.<br>**11 à 99** : سيُمحى يوم حسابك واختياراتك و# حسابًا نهائيًا. نزّل أولًا البيانات التي تريد الاحتفاظ بها.<br>**autres** : سيُمحى يوم حسابك واختياراتك و# حساب نهائيًا. نزّل أولًا البيانات التي تريد الاحتفاظ بها. | **0** : Votre jour J et vos choix seront effacés définitivement.<br>**1** : Votre jour J, vos choix et votre calcul seront effacés définitivement. Téléchargez d'abord son justificatif si vous voulez le garder.<br>**plusieurs** : Votre jour J, vos choix et vos # calculs seront effacés définitivement. Téléchargez d'abord les justificatifs que vous voulez garder. | Confirmation, texte, selon le nombre de calculs | `zakat.settings.withdraw_body` |
| 12e-22 | سحب ومحو | Retirer et effacer | Confirmation, bouton | `zakat.settings.withdraw_confirm` |
| 12e-23 | سُحبت موافقتك ومُحيت بيانات الزكاة. | Accord retiré : vos données zakat ont été effacées. | Message après le retrait | `zakat.settings.withdraw_done` |
| 12e-24 | لم يتمّ المحو. تحقّق من اتصالك ثم أعد المحاولة. | L'effacement n'a pas abouti. Vérifiez votre connexion puis réessayez. | Message si l'effacement échoue | `zakat.settings.withdraw_error` |

### Équipe (Paramètres › Équipe, passer un administrateur en employé)

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12e-25 | هل تريد جعل {name} موظفًا؟ | Passer {name} en employé ? | Confirmation, titre | `team.demote.title` |
| 12e-26 | إن كان {name} يستعمل الزكاة، فسيُمحى نهائيًا يوم حسابه واختياراته وحساباته ومدفوعاته في هذا المتجر، لأن الموظف لا يصل إلى الزكاة. اقترح عليه أولًا أن ينزّل البيانات التي يريد الاحتفاظ بها. | Si {name} utilise la zakat, ses données de zakat dans cette boutique (jour J, choix, calculs, versements) seront effacées définitivement : un employé n'y a pas accès. Proposez-lui de télécharger d'abord ses justificatifs. | Confirmation, texte | `team.demote.body` |
| 12e-27 | جعله موظفًا | Passer en employé | Confirmation, bouton | `team.demote.confirm` |

## Lot 12c-1 : effacer un client

### Client effacé, partout où son nom apparaissait

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-1-01 | عميل محذوف | Client supprimé | À la place du nom : commandes, accueil, recherche, devis, factures, zakat. Aussi dans les fichiers exportés en arabe | `customers.erased_name` |

### Fiche d'un client, menu « ⋯ » › Effacer le client

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-1-02 | محو بيانات العميل | Effacer le client | Entrée du menu « ⋯ » | `customers.detail.erase.action` |
| 12c-1-03 | محو بيانات {name}؟ | Effacer {name} ? | Fenêtre, titre | `customers.detail.erase.title` |
| 12c-1-04 | المحو نهائي ولا يمكن التراجع عنه. لإخفاء هذا العميل دون فقدان أي شيء، يمكنكم تعطيله. | L'effacement est définitif : aucun retour en arrière n'est possible. Pour masquer ce client sans rien perdre, désactivez-le. | Fenêtre, sous le titre | `customers.detail.erase.description` |
| 12c-1-05 | جارٍ تحميل الملخص… | Chargement du résumé… | Fenêtre, pendant le chargement | `customers.detail.erase.loading` |
| 12c-1-06 | تعذّر تحميل الملخص. أغلقوا هذه النافذة ثم أعيدوا المحاولة. | Le résumé n'a pas pu être chargé. Fermez cette fenêtre, puis réessayez. | Fenêtre, si le résumé ne se charge pas | `customers.detail.erase.load_error` |
| 12c-1-07 | ما سيُحذف | Ce qui disparaît | Résumé, titre de la 1re liste | `customers.detail.erase.removed_title` |
| 12c-1-08 | اسمه وبيانات الاتصال به والملاحظة المسجلة في بطاقته | Son nom, ses coordonnées et la note de sa fiche | 1re liste, toujours affiché | `customers.detail.erase.removed_identity` |
| 12c-1-09 | **1** : ملاحظة واحدة<br>**2** : ملاحظتان<br>**3 à 10** : # ملاحظات<br>**autres** : # ملاحظة | **1** : # note<br>**plusieurs** : # notes | 1re liste, si le client a des notes | `customers.detail.erase.counts.notes` |
| 12c-1-10 | **1** : تذكير واحد<br>**2** : تذكيران<br>**3 à 10** : # تذكيرات<br>**autres** : # تذكيرًا | **1** : # rappel<br>**plusieurs** : # rappels | 1re liste, s'il a des rappels | `customers.detail.erase.counts.reminders` |
| 12c-1-11 | **1** : رسالة معدّة واحدة<br>**2** : رسالتان معدّتان<br>**3 à 10** : # رسائل معدّة<br>**autres** : # رسالة معدّة | **1** : # message préparé<br>**plusieurs** : # messages préparés | 1re liste, s'il a des messages préparés | `customers.detail.erase.counts.prepared_messages` |
| 12c-1-12 | **1** : رسالة إلكترونية واحدة من سجل الإرسال<br>**2** : رسالتان إلكترونيتان من سجل الإرسال<br>**3 à 10** : # رسائل إلكترونية من سجل الإرسال<br>**autres** : # رسالة إلكترونية من سجل الإرسال | **1** : # e-mail de l'historique d'envoi<br>**plusieurs** : # e-mails de l'historique d'envoi | 1re liste, si des documents lui ont été envoyés | `customers.detail.erase.counts.document_emails` |
| 12c-1-13 | **1** : مسودة فاتورة واحدة<br>**2** : مسودتا فاتورة<br>**3 à 10** : # مسودات فواتير<br>**autres** : # مسودة فاتورة | **1** : # brouillon de facture<br>**plusieurs** : # brouillons de facture | 1re liste, s'il a des brouillons | `customers.detail.erase.counts.draft_invoices` |
| 12c-1-14 | **1** : رابط مشاركة واحد لن يعمل بعد ذلك<br>**2** : رابطا مشاركة لن يعملا بعد ذلك<br>**3 à 10** : # روابط مشاركة لن تعمل بعد ذلك<br>**autres** : # رابط مشاركة لن يعمل بعد ذلك | **1** : # lien de partage, qui ne s'ouvrira plus<br>**plusieurs** : # liens de partage, qui ne s'ouvriront plus | 1re liste, si des documents sont partagés par lien | `customers.detail.erase.counts.share_links_revoked` |
| 12c-1-15 | **1** : اسمه في عرض سعر واحد غير مفوتر<br>**2** : اسمه في عرضي سعر غير مفوترين<br>**3 à 10** : اسمه في # عروض أسعار غير مفوترة<br>**autres** : اسمه في # عرض سعر غير مفوتر | **1** : Son nom sur # devis non facturé<br>**plusieurs** : Son nom sur # devis non facturés | 1re liste, s'il a des devis non facturés | `customers.detail.erase.counts.quotes_anonymized` |
| 12c-1-16 | ما سيُحتفظ به | Ce qui est conservé | Résumé, titre de la 2e liste | `customers.detail.erase.kept_title` |
| 12c-1-17 | طلباته، تحت اسم «عميل محذوف» | Ses commandes, au nom de « Client supprimé » | 2e liste | `customers.detail.erase.kept_orders` |
| 12c-1-18 | فواتيره وإشعاراته الدائنة الصادرة، مع اسمه: القانون يلزمكم بالاحتفاظ بها | Ses factures et avoirs émis, avec son nom : la loi vous impose de les garder | 2e liste | `customers.detail.erase.kept_invoices` |
| 12c-1-19 | لا تزال هناك مبالغ مستحقة | Il reste des montants à encaisser | Encadré, si le client doit de l'argent : titre | `customers.detail.erase.unpaid_title` |
| 12c-1-20 | **1** : الفاتورة<br>**autres** : الفواتير | **1** : Facture<br>**plusieurs** : Factures | Encadré, avant les numéros de factures | `customers.detail.erase.unpaid_invoices` |
| 12c-1-21 | **1** : الطلب<br>**autres** : الطلبات | **1** : Commande<br>**plusieurs** : Commandes | Encadré, avant les numéros de commandes | `customers.detail.erase.unpaid_orders` |
| 12c-1-22 | **1** : واحد آخر<br>**2** : اثنان آخران<br>**3 à 10** : # أخرى<br>**autres** : # أخرى | **1** : # autre<br>**plusieurs** : # autres | Encadré, à la fin d'une longue liste de factures **ou** de commandes | `customers.detail.erase.unpaid_others` |
| 12c-1-23 | تبقى مستحقة، لكن لن تتوفر لديكم بيانات الاتصال به لتذكيره. | Ils restent dus, mais vous n'aurez plus ses coordonnées pour le relancer. | Encadré, dernière phrase | `customers.detail.erase.unpaid_hint` |
| 12c-1-24 | كلمة المرور الخاصة بكم | Votre mot de passe | Champ de la fenêtre | `customers.detail.erase.password` |
| 12c-1-25 | أدخلوا كلمة المرور. | Saisissez votre mot de passe. | Sous le champ, s'il est vide | `customers.detail.erase.password_required` |
| 12c-1-26 | كلمة المرور غير صحيحة. | Mot de passe incorrect. | Sous le champ, après un refus | `customers.detail.erase.password_wrong` |
| 12c-1-27 | محاولات كثيرة جدًا، أعيدوا المحاولة بعد بضع دقائق. | Trop de tentatives, réessayez dans quelques minutes. | Fenêtre, après trop d'essais | `customers.detail.erase.too_many_attempts` |
| 12c-1-28 | تعذّر محو بيانات العميل. أعيدوا المحاولة. | Le client n'a pas pu être effacé. Réessayez. | Fenêtre, si l'effacement échoue | `customers.detail.erase.failed` |
| 12c-1-29 | إلغاء | Annuler | Bouton | `customers.detail.erase.cancel` |
| 12c-1-30 | محو نهائي | Effacer définitivement | Bouton rouge | `customers.detail.erase.submit` |
| 12c-1-31 | جارٍ المحو… | Effacement… | Bouton rouge, pendant l'effacement | `customers.detail.erase.submitting` |
| 12c-1-32 | تم محو بيانات العميل | Client effacé | Message après l'effacement | `customers.detail.erase.done` |

## Lot 12c-2 : télécharger mes données

### Paramètres

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-2-01 | تنزيل نسخة من بياناتكم | Télécharger une copie de vos données | Sur téléphone, liste des réglages, sous « Données et confidentialité » | `settings.management.data_subtitle` |
| 12c-2-02 | هذه الصفحة مخصصة لمالك المتجر. | Cette page est réservée au propriétaire de la boutique. | Page Données et confidentialité, ouverte par un membre non propriétaire | `settings.data.owner_only` |

### Paramètres › Données et confidentialité, carte « Télécharger mes données »

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-2-03 | تنزيل بياناتي | Télécharger mes données | Titre de la carte | `settings.data.export.title` |
| 12c-2-04 | احصلوا على أرشيف يضم جميع بيانات متجركم: المنتجات والعملاء والطلبات والفواتير والصور والمستندات. | Recevez une archive de toutes les données de votre boutique : articles, clients, commandes, factures, photos et documents. | Texte de la carte | `settings.data.export.description` |
| 12c-2-05 | يحتوي الأرشيف على بيانات شخصية، منها بيانات عملائكم وزكاتكم: احفظوه في مكان آمن. | Elle contient des données personnelles, dont celles de vos clients et votre zakat : gardez-la en lieu sûr. | Texte de la carte, en gris | `settings.data.export.content_note` |
| 12c-2-06 | تعذّر تحميل حالة التصدير. أعيدوا تحميل الصفحة. | L'état de votre export n'a pas pu être chargé. Rechargez la page. | Carte, si le chargement échoue | `settings.data.export.load_failed` |
| 12c-2-07 | إعداد الأرشيف | Préparer mon archive | Bouton, première demande | `settings.data.export.request` |
| 12c-2-08 | إعداد أرشيف جديد | Préparer une nouvelle archive | Bouton, demandes suivantes | `settings.data.export.request_again` |
| 12c-2-09 | تنزيل الأرشيف | Télécharger l'archive | Bouton, archive prête | `settings.data.export.download` |
| 12c-2-10 | جارٍ الفتح… | Ouverture… | Même bouton, pendant l'ouverture | `settings.data.export.downloading` |
| 12c-2-11 | تعذّر تنزيل الأرشيف. أعيدوا المحاولة. | L'archive n'a pas pu être téléchargée. Réessayez. | Message si le téléchargement échoue | `settings.data.export.download_failed` |
| 12c-2-12 | أرشيفكم قيد الإعداد | Votre archive est en préparation | État : en préparation | `settings.data.export.status.preparing` |
| 12c-2-13 | أرشيفكم جاهز | Votre archive est prête | État : prête | `settings.data.export.status.completed` |
| 12c-2-14 | تعذّر إعداد أرشيفكم | Votre archive n'a pas pu être préparée | État : échec | `settings.data.export.status.failed` |
| 12c-2-15 | لم يعد أرشيفكم الأخير متاحًا | Votre dernière archive n'est plus disponible | État : expirée | `settings.data.export.status.expired` |
| 12c-2-16 | طُلب في {date}. يمكنكم مغادرة هذه الصفحة: ستصلكم رسالة إلكترونية فور جاهزيته. | Demandée le {date}. Vous pouvez quitter cette page : un e-mail vous préviendra dès qu'elle sera prête. | Sous l'état « en préparation » | `settings.data.export.preparing_hint` |
| 12c-2-17 | {size}، متاح حتى {date}. | {size}, disponible jusqu'au {date}. | Sous l'état « prête » | `settings.data.export.completed_hint` |
| 12c-2-18 | طُلب في {date}. لم تتأثر بياناتكم: يمكنكم إعادة المحاولة. | Demande du {date}. Vos données ne sont pas touchées : vous pouvez relancer la préparation. | Sous l'état « échec » | `settings.data.export.failed_hint` |
| 12c-2-19 | طُلب في {date}. يُحذف الأرشيف بعد 48 ساعة، أو فور طلبكم أرشيفًا جديدًا. | Demandée le {date}. Une archive est supprimée après 48 heures, ou dès que vous en demandez une nouvelle. | Sous l'état « expirée » | `settings.data.export.expired_hint` |
| 12c-2-20 | **1** : تعذّرت إضافة ملف واحد إلى الأرشيف. أعدّوا أرشيفًا جديدًا، وإذا استمرت المشكلة فتواصلوا معنا.<br>**2** : تعذّرت إضافة ملفين إلى الأرشيف. أعدّوا أرشيفًا جديدًا، وإذا استمرت المشكلة فتواصلوا معنا.<br>**3 à 10** : تعذّرت إضافة # ملفات إلى الأرشيف. أعدّوا أرشيفًا جديدًا، وإذا استمرت المشكلة فتواصلوا معنا.<br>**autres** : تعذّرت إضافة # ملفًا إلى الأرشيف. أعدّوا أرشيفًا جديدًا، وإذا استمرت المشكلة فتواصلوا معنا. | **1** : # fichier n'a pas pu être ajouté à l'archive. Préparez une nouvelle archive ; si le problème persiste, contactez-nous.<br>**plusieurs** : # fichiers n'ont pas pu être ajoutés à l'archive. Préparez une nouvelle archive ; si le problème persiste, contactez-nous. | Sous l'état « prête », si des fichiers manquent | `settings.data.export.missing_files` |
| 12c-2-21 | إعداد أرشيف لبياناتكم | Préparer une archive de vos données | Fenêtre de demande, titre | `settings.data.export.dialog_title` |
| 12c-2-22 | لحماية هذه البيانات، أكّدوا كلمة المرور. سيبقى الأرشيف متاحًا 48 ساعة في هذه الصفحة. | Pour protéger ces données, confirmez votre mot de passe. L'archive restera disponible 48 heures sur cette page. | Fenêtre, sous le titre | `settings.data.export.dialog_description` |
| 12c-2-23 | سيحل الأرشيف الجديد محل الأرشيف المتاح حاليًا. | La nouvelle archive remplacera celle qui est disponible actuellement. | Fenêtre, si une archive est déjà prête | `settings.data.export.replaces` |
| 12c-2-24 | كلمة المرور الخاصة بكم | Votre mot de passe | Fenêtre, champ | `settings.data.export.password` |
| 12c-2-25 | أدخلوا كلمة المرور. | Saisissez votre mot de passe. | Sous le champ, s'il est vide | `settings.data.export.password_required` |
| 12c-2-26 | كلمة المرور غير صحيحة. | Mot de passe incorrect. | Sous le champ, après un refus | `settings.data.export.password_wrong` |
| 12c-2-27 | محاولات كثيرة جدًا، أعيدوا المحاولة لاحقًا. | Trop de tentatives, réessayez plus tard. | Fenêtre, après trop d'essais | `settings.data.export.too_many_attempts` |
| 12c-2-28 | هناك أرشيف قيد الإعداد لمتجركم بالفعل. | Une archive est déjà en préparation pour votre boutique. | Fenêtre, si une archive est déjà en préparation | `settings.data.export.in_progress` |
| 12c-2-29 | التصدير غير متاح حاليًا. أعيدوا المحاولة لاحقًا. | L'export est indisponible pour le moment. Réessayez plus tard. | Fenêtre, si le service ne répond pas | `settings.data.export.unavailable` |
| 12c-2-30 | تعذّر إرسال الطلب. أعيدوا المحاولة. | La demande n'a pas pu être envoyée. Réessayez. | Fenêtre, si l'envoi échoue | `settings.data.export.request_failed` |
| 12c-2-31 | إلغاء | Annuler | Fenêtre, bouton | `settings.data.export.cancel` |
| 12c-2-32 | إعداد الأرشيف | Préparer l'archive | Fenêtre, bouton principal | `settings.data.export.submit` |
| 12c-2-33 | جارٍ الإرسال… | Envoi… | Même bouton, pendant l'envoi | `settings.data.export.submitting` |

## Lot 12c-4 : supprimer ma boutique

### Paramètres

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-4-01 | البيانات والخصوصية | Données et confidentialité | Titre de la page, et son entrée dans le menu des réglages | `settings.data.title`<br>`settings.navigation.data`<br>`settings.management.data` |
| 12c-4-02 | نسخة من بياناتكم وحذف متجركم | Copie de vos données et suppression de votre boutique | Sous le titre de la page | `settings.data.subtitle` |

### Paramètres › Données et confidentialité, carte « Supprimer ma boutique »

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-4-03 | حذف متجري | Supprimer ma boutique | Titre de la carte, et bouton qui ouvre la fenêtre | `settings.data.deletion.title`<br>`settings.data.deletion.open` |
| 12c-4-04 | يُحذف متجركم بعد 7 أيام من طلبكم. حتى ذلك الحين يعمل بشكل عادي ويمكنكم الإلغاء. بعدها يكون الحذف نهائيًا. | Votre boutique est supprimée 7 jours après votre demande. D'ici là, elle fonctionne normalement et vous pouvez annuler. Ensuite, la suppression est définitive. | Texte de la carte | `settings.data.deletion.description` |
| 12c-4-05 | يُحذف كل ما يحتويه: المنتجات والعملاء والطلبات والمخزون والصفحة العامة والصور والزكاة. | Tout ce qu'elle contient est supprimé : articles, clients, commandes, stock, page publique, photos et zakat. | Liste des conséquences | `settings.data.deletion.effects.data` |
| 12c-4-06 | يُحذف حسابكم وحسابات أعضاء فريقكم أيضًا، إلا إذا كانت مستخدمة في متجر آخر. | Votre compte et ceux de vos membres sont supprimés aussi, sauf s'ils servent dans une autre boutique. | Liste des conséquences | `settings.data.deletion.effects.accounts` |
| 12c-4-07 | تُحذف فواتيركم معه: احتفظوا بنسخة منها، فقد تفرض ذلك التزاماتكم المحاسبية. | Vos factures disparaissent avec elle : gardez-en une copie, vos obligations comptables peuvent l'exiger. | Liste des conséquences | `settings.data.deletion.effects.invoices` |
| 12c-4-08 | نزّلوا أيضًا فواتير اشتراككم في Mizan من صفحة الاشتراك: لن تكون متاحة هناك بعد طلبكم. | Téléchargez aussi vos factures d'abonnement Mizan depuis la page Abonnement : elles n'y seront plus accessibles après votre demande. | Liste des conséquences, si la boutique a déjà eu un abonnement payant | `settings.data.deletion.effects.receipts` |
| 12c-4-09 | تعذّر تحميل حالة متجركم. أعيدوا تحميل الصفحة. | L'état de votre boutique n'a pas pu être chargé. Rechargez la page. | Carte, si le chargement échoue | `settings.data.deletion.load_failed` |
| 12c-4-10 | الحذف مقرر ابتداءً من {date} | Suppression prévue à partir du {date} | Carte, suppression programmée : titre | `settings.data.deletion.pending_title` |
| 12c-4-11 | للاحتفاظ بمتجركم، استخدموا «إلغاء الحذف» في أعلى الصفحة. حتى ذلك الحين، الدفع وتغيير الباقة وإضافة الأعضاء معلّقة. | Pour garder votre boutique, utilisez « Annuler la suppression » en haut de la page. D'ici là, le paiement, les changements de formule et l'ajout de membres sont suspendus. | Carte, suppression programmée : texte | `settings.data.deletion.pending_hint` |
| 12c-4-12 | الحذف جارٍ | Suppression en cours | Carte, suppression commencée | `settings.data.deletion.running_title` |
| 12c-4-13 | الحذف من داخل التطبيق غير متاح بعد. لحذف متجركم، راسلونا على support@mizan-commerce.com من البريد الإلكتروني لحسابكم. | La suppression n'est pas encore possible depuis l'application. Pour supprimer votre boutique, écrivez-nous à support@mizan-commerce.com depuis l'adresse e-mail de votre compte. | Carte, tant que la suppression n'est pas ouverte dans l'application | `settings.data.deletion.disabled` |
| 12c-4-14 | اشتراككم سارٍ. ألغوه أولًا، ثم عودوا إلى هذه الصفحة. | Votre abonnement est en cours. Résiliez-le d'abord, puis revenez sur cette page. | Carte, abonnement non résilié | `settings.data.deletion.subscription_active` |
| 12c-4-15 | إدارة اشتراكي | Gérer mon abonnement | Carte, abonnement non résilié : lien | `settings.data.deletion.subscription_link` |

### Même page, fenêtre de demande

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-4-16 | هل تريدون حذف متجركم؟ | Supprimer votre boutique ? | Titre | `settings.data.deletion.dialog_title` |
| 12c-4-17 | سيُحذف نهائيًا بعد 7 أيام مع جميع بياناته. يمكنكم الإلغاء حتى ذلك الحين. | Elle sera supprimée définitivement dans 7 jours, avec toutes ses données. Vous pouvez annuler jusque-là. | Sous le titre | `settings.data.deletion.dialog_description` |
| 12c-4-18 | نزّلوا أولًا نسخة من بياناتكم: لن يمكن استرجاعها بعد ذلك. | Téléchargez d'abord une copie de vos données : elles ne pourront pas être récupérées ensuite. | Encadré, aucune archive prête | `settings.data.deletion.export_first` |
| 12c-4-19 | أرشيف بياناتكم جاهز. هل نزّلتم الملف؟ | Une archive de vos données est prête. Avez-vous bien téléchargé ce fichier ? | Encadré, archive prête | `settings.data.deletion.export_ready` |
| 12c-4-20 | إعداد الأرشيف | Préparer mon archive | Encadré, bouton | `settings.data.deletion.export_cta` |
| 12c-4-21 | اشتراككم مدفوع حتى {date}. المدة المتبقية بعد الحذف تضيع، دون استرداد. | Votre abonnement est payé jusqu'au {date}. Le temps restant après la suppression est perdu, sans remboursement. | Encadré, abonnement résilié mais encore payé | `settings.data.deletion.waiver_text` |
| 12c-4-22 | أتنازل عن المدة المدفوعة حتى {date} | Je renonce au temps payé jusqu'au {date} | Même encadré, case à cocher | `settings.data.deletion.waiver_ack` |
| 12c-4-23 | اسم المتجر للتأكيد: {name} | Nom de la boutique, pour confirmer : {name} | Champ | `settings.data.deletion.shop_name` |
| 12c-4-24 | كلمة المرور الخاصة بكم | Votre mot de passe | Champ | `settings.data.deletion.password` |
| 12c-4-25 | الاحتفاظ بمتجري | Garder ma boutique | Bouton | `settings.data.deletion.cancel` |
| 12c-4-26 | جدولة الحذف | Programmer la suppression | Bouton rouge | `settings.data.deletion.submit` |
| 12c-4-27 | جارٍ الإرسال… | Envoi… | Bouton rouge, pendant l'envoi | `settings.data.deletion.submitting` |
| 12c-4-28 | جُدول الحذف. ستصلكم رسالة تأكيد عبر البريد الإلكتروني. | Suppression programmée. Un e-mail de confirmation vous est envoyé. | Message après la demande | `settings.data.deletion.requested` |
| 12c-4-29 | أدخلوا اسم المتجر. | Saisissez le nom de la boutique. | Sous le champ du nom, vide | `settings.data.deletion.errors.shop_name_required` |
| 12c-4-30 | هذا الاسم لا يطابق اسم المتجر. | Ce nom ne correspond pas à celui de la boutique. | Sous le champ du nom, après un refus | `settings.data.deletion.errors.shop_name_wrong` |
| 12c-4-31 | أدخلوا كلمة المرور. | Saisissez votre mot de passe. | Sous le mot de passe, vide | `settings.data.deletion.errors.password_required` |
| 12c-4-32 | كلمة المرور غير صحيحة. | Mot de passe incorrect. | Sous le mot de passe, après un refus | `settings.data.deletion.errors.password_wrong` |
| 12c-4-33 | حدّدوا هذه الخانة للمتابعة. | Cochez cette case pour continuer. | Sous la case à cocher, non cochée | `settings.data.deletion.errors.waiver_required` |
| 12c-4-34 | تغيّر تاريخ انتهاء اشتراككم. تحققوا منه ثم حدّدوا الخانة من جديد. | La date de fin de votre abonnement a changé. Vérifiez-la, puis cochez de nouveau. | Sous la case à cocher, si la date a changé entre-temps | `settings.data.deletion.errors.waiver_changed` |
| 12c-4-35 | لم يعد الحذف متاحًا من داخل التطبيق. | La suppression n'est plus possible depuis l'application. | Refus : suppression fermée entre-temps | `settings.data.deletion.errors.disabled` |
| 12c-4-36 | حذف متجركم مجدوَل بالفعل. | Une suppression est déjà programmée pour votre boutique. | Refus : demande déjà faite | `settings.data.deletion.errors.in_progress` |
| 12c-4-37 | اشتراككم سارٍ. ألغوه أولًا. | Votre abonnement est en cours. Résiliez-le d'abord. | Refus : abonnement non résilié | `settings.data.deletion.errors.subscription_active` |
| 12c-4-38 | هناك إجراء آخر قيد التنفيذ على متجركم. أعيدوا المحاولة بعد لحظات. | Une autre action est en cours sur votre boutique. Réessayez dans un instant. | Refus : autre action au même instant. Aussi dans Abonnement et dans Équipe (ajout d'un membre) | `settings.data.deletion.errors.shop_busy`<br>`settings.subscription.errors.shop_busy`<br>`settings.subscription.change.errors.shop_busy`<br>`team.errors.shop_busy` |
| 12c-4-39 | محاولات كثيرة جدًا، أعيدوا المحاولة لاحقًا. | Trop de tentatives, réessayez plus tard. | Refus : trop d'essais | `settings.data.deletion.errors.too_many_attempts` |
| 12c-4-40 | وحده مالك المتجر يمكنه حذفه. | Seul le propriétaire peut supprimer la boutique. | Refus : plus propriétaire | `settings.data.deletion.errors.owner_only` |
| 12c-4-41 | تعذّر التحقق من اشتراككم. أعيدوا المحاولة لاحقًا. | Votre abonnement n'a pas pu être vérifié. Réessayez plus tard. | Refus : Stripe ne répond pas | `settings.data.deletion.errors.unavailable` |
| 12c-4-42 | تعذّر إرسال الطلب. أعيدوا المحاولة. | La demande n'a pas pu être envoyée. Réessayez. | Autre échec | `settings.data.deletion.errors.request_failed` |

### Bandeau en haut de toutes les pages, pendant les 7 jours

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-4-43 | سيُحذف هذا المتجر نهائيًا ابتداءً من {date}. | Cette boutique sera supprimée définitivement à partir du {date}. | Bandeau, avant l'échéance | `layout.deletion.scheduled` |
| 12c-4-44 | الحذف النهائي لهذا المتجر، الذي كان مقررًا في {date}، قد يتم في أي لحظة. | La suppression définitive de cette boutique, prévue le {date}, peut avoir lieu à tout moment. | Bandeau, échéance passée | `layout.deletion.overdue` |
| 12c-4-45 | جارٍ حذف هذا المتجر. | La suppression de cette boutique est en cours. | Bandeau, suppression commencée | `layout.deletion.running` |
| 12c-4-46 | وحده مالك المتجر يمكنه إلغاء الحذف. | Seul le propriétaire de la boutique peut annuler. | Bandeau vu par un administrateur ou un employé | `layout.deletion.owner_cancels` |
| 12c-4-47 | اشتراككم المدفوع متوقف بالفعل: إلغاء الحذف يحفظ متجركم لكنه لا يعيد الاشتراك. | Votre abonnement payant est déjà arrêté : annuler garde votre boutique, mais ne le rétablit pas. | Bandeau, abonnement déjà arrêté | `layout.deletion.subscription_stopped` |
| 12c-4-48 | إلغاء الحذف | Annuler la suppression | Bouton du bandeau | `layout.deletion.cancel_cta` |
| 12c-4-49 | أُلغي الحذف. متجركم محفوظ. | Suppression annulée. Votre boutique est conservée. | Message après l'annulation | `layout.deletion.cancelled` |
| 12c-4-50 | تعذّر إلغاء الحذف. أعيدوا المحاولة. | La suppression n'a pas pu être annulée. Réessayez. | Bandeau, si l'annulation échoue | `layout.deletion.cancel_failed` |
| 12c-4-51 | لم يعد بالإمكان إلغاء هذا الحذف، أو أنه أُلغي من قبل. | Cette suppression ne peut plus être annulée, ou l'a déjà été. | Message, annulation trop tardive ou déjà faite | `layout.deletion.nothing_to_cancel` |
| 12c-4-52 | أُلغي الحذف | Suppression annulée | Fenêtre après l'annulation, abonnement déjà arrêté : titre | `layout.deletion.stopped.title` |
| 12c-4-53 | متجركم محفوظ، ولم تُحذف أي بيانات. | Votre boutique est conservée. Aucune donnée n'a été supprimée. | Même fenêtre, sous le titre | `layout.deletion.stopped.kept` |
| 12c-4-54 | أما اشتراككم المدفوع فكان قد أُوقف تحضيرًا للحذف. لن يُخصم أي مبلغ بعد الآن، وقد انتقل متجركم إلى باقة اكتشاف. | Votre abonnement payant, lui, avait déjà été arrêté pour préparer la suppression. Plus rien ne sera prélevé, et votre boutique est passée à la formule Découverte. | Même fenêtre, texte | `layout.deletion.stopped.subscription` |
| 12c-4-55 | قبل الدفع من جديد، راسلونا على support@mizan-commerce.com بشأن المدة التي دفعتم ثمنها. | Avant de payer de nouveau, écrivez-nous à support@mizan-commerce.com au sujet du temps déjà payé. | Même fenêtre, texte | `layout.deletion.stopped.paid_time` |
| 12c-4-56 | عرض الباقات | Voir les formules | Même fenêtre, bouton | `layout.deletion.stopped.plans` |
| 12c-4-57 | فهمت | J'ai compris | Même fenêtre, bouton principal | `layout.deletion.stopped.close` |

### Abonnement et Équipe, pendant les 7 jours

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-4-58 | حذف المتجر مجدوَل: الدفع وتغيير الباقة معلّقان. لاستعادتهما، ألغوا الحذف. | Suppression de la boutique programmée : le paiement et les changements de formule sont suspendus. Pour les retrouver, annulez la suppression. | Paramètres › Abonnement, au-dessus des formules | `settings.subscription.lock_deletion` |
| 12c-4-59 | حذف متجركم مجدوَل، لذلك هذا الإجراء معلّق. ألغوا الحذف لاستعادته. | La suppression de votre boutique est programmée : cette action est suspendue. Annulez la suppression pour la retrouver. | Paramètres › Abonnement, message après un refus | `settings.subscription.errors.deletion_pending`<br>`settings.subscription.change.errors.deletion_pending` |
| 12c-4-60 | حذف المتجر مجدوَل: إضافة الأعضاء معلّقة. | La suppression de la boutique est programmée : l'ajout de membres est suspendu. | Paramètres › Équipe, sous « Ajouter un membre » ; aussi dans la fenêtre d'ajout | `team.errors.deletion_pending` |

## Lot 12c-5 : supprimer mon compte

### Mon profil, carte « Supprimer mon compte » (aussi sur l'écran « Accès suspendu »)

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-5-01 | حذف حسابي | Supprimer mon compte | Titre de la carte, et bouton qui ouvre la fenêtre | `profile.deletion.title`<br>`profile.deletion.open` |
| 12c-5-02 | يُحذف حسابكم بعد 7 أيام من طلبكم. حتى ذلك الحين لا يتغير شيء ويمكنكم الإلغاء. بعدها يكون الحذف نهائيًا. | Votre compte est supprimé 7 jours après votre demande. D'ici là, rien ne change et vous pouvez annuler. Ensuite, la suppression est définitive. | Texte de la carte | `profile.deletion.description` |
| 12c-5-03 | تعذّر تحميل حالة حسابكم. أعيدوا تحميل الصفحة. | L'état de votre compte n'a pas pu être chargé. Rechargez la page. | Carte, si le chargement échoue | `profile.deletion.load_failed` |
| 12c-5-04 | أنتم مالك المتجر: يُحذف حسابكم معه. | Vous êtes propriétaire de votre boutique : votre compte est supprimé avec elle. | Carte, vue par un propriétaire | `profile.deletion.blocked.owner_account` |
| 12c-5-05 | حذف متجري | Supprimer ma boutique | Même carte, lien vers la suppression de la boutique | `profile.deletion.owner_link` |
| 12c-5-06 | لا يمكن حذف هذا الحساب من داخل التطبيق. راسلونا على support@mizan-commerce.com. | Ce compte ne peut pas être supprimé depuis l'application. Écrivez-nous à support@mizan-commerce.com. | Carte, compte d'administration de Mizan | `profile.deletion.blocked.staff_account` |
| 12c-5-07 | حسابكم غير مرتبط بأي متجر. لحذفه، راسلونا على support@mizan-commerce.com من البريد الإلكتروني لحسابكم. | Votre compte n'est rattaché à aucune boutique. Pour le supprimer, écrivez-nous à support@mizan-commerce.com depuis l'adresse e-mail de votre compte. | Carte, compte retiré de sa boutique | `profile.deletion.blocked.no_shop` |
| 12c-5-08 | الحذف من داخل التطبيق غير متاح بعد. لحذف حسابكم، راسلونا على support@mizan-commerce.com من البريد الإلكتروني لحسابكم. | La suppression n'est pas encore possible depuis l'application. Pour supprimer votre compte, écrivez-nous à support@mizan-commerce.com depuis l'adresse e-mail de votre compte. | Carte, tant que la suppression n'est pas ouverte dans l'application | `profile.deletion.blocked.disabled` |

### Même carte, pendant les 7 jours

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-5-09 | سيُحذف حسابكم نهائيًا ابتداءً من {date}. | Votre compte sera supprimé définitivement à partir du {date}. | Avant l'échéance | `profile.deletion.pending.scheduled` |
| 12c-5-10 | الحذف النهائي لحسابكم، الذي كان مقررًا في {date}، قد يتم في أي لحظة. | La suppression définitive de votre compte, prévue le {date}, peut avoir lieu à tout moment. | Échéance passée | `profile.deletion.pending.overdue` |
| 12c-5-11 | جارٍ حذف حسابكم. | La suppression de votre compte est en cours. | Suppression commencée | `profile.deletion.pending.running` |
| 12c-5-12 | حتى ذلك الحين، لا تتغير صلاحياتكم. يبقى بإمكان مالك المتجر تعديل صلاحياتكم أو إزالتكم من الفريق: طلبكم يظل قائمًا. | D'ici là, vos accès ne changent pas. Le propriétaire de la boutique peut toujours modifier vos droits ou vous retirer de l'équipe : votre demande reste valable. | Sous la date, en gris | `profile.deletion.pending.hint` |
| 12c-5-13 | أصبحتم الآن مالك متجر: لن يتم هذا الحذف ما دمتم كذلك. | Vous êtes maintenant propriétaire d'une boutique : cette suppression n'aura pas lieu tant que vous l'êtes. | Sous la date, si le membre est devenu propriétaire entre-temps | `profile.deletion.pending.now_owner` |
| 12c-5-14 | إلغاء الحذف | Annuler la suppression | Bouton | `profile.deletion.cancel_cta` |
| 12c-5-15 | أُلغي الحذف. حسابكم محفوظ. | Suppression annulée. Votre compte est conservé. | Message après l'annulation | `profile.deletion.cancelled` |
| 12c-5-16 | تعذّر إلغاء الحذف. أعيدوا المحاولة. | La suppression n'a pas pu être annulée. Réessayez. | Si l'annulation échoue | `profile.deletion.cancel_failed` |
| 12c-5-17 | لم يعد بالإمكان إلغاء هذا الحذف، أو أنه أُلغي من قبل. | Cette suppression ne peut plus être annulée, ou l'a déjà été. | Annulation trop tardive ou déjà faite | `profile.deletion.nothing_to_cancel` |

### Fenêtre de demande

| N° | Arabe | Sens en français | Où le voir | Clé |
|---|---|---|---|---|
| 12c-5-18 | هل تريدون حذف حسابكم؟ | Supprimer votre compte ? | Titre | `profile.deletion.dialog_title` |
| 12c-5-19 | سيُحذف نهائيًا بعد 7 أيام. يمكنكم الإلغاء حتى ذلك الحين. ستصلكم رسالة إلكترونية تؤكد طلبكم. | Il sera supprimé définitivement dans 7 jours. Vous pouvez annuler jusque-là. Un e-mail confirme votre demande. | Sous le titre | `profile.deletion.dialog_description` |
| 12c-5-20 | لن تتمكنوا من تسجيل الدخول بعد ذلك، ولن تكونوا ضمن الفريق. | Vous ne pourrez plus vous connecter, et vous ne ferez plus partie de l'équipe. | Liste des conséquences | `profile.deletion.effects.access` |
| 12c-5-21 | تُحذف بيانات الزكاة الخاصة بكم. | Vos données zakat sont supprimées. | Liste des conséquences | `profile.deletion.effects.zakat` |
| 12c-5-22 | المبيعات والمستندات التي أدخلتموها تبقى للمتجر، دون ذكر اسمكم. | Les ventes et documents que vous avez saisis restent à la boutique, sans votre nom comme auteur. | Liste des conséquences | `profile.deletion.effects.kept` |
| 12c-5-23 | يُبلَّغ مالك المتجر بعد إتمام الحذف، وليس قبله. | Le propriétaire de la boutique est prévenu une fois la suppression faite, pas avant. | Liste des conséquences | `profile.deletion.effects.owner` |
| 12c-5-24 | كلمة المرور الخاصة بكم | Votre mot de passe | Champ | `profile.deletion.password` |
| 12c-5-25 | الاحتفاظ بحسابي | Garder mon compte | Bouton | `profile.deletion.keep` |
| 12c-5-26 | جدولة الحذف | Programmer la suppression | Bouton rouge | `profile.deletion.submit` |
| 12c-5-27 | جارٍ الإرسال… | Envoi… | Bouton rouge, pendant l'envoi | `profile.deletion.submitting` |
| 12c-5-28 | أدخلوا كلمة المرور. | Saisissez votre mot de passe. | Sous le champ, vide | `profile.deletion.errors.password_required` |
| 12c-5-29 | كلمة المرور غير صحيحة. | Mot de passe incorrect. | Sous le champ, après un refus | `profile.deletion.errors.password_wrong` |
| 12c-5-30 | لم يعد الحذف متاحًا من داخل التطبيق. | La suppression n'est plus possible depuis l'application. | Refus : suppression fermée entre-temps | `profile.deletion.errors.disabled` |
| 12c-5-31 | حذف حسابكم مجدوَل بالفعل. | La suppression de votre compte est déjà programmée. | Refus : demande déjà faite | `profile.deletion.errors.in_progress` |
| 12c-5-32 | لم يعد بالإمكان حذف هذا الحساب هنا. أعيدوا تحميل الصفحة. | Ce compte ne peut plus être supprimé ici. Rechargez la page. | Refus : devenu propriétaire, administrateur de Mizan ou sans boutique entre-temps | `profile.deletion.errors.not_here` |
| 12c-5-33 | محاولات كثيرة جدًا، أعيدوا المحاولة لاحقًا. | Trop de tentatives, réessayez plus tard. | Refus : trop d'essais | `profile.deletion.errors.too_many_attempts` |
| 12c-5-34 | تعذّر إرسال الطلب. أعيدوا المحاولة. | La demande n'a pas pu être envoyée. Réessayez. | Autre échec | `profile.deletion.errors.request_failed` |
