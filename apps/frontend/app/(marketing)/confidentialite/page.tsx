// Source : docs/legal/confidentialite.md — modifier les deux ensemble
import type { Metadata } from 'next';
import Link from 'next/link';
import { Nav } from '@/components/marketing/Nav';
import { Footer } from '@/components/marketing/Footer';
import { LEGAL } from '@/lib/legal';

export const metadata: Metadata = {
  title: 'Politique de confidentialité — Mizan',
  description: 'Données personnelles traitées par Mizan, finalités, conservation, prestataires, cookies et exercice de vos droits.',
};

function DataProcessing() {
  return (
    <>
      <h2>1. Responsable du traitement</h2>
      <p>Les données des comptes Mizan sont traitées par {LEGAL.name}, {LEGAL.legalForm}, exerçant sous le nom commercial {LEGAL.tradeName}, éditeur de Mizan. Ses coordonnées complètes figurent dans les <Link href="/mentions-legales">mentions légales</Link>.</p>
      <p>Pour toute question ou demande : <strong>{LEGAL.email}</strong>.</p>

      <h2>2. Deux situations différentes</h2>
      <p><strong>Les données de votre compte</strong> (vous, commerçant, et les membres de votre équipe) : Mizan en est le responsable de traitement. C&apos;est l&apos;objet de cette politique.</p>
      <p><strong>Les données que vous enregistrez sur vos propres clients</strong> (nom, téléphone, e-mail, adresse, SIREN, notes, commandes, devis, factures, avoirs, fidélité) : c&apos;est vous, commerçant, qui en êtes responsable. Mizan est votre sous-traitant : il les traite uniquement pour votre compte, pour faire fonctionner le service, et ne les utilise à aucune autre fin.</p>
      <p>Si vous êtes client d&apos;un commerçant qui utilise Mizan, adressez-vous d&apos;abord à ce commerçant pour toute demande concernant vos données.</p>

      <h2>3. Données traitées</h2>
      <ul>
        <li><strong>Compte</strong> : adresse e-mail, mot de passe (enregistré sous forme hachée, jamais lisible), nom et téléphone si vous les renseignez, langue et préférences d&apos;affichage.</li>
        <li><strong>Boutique</strong> : nom, pays, devise ; pour vos factures, si vous les ajoutez : adresse, SIRET, numéro de TVA, mentions légales, IBAN et BIC, logo.</li>
        <li><strong>Activité</strong> : articles, stock, commandes, devis, factures, avoirs, fidélité, rappels, notes, calculs de zakat (voir § 5), messages préparés, factures fournisseurs importées.</li>
        <li><strong>Documents envoyés à vos clients</strong> : pour un devis ou une facture envoyé par e-mail depuis Mizan, l&apos;adresse du destinataire, votre adresse de réponse, l&apos;objet, la date et le résultat de l&apos;envoi ; le texte du message n&apos;est pas conservé une fois l&apos;envoi terminé. Pour un lien de partage, le document auquel il donne accès et ses dates de validité.</li>
        <li><strong>Journal d&apos;activité</strong> : qui a fait quelle action importante, et quand (modification de stock, changement de statut d&apos;une commande, export…).</li>
        <li><strong>Abonnement</strong> : formule choisie, dates de l&apos;essai et de l&apos;abonnement ; pour une formule payante, nom ou raison sociale, adresse de facturation, e-mail et factures. Mizan ne voit ni ne conserve les numéros de carte.</li>
        <li><strong>Données techniques</strong> : adresse IP et navigateur de chaque connexion (sécurité du compte, limitation des tentatives) et journaux techniques du serveur (dont les erreurs).</li>
      </ul>

      <h2 id="finalites">4. Pourquoi nous les utilisons</h2>
      <div className="legal-table" role="region" aria-labelledby="finalites" tabIndex={0}>
        <table>
          <thead>
            <tr><th scope="col">Finalité</th><th scope="col">Base légale</th></tr>
          </thead>
          <tbody>
            <tr>
              <td>Créer et gérer votre compte, fournir le service, envoyer les e-mails nécessaires (vérification de l&apos;adresse, nouveau mot de passe, résumé du jour si vous l&apos;activez)</td>
              <td>Exécution du contrat</td>
            </tr>
            <tr>
              <td>Envoyer vos devis et factures à vos clients, à votre demande, par e-mail ou par lien de partage</td>
              <td>Exécution du contrat</td>
            </tr>
            <tr>
              <td>Gérer votre abonnement payant : paiement, facturation, factures</td>
              <td>Exécution du contrat</td>
            </tr>
            <tr>
              <td>Tenir la comptabilité et conserver les factures</td>
              <td>Obligations légales</td>
            </tr>
            <tr>
              <td>Protéger le service : vérification anti-robots à l&apos;inscription, limitation des tentatives de connexion, journal d&apos;activité, suivi des erreurs</td>
              <td>Intérêt légitime : la sécurité du service et de vos données</td>
            </tr>
            <tr>
              <td>Répondre à vos demandes au support</td>
              <td>Intérêt légitime</td>
            </tr>
            <tr>
              <td>Calculer votre zakat, rappel par e-mail si vous l&apos;activez</td>
              <td>Consentement explicite (art. 9.2.a), voir § 5</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>Pas de publicité, pas de revente de données, pas de profilage. Mizan n&apos;envoie aujourd&apos;hui aucun e-mail promotionnel ; si cela change, votre accord vous sera demandé au préalable.</p>
    </>
  );
}

function ZakatAndAccess() {
  return (
    <>
      <h2 id="zakat">5. Zakat : une donnée sensible, traitée avec votre accord</h2>
      <p>Le module zakat est facultatif. Les données que vous y saisissez (jour J, choix d&apos;avis, fiches, versements, lignes personnelles) peuvent révéler vos convictions religieuses : ce sont des données sensibles (art. 9 RGPD). Nous ne les traitons qu&apos;avec votre consentement explicite (art. 9.2.a), donné avant toute saisie et daté. Elles servent uniquement à vos calculs et, si vous l&apos;activez, à un rappel par e-mail avant votre jour J. Les autres membres de la boutique n&apos;y ont pas accès.</p>
      <p>Vous pouvez retirer votre consentement à tout moment dans les réglages de la zakat : vos données zakat sont alors effacées immédiatement, sans conséquence sur le reste du service.</p>
      <p>Si vous aviez commencé à utiliser la zakat avant que ce consentement ne soit demandé, vos données restent inaccessibles jusqu&apos;à votre réponse : vous pouvez les accepter ou les effacer. Sans réponse, elles sont effacées 90 jours après la mise en place de cette demande.</p>

      <h2>6. Qui a accès à vos données</h2>
      <ul>
        <li><strong>Les membres de votre boutique</strong>, selon les droits que vous leur donnez ; vos données zakat restent visibles de vous seul (voir § 5). La zakat est réservée aux administrateurs : si vous passez au rôle d&apos;employé, vos données zakat dans cette boutique sont effacées.</li>
        <li><strong>L&apos;éditeur de Mizan</strong>, uniquement pour le support, la maintenance et la sécurité.</li>
        <li>
          <strong>Nos prestataires</strong>, chacun pour sa seule mission :
          <ul>
            <li><strong>OVHcloud</strong> (France) : hébergement de l&apos;application, de la base de données, des fichiers et des sauvegardes ; envoi des e-mails.</li>
            <li><strong>Stripe</strong> (Stripe Payments Europe, Ltd, Irlande, et les sociétés du groupe Stripe, dont celles des États-Unis) : paiement et facturation des abonnements. Les numéros de carte sont saisis chez Stripe : Mizan ne les voit ni ne les conserve. Si vous choisissez de payer avec PayPal, PayPal traite aussi ce paiement.</li>
            <li><strong>Google</strong> (reCAPTCHA) : vérification anti-robots, sur la page d&apos;inscription uniquement.</li>
            <li><strong>OpenAI</strong> : lecture automatique des factures fournisseurs que vous importez, pour en extraire les lignes ; scan d&apos;emballage, pour reconnaître un article : le texte lu sur la photo peut lui être transmis, la photo elle-même seulement si une option dédiée est activée, ce qui n&apos;est pas le cas aujourd&apos;hui.</li>
            <li><strong>Healthchecks</strong> (surveillance des sauvegardes) et <strong>UptimeRobot</strong> (disponibilité du site, qu&apos;il vérifie en appelant <code>/healthz</code>) : ils ne reçoivent que des informations techniques, aucune donnée de commerçant ni de client.</li>
          </ul>
        </li>
      </ul>
      <p>Aucune donnée n&apos;est vendue ni cédée.</p>

      <h2>7. Transferts hors de l&apos;Union européenne</h2>
      <p>Google et OpenAI sont des sociétés américaines. Stripe traite les données depuis l&apos;Irlande et peut les transmettre aux sociétés de son groupe, dont celles des États-Unis. Lorsque des données leur sont transmises, ce transfert est encadré par les garanties prévues par le RGPD : décision d&apos;adéquation de la Commission européenne (Data Privacy Framework) pour les entreprises certifiées, ou clauses contractuelles types.</p>
    </>
  );
}

function RetentionAndRights() {
  return (
    <>
      <h2>8. Durées de conservation</h2>
      <ul>
        <li><strong>Compte, boutique et activité</strong> : tant que votre compte existe. Demandée depuis l&apos;application, une suppression a lieu 7 jours plus tard, et vous pouvez l&apos;annuler jusque-là. Demandée par e-mail, ou en cas d&apos;incident technique, elle a lieu dans un délai d&apos;un mois au plus. Les données disparaissent ensuite des sauvegardes au bout de 30 jours environ.</li>
        <li><strong>Archive de vos données, préparée à votre demande</strong> : disponible 48 heures dans l&apos;application, puis supprimée. Une copie technique peut subsister quelques jours dans notre stockage privé.</li>
        <li><strong>Journal d&apos;activité</strong> : conservé tant que la boutique existe, supprimé avec elle.</li>
        <li><strong>Données zakat</strong>, y compris leurs lignes du journal d&apos;activité : jusqu&apos;au retrait de votre consentement, votre départ de la boutique, votre passage au rôle d&apos;employé, ou la suppression de votre compte ou de la boutique ; puis 30 jours dans les sauvegardes chiffrées.</li>
        <li><strong>E-mails de documents envoyés à vos clients</strong> : 12 mois, puis suppression automatique. Le texte du message est effacé dès la fin de l&apos;envoi.</li>
        <li><strong>Liens de partage</strong> : valables 90 jours, puis supprimés 30 jours après leur expiration ou leur désactivation.</li>
        <li><strong>Factures d&apos;abonnement</strong> : 10 ans, pour les obligations comptables.</li>
        <li><strong>Adresse IP et navigateur des connexions</strong> : 90 jours.</li>
        <li><strong>Journaux techniques (dont les erreurs)</strong> : rotation automatique par volume, environ 50 Mo par service ; les lignes les plus anciennes sont écrasées.</li>
        <li><strong>Échanges avec le support</strong> : 3 ans après le dernier échange.</li>
        <li><strong>Registre des demandes liées à vos droits</strong> : 5 ans, pour prouver qu&apos;elles ont été traitées. Il ne garde que le type de demande, ses dates, des identifiants techniques (compte, boutique, pages publiques), le nombre d&apos;éléments traités, votre éventuelle renonciation au temps d&apos;abonnement déjà payé et la suite donnée ; aucun contenu.</li>
        <li><strong>Adresse e-mail liée à une demande de suppression</strong> : à la fin de la demande, votre adresse y est ajoutée, le temps de vous en envoyer l&apos;issue, puis effacée ; 7 jours au plus.</li>
      </ul>

      <h2>9. Cookies et stockage dans le navigateur</h2>
      <p>Mizan utilise uniquement ce qui est nécessaire à son fonctionnement :</p>
      <ul>
        <li><code>access_token</code> et <code>refresh_token</code> : vous garder connecté (1 heure et 30 jours). Ces cookies sont inaccessibles aux scripts de la page.</li>
        <li><code>NEXT_LOCALE</code> : mémoriser la langue choisie.</li>
        <li>Stockage local du navigateur : mémoriser les couleurs d&apos;affichage choisies.</li>
        <li>reCAPTCHA (page d&apos;inscription uniquement) : Google peut lire ou déposer des cookies pour distinguer un humain d&apos;un robot.</li>
        <li>Pages hébergées par Stripe (paiement, portail de facturation) : Stripe peut y déposer ses propres cookies.</li>
      </ul>
      <p>Aucun cookie publicitaire, aucun outil de mesure d&apos;audience.</p>

      <h2>10. Sécurité</h2>
      <p>Connexion chiffrée (HTTPS), mots de passe hachés, jetons de connexion inaccessibles aux scripts, données de chaque boutique séparées, fichiers dans un stockage privé à accès temporaire, sauvegardes chiffrées.</p>

      <h2>11. Vos droits</h2>
      <p>Vous pouvez demander l&apos;accès à vos données, leur rectification, leur effacement, leur portabilité, la limitation de leur traitement, ou vous opposer à un traitement fondé sur l&apos;intérêt légitime. Vous pouvez aussi définir des directives sur le sort de vos données après votre décès.</p>
      <p>Plusieurs démarches se font directement dans l&apos;application :</p>
      <ul>
        <li><strong>Corriger vos informations</strong> : dans <strong>Mon profil</strong> et <strong>Paramètres</strong>.</li>
        <li><strong>Télécharger les données de votre boutique</strong> : le propriétaire, dans <strong>Paramètres › Données et confidentialité</strong>.</li>
        <li><strong>Effacer un de vos clients</strong> : le propriétaire ou un administrateur, depuis la fiche du client. Les commandes et les documents comptables sont conservés.</li>
        <li><strong>Supprimer votre boutique ou votre compte</strong> : le propriétaire supprime sa boutique dans <strong>Paramètres › Données et confidentialité</strong>, et son compte avec elle s&apos;il ne sert pas dans une autre boutique ; un membre de l&apos;équipe supprime son compte dans <strong>Mon profil</strong>. Si l&apos;application ne vous le propose pas, écrivez-nous.</li>
      </ul>
      <p>Pour toute autre demande, ou si vous n&apos;avez pas accès à ces écrans, écrivez à <strong>{LEGAL.email}</strong> depuis l&apos;adresse de votre compte ; nous répondons dans un délai d&apos;un mois.</p>
      <p>Si vous estimez que vos droits ne sont pas respectés, vous pouvez adresser une réclamation à la CNIL (cnil.fr).</p>

      <h2>12. Modifications</h2>
      <p>Cette politique peut évoluer. La date de dernière mise à jour figure en haut de la page ; en cas de changement important, vous serez prévenu par e-mail ou dans l&apos;application.</p>
    </>
  );
}

export default function ConfidentialitePage() {
  return (
    <>
      <Nav />
      <main className="wrap" lang="fr" dir="ltr">
        <article className="legal">
          <h1>Politique de confidentialité</h1>
          <p>Dernière mise à jour : 30 décembre 2026</p>
          <p>Mizan est une application de gestion pour les commerçants. Cette page explique quelles données personnelles nous traitons, pourquoi, combien de temps, avec qui, et comment exercer vos droits.</p>
          <DataProcessing />
          <ZakatAndAccess />
          <RetentionAndRights />
        </article>
      </main>
      <Footer />
    </>
  );
}
