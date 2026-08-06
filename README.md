# Gestionale Finanziario v3

Applicazione desktop locale per gestire conti, movimenti, debiti, scadenze e
previsioni finanziarie.

Questa versione include anche un database demo pieno per provare subito l'app.
Il database dimostrativo e pensato solo per test e valutazione.

## Avvio rapido su Windows

Apri PowerShell nella cartella del progetto ed esegui:

```powershell
.\scripts\setup_env.ps1
.\scripts\run_app.ps1
```

## Database demo

La cartella contiene:

- `gestionale_v3.db`: database corrente usato dall'app;
- `gestionale_v3_demo.db`: database dimostrativo rigenerabile.

Per rigenerare il database demo:

```powershell
.\scripts\create_demo_db.ps1
```

Per rigenerarlo e usarlo subito come database corrente:

```powershell
.\scripts\create_demo_db.ps1 -Activate
```

Se esiste gia un `gestionale_v3.db`, lo script crea prima un backup.

## Cosa contiene questa prima base

- SQLite locale in `gestionale_v3.db`
- Database demo pieno con conti, movimenti, debiti, fido, IVA e scadenze
- Conti
- Pagina Movimenti con storico, filtri e inserimento manuale entrate/uscite
- Movimenti manuali con segno normalizzato in base a entrata/uscita
- Categorie operative sui movimenti e filtro per categoria
- Pagina Categorie con creazione, modifica e disattivazione controllata
- Modifica ed eliminazione dei soli movimenti manuali, con saldo conto riallineato
- Blocco modifica diretta per movimenti generati da scadenze o debiti
- Debiti e mutui
- Fidi con limite, tasso annuo, interesse stimato e scadenza automatica
- Scadenze
- Categorie sulle scadenze, visibili e modificabili
- Scadenze ricorrenti con generazione automatica della prossima rata quando una voce viene pagata
- Scadenze separate in tab `Da pagare` e `Gia pagate`
- Pagamento scadenza con scelta/conferma del conto e movimento automatico di uscita
- Avviso saldo insufficiente con scelta: confermare comunque, cambiare conto o annullare
- Pagamento debiti con importo modificabile, movimento di uscita e riduzione del residuo
- Ambito personale/agricolo su conti e scadenze
- Tracciamento IVA agricola su scadenze e movimenti
- Dashboard con KPI e previsioni a 7 giorni, 30 giorni e 12 mesi
- Dashboard con tabella ultimi movimenti: entrate verdi e uscite rosso scuro
- Filtro dashboard: attuale, solo personale, solo agricolo, tutto
- Riepilogo IVA operativo: vendite, acquisti/previste, saldo IVA
- UI PySide6 moderna e semplice

## Nota importante su IVA agricola

In questa fase l'app traccia imponibile, aliquota IVA e importo IVA. Non e ancora
un software fiscale completo: liquidazioni periodiche, registri IVA e stampe
ufficiali saranno una fase successiva.

## Build EXE

Quando l'app funziona bene sul tuo PC:

```powershell
.\scripts\build_exe.ps1
```

L'eseguibile verra creato in:

```text
dist\GestionaleFinanziarioV3\GestionaleFinanziarioV3.exe
```

Distribuisci tutta la cartella `dist\GestionaleFinanziarioV3`, non solo il file `.exe`.

## Test automatici

Per eseguire i test:

```powershell
.\scripts\run_tests.ps1
```

Lo script stampa cosa viene verificato e il riepilogo finale. Al momento copre:

- saldo conto dopo un movimento;
- KPI dashboard;
- rata automatica;
- fido e scadenza interessi;
- esclusione conto agricolo dalla dashboard;
- modifica ed eliminazione di conti, debiti e scadenze.
- calcolo date ricorrenti;
- pagamento scadenze ricorrenti senza duplicati e con movimento automatico.
- cambio conto al momento del pagamento scadenza.
- separazione scadenze da pagare/gia pagate.
- pagamento debito con movimento e riduzione residuo.
- inserimento movimenti manuali con segno coerente e saldo aggiornato.
- filtri movimenti per tipo e conto.
- filtri movimenti per categoria.
- modifica, disattivazione e riattivazione categorie senza perdere lo storico.
- salvataggio categoria nella modifica dei movimenti manuali.
- modifica movimento manuale con ricalcolo saldo.
- spostamento movimento manuale tra conti.
- eliminazione movimento manuale con storno saldo.
- blocco modifica/eliminazione dei movimenti generati da scadenze o debiti.
- contenuto minimo del database demo.
- filtri dashboard personale/agricolo/tutto.
- riepilogo IVA agricola.
