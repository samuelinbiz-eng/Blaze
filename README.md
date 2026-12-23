# Helium

Helium est un studio de création web assisté par IA, conçu pour travailler sur **un seul fichier `index.html`**. Le HTML, le CSS et le JavaScript du site généré restent dans ce document, qui est affiché en direct dans l’aperçu.

## Utilisation

1. Ouvrez Helium dans votre navigateur.
2. Dans **API**, choisissez Groq, Coarena, OpenRouter, Eden AI ou Z.ai (Zhipu AI), puis saisissez votre clé API. Pour Eden AI, cliquez sur **Charger les modèles gratuits de mon compte** pour récupérer les modèles dont les tarifs d’entrée et de sortie sont nuls. Z.ai propose `GLM-4.5-Flash` ; vérifiez les modèles et quotas disponibles dans votre compte.
3. Décrivez le site à créer ou la modification à apporter. Pour limiter les tokens envoyés, Helium ne renvoie pas tout le HTML à chaque échange : l’IA recherche et lit uniquement les extraits nécessaires avant d’appliquer une modification. L’aperçu est mis à jour automatiquement.
4. Le projet est sauvegardé automatiquement dans le stockage local du navigateur. Utilisez **Ouvrir** pour reprendre un fichier HTML et **Télécharger HTML** pour exporter le projet courant sous `index.html`.

Le bouton **Archives** affiche le projet courant et les fichiers HTML des conversations sauvegardées, avec un aperçu isolé pour chacun.

L’agent n’a pas accès aux fichiers de votre ordinateur ni à un terminal. Il modifie uniquement le document HTML chargé dans Helium. L’aperçu est isolé dans une iframe sandboxée.

## Hébergement sur Vercel

Importez le dépôt GitHub dans Vercel et sélectionnez la branche `main`. Choisissez le préréglage **Other**, laissez la commande de build vide et utilisez `.` comme dossier de sortie. `vercel.json` publie le site statique et redirige `/` vers `Blaze.html`; `api/zai.js` et `api/edenai.js` fournissent les relais serverless requis par les appels API.

Chaque visiteur configure sa propre clé API. Elle est stockée dans son navigateur et envoyée au fournisseur ; pour Eden AI et Z.ai, elle transite également par les fonctions Vercel de Helium, sans y être enregistrée. Ne la mettez jamais dans le dépôt ou le code public.
