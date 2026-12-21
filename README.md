# Blaze

Blaze est un studio de création web assisté par IA, conçu pour travailler sur **un seul fichier `index.html`**. Le HTML, le CSS et le JavaScript du site généré restent dans ce document, qui est affiché en direct dans l’aperçu.

## Utilisation

1. Ouvrez Blaze dans votre navigateur.
2. Dans **API**, choisissez un fournisseur et saisissez votre clé API.
3. Décrivez le site à créer ou la modification à apporter. L’IA met à jour le document complet et l’aperçu.
4. Le projet est sauvegardé automatiquement dans le stockage local du navigateur. Utilisez **Ouvrir** pour reprendre un fichier HTML et **Télécharger HTML** pour exporter le projet courant sous `index.html`.

L’agent n’a pas accès aux fichiers de votre ordinateur ni à un terminal. Il modifie uniquement le document HTML chargé dans Blaze. L’aperçu est isolé dans une iframe sandboxée.

## Hébergement sur Vercel

Importez le dépôt GitHub dans Vercel et sélectionnez la branche `copilot/netlify-single-html` (ou `main` après fusion). Choisissez le préréglage **Other**, laissez la commande de build vide et utilisez `.` comme dossier de sortie. `vercel.json` publie le site statique et redirige `/` vers `Blaze.html`.

Chaque visiteur configure sa propre clé API. La clé est stockée dans son navigateur et envoyée directement au fournisseur choisi ; ne la mettez jamais dans le dépôt ou le code public.
