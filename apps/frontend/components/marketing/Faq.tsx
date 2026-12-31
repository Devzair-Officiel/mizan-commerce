'use client';

import { useState } from 'react';

const FAQ: Array<[string, string]> = [
  ['mizan est-il vraiment gratuit ?', 'Oui. Découverte est gratuite sans limite de durée, sans carte bancaire : 30 articles, 15 ventes par mois et 15 clients, avec le stock, les notes, les rappels et le calcul de la zakat.'],
  ['Comment fonctionne l\u2019essai de 14 jours de Boutique ?', 'Les nouveaux comptes bénéficient de Boutique pendant 14 jours, sans carte bancaire. À la fin de l\u2019essai, votre boutique revient automatiquement sur Découverte. Vos données sont conservées ; la création de nouveaux articles, ventes ou clients est bloquée si le plafond correspondant est atteint ou dépassé.'],
  ['Puis-je résilier à tout moment ?', 'Oui, depuis vos réglages d\u2019abonnement. La résiliation prend effet à la fin de la période déjà payée : vous gardez un accès complet jusque-là et pouvez l\u2019annuler avant cette date. Votre boutique passe ensuite sur Découverte et vos données restent intactes. Les plafonds de Découverte s\u2019appliquent alors aux nouvelles créations.'],
  ['Quelle formule choisir ?', 'Découverte pour démarrer dans les limites de 30 articles, 15 ventes par mois et 15 clients. Solo si vous gérez seul votre boutique et souhaitez un catalogue, des ventes et des clients illimités, les factures PDF et WhatsApp. Boutique si vous travaillez avec une petite équipe. Commerce+ si vous avez besoin d\u2019une équipe illimitée.'],
  ['Puis-je ajouter mon équipe ?', 'Oui. Boutique comprend vous + 3 membres d\u2019équipe. Commerce+ permet une équipe illimitée. Découverte et Solo sont réservées à une seule personne.'],
  ['Que se passe-t-il si je dépasse les limites de Découverte ?', 'Vos données existantes sont conservées. À partir de 30 articles actifs, 15 ventes dans le mois ou 15 clients actifs, la création correspondante est bloquée. Vous pouvez désactiver un article ou un client pour libérer une place ; le compteur de ventes repart chaque mois. Solo, Boutique et Commerce+ n\u2019ont pas ces plafonds.'],
  ['Dois-je installer quelque chose ?', 'Non. mizan fonctionne directement depuis le navigateur de votre téléphone ou de votre ordinateur.'],
  ['Comment la zakat est-elle calculée ?', 'mizan additionne ce que vous possédez le jour J : trésorerie, stock à sa valeur du jour, créances, et les autres biens que vous ajoutez. Il déduit ensuite les dettes selon l\u2019avis que vous choisissez. Là où les écoles divergent, c\u2019est vous qui choisissez, et chaque règle indique ses sources. Le calcul est personnel, visible par vous seul, et le résultat reste une estimation.'],
  ['À qui appartiennent mes données ?', 'Vos données vous appartiennent et sont séparées par boutique. Le propriétaire peut en télécharger une copie depuis Paramètres › Données et confidentialité : une archive préparée à sa demande, disponible 48 heures.'],
  ['Comment supprimer ma boutique ou mon compte ?', 'Propriétaire : résiliez d\u2019abord votre abonnement s\u2019il est en cours, puis ouvrez Paramètres › Données et confidentialité. Votre compte est supprimé avec la boutique, sauf s\u2019il sert dans une autre. Membre d\u2019une équipe : ouvrez Mon profil. La suppression a lieu 7 jours après la demande, et vous pouvez l\u2019annuler jusque-là. Si l\u2019application ne vous la propose pas, écrivez à support@mizan-commerce.com depuis l\u2019adresse de votre compte : elle est faite dans un délai d\u2019un mois.'],
  ['L\u2019app est-elle disponible en arabe ?', 'Oui. L\u2019interface est disponible en français, en anglais et en arabe, avec une lecture de droite à gauche pour l\u2019arabe.'],
];

export function Faq() {
  const [open, setOpen] = useState(0);
  return (
    <section className="section" id="faq">
      <div className="wrap">
        <div className="sec-head center">
          <span className="eyebrow">FAQ</span>
          <h2>Questions <em className="serif-i">fréquentes.</em></h2>
        </div>
        <div className="faq-list">
          {FAQ.map(([q, a], i) => (
            <div className={'faq-item' + (open === i ? ' open' : '')} key={i}>
              <button className="faq-q" aria-expanded={open === i} onClick={() => setOpen(open === i ? -1 : i)}>
                {q}
                <span className="pm">+</span>
              </button>
              <div className="faq-a" style={{ maxHeight: open === i ? 400 : 0 }}>
                <p>{a}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
