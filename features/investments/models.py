"""Modelli indipendenti da UI e database per investimenti e PAC."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class Broker:
    id: Optional[int]
    nome: str
    liquidita: Decimal = Decimal("0")
    note: str = ""
    attivo: bool = True


@dataclass(frozen=True)
class Asset:
    id: Optional[int]
    simbolo: str
    nome: str
    tipo: str
    valuta: str = "EUR"
    prezzo_corrente: Decimal = Decimal("0")
    attivo: bool = True


@dataclass(frozen=True)
class InvestmentOperation:
    id: Optional[int]
    data: date
    broker_id: int
    asset_id: int
    tipo: str
    quantita: Decimal
    prezzo: Decimal
    commissioni: Decimal = Decimal("0")
    importo: Decimal = Decimal("0")
    plusvalenza: Decimal = Decimal("0")
    note: str = ""


@dataclass(frozen=True)
class Position:
    broker_id: int
    broker: str
    asset_id: int
    simbolo: str
    nome: str
    quantita: Decimal
    pma: Decimal
    prezzo_corrente: Decimal
    valore: Decimal
    capitale_investito: Decimal
    risultato: Decimal


@dataclass(frozen=True)
class PacPlan:
    id: Optional[int]
    nome: str
    broker_id: int
    asset_id: int
    importo_periodico: Decimal
    frequenza: str
    data_inizio: date
    rendimento_atteso: Decimal = Decimal("0")
    attivo: bool = True


@dataclass(frozen=True)
class PacPayment:
    id: Optional[int]
    pac_id: int
    data: date
    importo: Decimal
    note: str = ""


@dataclass(frozen=True)
class PacProjection:
    mesi: int
    capitale_versato: Decimal
    valore_stimato: Decimal
    rendimento_stimato: Decimal
