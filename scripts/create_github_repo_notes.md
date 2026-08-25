# Come creare la repo GitHub

Procedura semplice:

1. Vai su GitHub.
2. Crea una nuova repository chiamata `gestionale-finanziario-v3`.
3. Non aggiungere README da GitHub: il README esiste gia nel progetto.
4. Apri PowerShell nella cartella `gestionale_finanziario_v3`.
5. Esegui:

```powershell
git init
git add .
git commit -m "Initial v3 project skeleton"
git branch -M main
git remote add origin https://github.com/TUO_USERNAME/gestionale-finanziario-v3.git
git push -u origin main
```

Significato:

- `git init`: trasforma la cartella in una repo Git.
- `git add .`: prepara tutti i file per il salvataggio.
- `git commit`: crea un punto di salvataggio.
- `git remote add origin`: collega la cartella locale a GitHub.
- `git push`: carica il progetto su GitHub.

