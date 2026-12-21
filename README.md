# Blaze

## Agent de codage local

Le serveur Python utilise uniquement la bibliothèque standard et écoute sur `127.0.0.1`.

1. Définissez un jeton aléatoire dans votre environnement, sans le committer :
   ```bash
   export BLAZE_AGENT_TOKEN='votre_jeton_local'
   ```
2. Facultatif : définissez le workspace et le port.
   ```bash
   export BLAZE_WORKSPACE="$PWD"
   export BLAZE_AGENT_PORT=8765
   ```
3. Lancez le serveur.
   ```bash
   python3 agent_server.py
   ```
4. Ouvrez `http://127.0.0.1:8765/` et renseignez le même jeton dans la modale **API → Agent de codage local**.

Les outils `read_file`, `write_file`, `list_directory` et `search_files` sont alors disponibles dans le chat. Les chemins sont confinés au workspace et les fichiers sensibles (`.env`, `.git`, clés privées) sont bloqués.

Les clés API et le jeton local sont conservés dans `sessionStorage`, donc supprimés à la fermeture de l’onglet. Les anciennes valeurs de `localStorage` sont migrées puis supprimées. Le serveur envoie également `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` et `Permissions-Policy` restrictive.

L’exécution de commandes est désactivée par défaut. Pour l’activer explicitement sur une machine locale de confiance :

```bash
export BLAZE_ALLOW_COMMANDS=1
```

Les commandes héritent d’un environnement minimal sans les secrets du serveur et ont un timeout maximal de 120 secondes.

## Tests

```bash
python3 -m unittest -v test_agent_server.py
```
