# Roadmap Gestionale Finanziario v3

## Stato release

La roadmap funzionale v3 e conclusa con la release **1.0.0**.

| Blocco | Stato | Contenuto |
|---|---|---|
| Base locale | Completato | PySide6, SQLite, migrazioni, tema moderno, demo |
| Dashboard | Completato | KPI, 7/30/365 giorni, IVA, investimenti, curva liquidita |
| Conti e movimenti | Completato | CRUD, filtri, categorie, trasferimenti atomici |
| Analisi e budget | Completato | Analisi periodo/categoria e budget mensili |
| Scadenze | Completato | Ricorrenze, pagamento guidato, storico pagate |
| Debiti e mutui | Completato | Rate, pagamenti, ammortamento, rientro anticipato |
| Fidi | Completato | Limite/usato/residuo, interessi per giorni effettivi |
| Agricolo e IVA | Completato | Ambiti separati, dashboard selettiva, report IVA |
| Investimenti | Completato | Broker, asset, PMA, vendite, plusvalenze, dividendi |
| PAC | Completato | Piani, versamenti, simulazione composta |
| Report/export | Completato | CSV italiano, XLSX multi-foglio, report completi |
| Sicurezza dati | Completato | Profili PBKDF2, database isolati, backup/ripristino |
| Distribuzione | Completato | PyInstaller, file CMD, script Inno Setup |
| Qualita | Completato | 41 test, build bloccata se i test falliscono |

## Cronologia milestone

- M0–M6: conti, debiti, fidi, agricolo/IVA, scadenze e demo.
- M7–M10: pagamenti guidati e movimenti completi/modificabili.
- M11–M14: categorie, analisi e budget mensili.
- M15: trasferimenti e filtri completi.
- M16: piani debito, rientro anticipato e interessi fido.
- M17: investimenti e PAC.
- M18: report, CSV/XLSX, backup e ripristino.
- M19: profili locali, packaging Windows e release 1.0.

## Evoluzioni escluse dalla v1.0

Non sono bug o lavori incompleti: sono possibili prodotti successivi.

- sincronizzazione cloud e app mobile;
- import automatico dagli istituti bancari;
- prezzi di mercato in tempo reale;
- contablita fiscale certificata;
- collaborazione simultanea multi-PC.
