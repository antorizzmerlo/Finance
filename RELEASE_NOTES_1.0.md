# Note di rilascio 1.0.0

La release 1.0 conclude la specifica funzionale desktop local-first.

## Novita rispetto alla M14

- filtri movimenti per data e ambito;
- trasferimenti atomici tra conti;
- grafico della liquidita prevista a dodici mesi;
- patrimonio netto comprensivo degli investimenti;
- piani di ammortamento e simulazione rientro anticipato;
- proiezioni fido con formula giorni/365;
- investimenti con PMA, plus/minusvalenza e dividendi;
- PAC con versamenti e simulazioni;
- report completi, CSV e XLSX;
- backup automatico/manuale e ripristino validato;
- profili locali isolati e password PBKDF2;
- avvio tramite CMD senza problemi di Execution Policy;
- build PyInstaller e progetto installer Inno Setup;
- suite portata a 41 controlli sul PC Windows completo.

## Compatibilita dati

Le migrazioni 007–009 aggiornano automaticamente un database M14. Il primo
profilo locale mantiene `gestionale_v3.db`; nessuna importazione manuale e
necessaria.
