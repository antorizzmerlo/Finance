# Gestionale Finanziario Pro (Personale & P.IVA Agricola)

Applicazione desktop locale sviluppata in Python con framework grafico **PyQt5** e motore di persistenza **SQLite**. Progettata per offrire una dashboard unificata di controllo finanziario, scadenze, fidi bancari e rateizzazione debiti/mutui, con particolare attenzione alle specificità contabili della Partita IVA agricola (gestione separata imponibile/IVA).

---

## Caratteristiche Principali

- **Dashboard Panoramica (KPI Cards):** Visualizzazione immediata di entrate/uscite personali, utile di cassa agricolo, posizione IVA (credito/debito), fidi disponibili, stima degli interessi passivi e proiezioni di spesa a breve/medio/lungo termine.
- **Gestione Finanza Personale:** Monitoraggio di flussi di cassa in entrata e uscita con categorie predefinite (Casa, Spesa, Auto, Mutui, Fidi, ecc.).
- **Partita IVA Agricola:** Registrazione mirata di costi e ricavi aziendali con calcolo automatico dell'IVA a debito e a credito.
- **Scadenze e Spese Future:** Sistema di allerta cronologico per pagamenti imminenti con opzione di marcatura "Pagato".
- **Fidi & Interessi Passivi:** Monitoraggio dei limiti di fido concessi, importi utilizzati e stima automatica degli interessi passivi annui basati sul tasso impostato.
- **Mutui & Debiti:** Inserimento di finanziamenti con calcolo automatico o personalizzato della rata mensile e **generazione automatica transazionale** delle scadenze nel calendario dei pagamenti.

---

## Requisiti di Sistema

- Python 3.8 o superiore.
- Libreria PyQt5.

### Installazione delle dipendenze
Eseguire nel terminale:
```bash
pip install PyQt5

Esempi di Utilizzo
1. Avvio dell'Applicazione
Assicurarsi di avere installato PyQt5, posizionarsi nella cartella dello script ed eseguirlo con Python:

Bash
python app_gui.py
(All'avvio verrà creato automaticamente il file di database locale finanze.db nella stessa cartella).

2. Registrazione di un Movimento Personale
Navigare sulla scheda 👤 Personale.

Compilare la data nel formato AAAA-MM-GG.

Selezionare la categoria (es. Alimentari/Spesa) e il tipo (uscita).

Inserire l'importo numerico (es. 45.50) e una descrizione opzionale.

Cliccare su Registra Movimento Personale. La dashboard si aggiornerà istantaneamente.

3. Gestione di un Mutuo con Generazione Automatica delle Rate
Navigare sulla scheda 📉 Mutui & Debiti.

Inserire il nome del debito (es. Mutuo Trattore).

Scegliere l'ambito (agricolo o personale).

Inserire il Capitale Iniziale (es. 20000.00) e gli Interessi Totali stimati (es. 1500.00).

Indicare il Numero di Rate (es. 12). Lasciare vuoto il campo "Rata Mensile" per consentire al sistema di calcolarla automaticamente dividendo il totale per il numero di rate.

Inserire la data di inizio della prima rata (es. 2026-09-01).

Cliccare su Registra Debito e Genera Scadenze. Il sistema creerà il record del debito e popolerà automaticamente la sezione ⏰ Scadenze con tutte le rate mensili successive.