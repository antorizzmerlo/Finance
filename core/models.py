"""Modelli dati principali della v3.

I modelli sono semplici dataclass: non dipendono da SQLite e non dipendono dalla UI.
Questo rende il nucleo facile da testare e da capire.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional


Money = Decimal


@dataclass(frozen=True)
class Account:
    """Conto finanziario: banca, contanti, carta, agricolo o investimento."""

    id: Optional[int]
    nome: str
    tipo: str
    saldo_iniziale: Money
    saldo_corrente: Money
    valuta: str = "EUR"
    attivo: bool = True
    note: str = ""
    ambito: str = "personale"
    includi_dashboard: bool = True
    iva_attiva: bool = False


@dataclass(frozen=True)
class Category:
    """Categoria a due livelli, ad esempio Casa / Mutuo."""

    id: Optional[int]
    macro: str
    sotto: str
    attivo: bool = True


@dataclass(frozen=True)
class Transaction:
    """Movimento registrato su un conto."""

    id: Optional[int]
    data: date
    account_id: int
    importo: Money
    tipo: str
    category_id: Optional[int]
    descrizione: str
    tags: str = ""
    origine: str = "manuale"
    ambito: str = "personale"
    imponibile: Optional[Money] = None
    iva_aliquota: Decimal = Decimal("0")
    iva_importo: Money = Decimal("0")


@dataclass(frozen=True)
class Debt:
    """Debito, mutuo o finanziamento con piano di rientro."""

    id: Optional[int]
    nome: str
    creditore: str
    capitale_iniziale: Money
    capitale_residuo: Money
    tasso_annuo: Decimal
    rata: Money
    frequenza: str
    data_inizio: date
    data_fine_prevista: Optional[date]
    account_id: Optional[int]
    stato: str = "attivo"
    note: str = ""
    tipo_debito: str = "debito"
    modalita_rata: str = "manuale"
    durata_mesi: Optional[int] = None
    limite_fido: Optional[Money] = None
    frequenza_interessi: str = "mensile"
    prossima_scadenza: Optional[date] = None
    crea_scadenza_automatica: bool = False
    ambito: str = "personale"


@dataclass(frozen=True)
class ScheduleItem:
    """Scadenza futura: bolletta, rata manuale, tassa o pagamento previsto."""

    id: Optional[int]
    descrizione: str
    importo: Money
    data_scadenza: date
    stato: str
    priorita: str
    category_id: Optional[int]
    account_id: Optional[int]
    ricorrenza: str = "nessuna"
    ambito: str = "personale"
    includi_dashboard: bool = True
    imponibile: Optional[Money] = None
    iva_aliquota: Decimal = Decimal("0")
    iva_importo: Money = Decimal("0")
    generated_from_id: Optional[int] = None
    generated_next_id: Optional[int] = None
    payment_transaction_id: Optional[int] = None


@dataclass(frozen=True)
class DashboardSnapshot:
    """Numeri principali mostrati nella dashboard."""

    liquidita: Money
    debiti_residui: Money
    patrimonio_netto: Money
    uscite_7_giorni: Money
    uscite_30_giorni: Money
    uscite_12_mesi: Money
    interessi_annui_stimati: Money
    saldo_minimo_30_giorni: Money


@dataclass(frozen=True)
class VatSummary:
    """Riepilogo IVA operativo per movimenti e scadenze previste."""

    iva_vendite: Money
    iva_acquisti: Money
    saldo_iva: Money
    imponibile_vendite: Money
    imponibile_acquisti: Money
    movimenti_considerati: int
    scadenze_considerate: int


@dataclass(frozen=True)
class CategoryPeriodSummary:
    """Riepilogo entrate/uscite aggregato per categoria in un periodo."""

    category_id: Optional[int]
    categoria: str
    entrate: Money
    uscite: Money
    netto: Money
    movimenti: int


@dataclass(frozen=True)
class MonthlyBudget:
    """Budget mensile assegnato a una categoria e a un ambito."""

    id: Optional[int]
    anno: int
    mese: int
    category_id: int
    importo_previsto: Money
    ambito: str = "personale"
    note: str = ""


@dataclass(frozen=True)
class BudgetProgress:
    """Avanzamento reale di un budget mensile."""

    budget_id: int
    anno: int
    mese: int
    category_id: int
    categoria: str
    ambito: str
    importo_previsto: Money
    speso: Money
    residuo: Money
    percentuale: Decimal
    note: str = ""
