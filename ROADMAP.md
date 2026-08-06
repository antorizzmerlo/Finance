# Roadmap v3

## M0 - Base progetto

Stato: completato in questa prima consegna.

- Struttura modulare.
- Database SQLite.
- Migrazioni.
- Repository finanziario base.
- Dashboard iniziale.
- Conti.
- Debiti.
- Rata manuale e rata automatica per debiti/mutui.
- Fidi con interesse annuo stimato e scadenza interessi.
- Scadenze.
- Ambito personale/agricolo e inclusione opzionale in dashboard.
- Tracciamento IVA base.
- Script Windows commentati.

## M0B - Modifica ed eliminazione record

Stato: completato.

- Tasto Modifica su Conti, Debiti e Scadenze.
- Tasto Elimina su Conti, Debiti e Scadenze.
- Selezione riga obbligatoria prima dell'azione.
- Conferma prima della cancellazione.
- Test automatici CRUD su conti, debiti e scadenze.

## M0C - Scadenze ricorrenti

Stato: completato.

- Campo ricorrenza sulle scadenze.
- Tasto Segna pagata nella pagina Scadenze.
- Generazione automatica della prossima scadenza ricorrente.
- Protezione contro doppia generazione della stessa ricorrenza.
- Indicatore operativo "oggi / domani / tra X g / scaduta da X g".
- Test automatici su ricorrenze e pagamento scadenze.

## M0D - Database demo pieno

Stato: completato.

- Script Python per generare un database dimostrativo.
- Script PowerShell per creare o attivare il database demo.
- Conti personali e agricoli, inclusi ed esclusi dalla dashboard.
- Movimenti personali e agricoli con IVA.
- Debiti manuali, debiti con rata automatica e fido agricolo.
- Scadenze aperte, pagate, ricorrenti e non ricorrenti.
- Test automatico sul contenuto rappresentativo del database demo.

## M0E - Dashboard filtrabile e IVA operativa

Stato: completato.

- Filtro dashboard: attuale, solo personale, solo agricolo, tutto.
- Vista agricola che mostra anche conti/scadenze esclusi dalla dashboard attuale.
- Card IVA vendite, IVA acquisti/previste e saldo IVA operativo.
- Test automatici su filtri dashboard e riepilogo IVA.

## M0F - Pagamento reale scadenze

Stato: completato.

- Tab Scadenze separate in `Da pagare` e `Gia pagate`.
- Campo conto pagamento nel dialog scadenza.
- Tasto Segna pagata sposta la scadenza tra le gia pagate.
- Se la scadenza ha un conto collegato, viene creato un movimento di uscita.
- Il saldo del conto viene aggiornato automaticamente.
- Collegamento tra scadenza pagata e movimento generato.
- Protezione contro doppi movimenti e doppie ricorrenze.
- Box bianco standard delle tabelle nascosto.
- Test automatici portati a 14 controlli.

## M0G - Pagamenti guidati e movimenti dashboard

Stato: completato.

- Dashboard con tabella `Ultimi movimenti`.
- Entrate evidenziate in verde e uscite in rosso scuro.
- Corner/header tabelle coerenti col tema scuro.
- Pagamento scadenze con conto confermabile o modificabile al momento del pagamento.
- Conto previsto copiato sulle ricorrenze successive.
- Avviso saldo insufficiente con conferma esplicita, cambio conto o annullamento.
- Pagamento debiti con importo libero, conto selezionabile e movimento automatico.
- Riduzione automatica del capitale residuo del debito.
- Chiusura automatica del debito quando il residuo arriva a zero.
- Test automatici portati a 16 controlli.

## M0H - Movimenti completi base

Stato: completato.

- Pagina `Movimenti` nella navigazione principale.
- Inserimento manuale di entrate e uscite.
- Normalizzazione automatica del segno: entrate positive, uscite negative.
- Aggiornamento automatico del saldo conto dopo il movimento.
- Filtri movimenti per tipo e conto.
- Storico con conto, origine, ambito e tag.
- Test automatici portati a 18 controlli.

## M0I - Correzione movimenti manuali

Stato: completato.

- Modifica dei movimenti manuali dalla pagina `Movimenti`.
- Eliminazione dei movimenti manuali con conferma utente.
- Ricalcolo saldo se cambia importo, tipo o conto.
- Storno automatico del vecchio movimento prima di applicare quello corretto.
- Blocco modifica/eliminazione diretta per movimenti generati da scadenze o debiti.
- Test automatici portati a 22 controlli.

## M0J - Categorie operative base

Stato: completato.

- Filtro categoria nella pagina `Movimenti`.
- Colonna categoria nello storico movimenti.
- Categoria selezionabile quando si crea o modifica un movimento manuale.
- Categoria visibile e modificabile anche nelle scadenze.
- Dashboard `Ultimi movimenti` con categoria esposta.
- Test automatici portati a 24 controlli.

## M0K - Gestione categorie

Stato: completato.

- Pagina `Categorie` nella navigazione principale.
- Creazione categorie da UI.
- Modifica macro e sotto-categoria da UI.
- Disattivazione categorie senza cancellare lo storico contabile.
- Categorie disattivate escluse dalle nuove scelte operative.
- Categorie storiche ancora visibili nei movimenti gia registrati.
- Migrazione `005_category_management.sql`.
- Test automatici portati a 26 controlli.

## M1 - Dashboard seria

Obiettivo: trasformare la dashboard nel centro decisionale dell'app.

- Grafico liquidita prevista a 12 mesi.
- Card rischio liquidita.
- Evidenza scadenze critiche.
- Vista separata 7 giorni / 30 giorni / 12 mesi.

## M2 - Movimenti completi

- Filtri per data.
- Trasferimenti tra conti.
- Esportazione movimenti filtrati.

## M3 - Debiti e piano di risparmio

- Piano rate automatico.
- Registrazione rata pagata.
- Simulazione rientro anticipato.
- Confronto: piano attuale vs piano con risparmio mensile.

## M4 - Fidi e interessi

- Schermata dedicata alle linee di credito.
- Fido usato, residuo e limite.
- Storico interessi pagati.
- Avvisi se il costo del fido diventa alto.

## M4B - Gestione agricola e IVA

- Categorie agricole editabili.
- Registro movimenti agricoli.
- Report IVA per periodo.
- Separazione personale/agricolo nei report.

## M5 - Investimenti e PAC

- Conto titoli.
- Asset.
- Acquisti e vendite.
- PMA.
- PAC e simulazione crescita.

## M6 - Distribuzione

- Build EXE stabile.
- Installer Windows.
- Backup database.
- Export CSV/XLSX.
