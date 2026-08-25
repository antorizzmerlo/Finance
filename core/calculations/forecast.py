"""Calcoli previsionali della dashboard."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, List

from core.models import Account, DashboardSnapshot, Debt, ScheduleItem, Transaction, VatSummary


def build_dashboard_snapshot(
    accounts: Iterable[Account],
    debts: Iterable[Debt],
    schedules: Iterable[ScheduleItem],
    today: date,
    scope: str = "dashboard",
) -> DashboardSnapshot:
    """Calcola i KPI principali della dashboard.

    Le scadenze contano come uscite future se sono ancora aperte.
    I debiti contribuiscono al debito residuo e alla stima interessi annui.
    """

    account_list = list(accounts)
    included_account_ids = {
        int(account.id)
        for account in account_list
        if account.id is not None and account.attivo and account.includi_dashboard
    }
    account_list = _filter_accounts(account_list, scope)
    debt_list = _filter_debts(list(debts), scope, included_account_ids)
    schedule_list = [
        item
        for item in _filter_schedules(list(schedules), scope, included_account_ids)
        if item.stato == "aperta"
    ]

    liquidita = sum((a.saldo_corrente for a in account_list if a.attivo), Decimal("0"))
    debiti_residui = sum((d.capitale_residuo for d in debt_list), Decimal("0"))
    interessi_annui = sum(
        (d.capitale_residuo * d.tasso_annuo / Decimal("100") for d in debt_list),
        Decimal("0"),
    )

    uscite_7 = _sum_schedules_until(schedule_list, today + timedelta(days=7))
    uscite_30 = _sum_schedules_until(schedule_list, today + timedelta(days=30))
    uscite_365 = _sum_schedules_until(schedule_list, today + timedelta(days=365))

    patrimonio_netto = liquidita - debiti_residui
    saldo_minimo_30 = calculate_minimum_projected_balance(liquidita, schedule_list, today, 30)

    return DashboardSnapshot(
        liquidita=liquidita,
        debiti_residui=debiti_residui,
        patrimonio_netto=patrimonio_netto,
        uscite_7_giorni=uscite_7,
        uscite_30_giorni=uscite_30,
        uscite_12_mesi=uscite_365,
        interessi_annui_stimati=interessi_annui,
        saldo_minimo_30_giorni=saldo_minimo_30,
    )


def calculate_minimum_projected_balance(
    saldo_iniziale: Decimal,
    schedules: Iterable[ScheduleItem],
    today: date,
    days: int,
) -> Decimal:
    """Stima il saldo minimo futuro sottraendo le scadenze aperte in ordine data."""

    saldo = saldo_iniziale
    saldo_minimo = saldo_iniziale
    end_date = today + timedelta(days=days)

    ordered = sorted(
        (
            item
            for item in schedules
            if item.stato == "aperta"
            and today <= item.data_scadenza <= end_date
        ),
        key=lambda item: item.data_scadenza,
    )

    for item in ordered:
        saldo -= item.importo
        saldo_minimo = min(saldo_minimo, saldo)

    return saldo_minimo


def build_liquidity_curve(
    saldo_iniziale: Decimal,
    schedules: Iterable[ScheduleItem],
    today: date,
    days: int = 365,
) -> List[tuple[date, Decimal]]:
    """Crea una curva semplice data/saldo per grafici futuri."""

    curve: List[tuple[date, Decimal]] = []
    saldo = saldo_iniziale
    open_items = sorted(
        (item for item in schedules if item.stato == "aperta"),
        key=lambda item: item.data_scadenza,
    )
    index = 0

    for offset in range(days + 1):
        current = today + timedelta(days=offset)
        while index < len(open_items) and open_items[index].data_scadenza == current:
            saldo -= open_items[index].importo
            index += 1
        curve.append((current, saldo))

    return curve


def build_vat_summary(
    transactions: Iterable[Transaction],
    schedules: Iterable[ScheduleItem],
    scope: str = "agricolo",
) -> VatSummary:
    """Calcola un riepilogo IVA operativo.

    Le entrate sono trattate come IVA vendite. Le uscite e le scadenze aperte
    sono trattate come IVA acquisti/costi previsti.
    """

    transaction_list = [
        transaction
        for transaction in transactions
        if transaction.iva_importo != Decimal("0") and _matches_scope(transaction.ambito, scope)
    ]
    schedule_list = [
        item
        for item in schedules
        if item.stato == "aperta"
        and item.iva_importo != Decimal("0")
        and _matches_scope(item.ambito, scope)
    ]

    iva_vendite = Decimal("0")
    iva_acquisti = Decimal("0")
    imponibile_vendite = Decimal("0")
    imponibile_acquisti = Decimal("0")

    for transaction in transaction_list:
        imponibile = transaction.imponibile or Decimal("0")
        if transaction.importo >= 0:
            iva_vendite += transaction.iva_importo
            imponibile_vendite += imponibile
        else:
            iva_acquisti += transaction.iva_importo
            imponibile_acquisti += imponibile

    for item in schedule_list:
        iva_acquisti += item.iva_importo
        imponibile_acquisti += item.imponibile or Decimal("0")

    return VatSummary(
        iva_vendite=iva_vendite,
        iva_acquisti=iva_acquisti,
        saldo_iva=iva_vendite - iva_acquisti,
        imponibile_vendite=imponibile_vendite,
        imponibile_acquisti=imponibile_acquisti,
        movimenti_considerati=len(transaction_list),
        scadenze_considerate=len(schedule_list),
    )


def _sum_schedules_until(schedules: Iterable[ScheduleItem], until: date) -> Decimal:
    """Somma le scadenze aperte fino a una data inclusa."""

    return sum(
        (
            item.importo
            for item in schedules
            if item.data_scadenza <= until
        ),
        Decimal("0"),
    )


def _filter_accounts(accounts: list[Account], scope: str) -> list[Account]:
    if scope == "personale":
        return [account for account in accounts if account.attivo and account.ambito == "personale"]
    if scope == "agricolo":
        return [account for account in accounts if account.attivo and account.ambito == "agricolo"]
    if scope == "tutto":
        return [account for account in accounts if account.attivo]
    return [account for account in accounts if account.attivo and account.includi_dashboard]


def _filter_debts(
    debts: list[Debt],
    scope: str,
    included_account_ids: set[int],
) -> list[Debt]:
    if scope == "personale":
        return [debt for debt in debts if debt.ambito == "personale"]
    if scope == "agricolo":
        return [debt for debt in debts if debt.ambito == "agricolo"]
    if scope == "tutto":
        return debts
    return [
        debt
        for debt in debts
        if debt.account_id is None or debt.account_id in included_account_ids
    ]


def _filter_schedules(
    schedules: list[ScheduleItem],
    scope: str,
    included_account_ids: set[int],
) -> list[ScheduleItem]:
    if scope == "personale":
        return [item for item in schedules if item.ambito == "personale"]
    if scope == "agricolo":
        return [item for item in schedules if item.ambito == "agricolo"]
    if scope == "tutto":
        return schedules
    return [
        item
        for item in schedules
        if item.includi_dashboard
        and (item.account_id is None or item.account_id in included_account_ids)
    ]


def _matches_scope(ambito: str, scope: str) -> bool:
    if scope in {"dashboard", "tutto"}:
        return True
    return ambito == scope
