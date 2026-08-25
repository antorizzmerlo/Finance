r"""Crea un database dimostrativo pieno per provare subito l'app.

Uso tipico:
    python .\scripts\seed_demo_db.py
    python .\scripts\seed_demo_db.py --activate

Con --activate il database demo viene copiato su gestionale_v3.db dopo backup
del database esistente.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from core.models import Account, Debt, MonthlyBudget, ScheduleItem, Transaction  # noqa: E402
from data.database import Database  # noqa: E402
from data.repositories.finance_repository import FinanceRepository  # noqa: E402
from data.repositories.investment_repository import InvestmentRepository  # noqa: E402
from features.investments.models import Asset, Broker, InvestmentOperation, PacPayment, PacPlan  # noqa: E402
from features.planning.service import PlanningService  # noqa: E402


DEMO_DB_PATH = PROJECT_ROOT / "gestionale_v3_demo.db"
ACTIVE_DB_PATH = PROJECT_ROOT / "gestionale_v3.db"
MIGRATIONS_PATH = PROJECT_ROOT / "data" / "migrations"


def create_demo_database(db_path: Path = DEMO_DB_PATH, today: date | None = None) -> Path:
    """Rigenera il database demo e restituisce il percorso creato."""

    reference_date = today or date.today()
    if db_path.exists():
        db_path.unlink()

    database = Database(db_path=db_path, migrations_path=MIGRATIONS_PATH)
    database.apply_migrations()
    conn = database.connect()
    repo = FinanceRepository(conn)
    investments = InvestmentRepository(conn)
    planning = PlanningService(conn, repo)

    try:
        repo.seed_default_categories()

        accounts = _create_accounts(repo)
        categories = _category_ids(repo)
        _create_transactions(repo, accounts, categories, reference_date)
        _create_budgets(repo, categories, reference_date)
        _create_debts(repo, accounts, reference_date)
        _create_schedules(repo, accounts, categories, reference_date)
        _create_investments(investments, reference_date)
        _create_plans(repo, planning, reference_date)
    finally:
        conn.close()

    return db_path


def activate_demo_database(demo_path: Path = DEMO_DB_PATH) -> Path:
    """Sostituisce il database attivo con quello demo, salvando un backup."""

    if not demo_path.exists():
        raise FileNotFoundError(f"Database demo non trovato: {demo_path}")

    if ACTIVE_DB_PATH.exists():
        backup_path = PROJECT_ROOT / f"gestionale_v3_backup_{date.today().isoformat()}.db"
        counter = 1
        while backup_path.exists():
            backup_path = PROJECT_ROOT / (
                f"gestionale_v3_backup_{date.today().isoformat()}_{counter}.db"
            )
            counter += 1
        shutil.copy2(ACTIVE_DB_PATH, backup_path)

    shutil.copy2(demo_path, ACTIVE_DB_PATH)
    return ACTIVE_DB_PATH


def _create_accounts(repo: FinanceRepository) -> dict[str, int]:
    account_specs = [
        Account(
            id=None,
            nome="Conto principale personale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("3200"),
            saldo_corrente=Decimal("3200"),
            note="Conto usato per stipendio e spese principali.",
        ),
        Account(
            id=None,
            nome="Contanti",
            tipo="cassa",
            saldo_iniziale=Decimal("280"),
            saldo_corrente=Decimal("280"),
        ),
        Account(
            id=None,
            nome="Carta credito",
            tipo="carta",
            saldo_iniziale=Decimal("-420"),
            saldo_corrente=Decimal("-420"),
            note="Saldo negativo dimostrativo.",
        ),
        Account(
            id=None,
            nome="Conto agricolo incluso",
            tipo="agricolo",
            saldo_iniziale=Decimal("7600"),
            saldo_corrente=Decimal("7600"),
            ambito="agricolo",
            includi_dashboard=True,
            iva_attiva=True,
            note="Entra nella dashboard.",
        ),
        Account(
            id=None,
            nome="Conto agricolo escluso",
            tipo="agricolo",
            saldo_iniziale=Decimal("2400"),
            saldo_corrente=Decimal("2400"),
            ambito="agricolo",
            includi_dashboard=False,
            iva_attiva=True,
            note="Non entra nella dashboard.",
        ),
    ]
    return {account.nome: repo.create_account(account) for account in account_specs}


def _category_ids(repo: FinanceRepository) -> dict[tuple[str, str], int]:
    return {(category.macro, category.sotto): int(category.id) for category in repo.list_categories()}


def _create_transactions(
    repo: FinanceRepository,
    accounts: dict[str, int],
    categories: dict[tuple[str, str], int],
    today: date,
) -> None:
    transactions = [
        Transaction(
            id=None,
            data=today - timedelta(days=7),
            account_id=accounts["Conto principale personale"],
            importo=Decimal("1850"),
            tipo="entrata",
            category_id=categories[("Reddito", "Stipendio")],
            descrizione="Stipendio mese corrente",
        ),
        Transaction(
            id=None,
            data=today - timedelta(days=5),
            account_id=accounts["Conto principale personale"],
            importo=Decimal("-62.50"),
            tipo="uscita",
            category_id=categories[("Casa", "Bollette")],
            descrizione="Bolletta energia",
        ),
        Transaction(
            id=None,
            data=today - timedelta(days=3),
            account_id=accounts["Conto agricolo incluso"],
            importo=Decimal("-366"),
            tipo="uscita",
            category_id=categories[("Agricoltura", "Carburante")],
            descrizione="Gasolio agricolo con IVA",
            tags="iva;gasolio",
            ambito="agricolo",
            imponibile=Decimal("300"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("66"),
        ),
        Transaction(
            id=None,
            data=today - timedelta(days=2),
            account_id=accounts["Conto agricolo incluso"],
            importo=Decimal("1220"),
            tipo="entrata",
            category_id=categories[("Agricoltura", "Fatture fornitori")],
            descrizione="Incasso fattura agricola con IVA",
            tags="iva;fattura",
            ambito="agricolo",
            imponibile=Decimal("1000"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("220"),
        ),
    ]
    for transaction in transactions:
        repo.create_transaction(transaction)


def _create_budgets(
    repo: FinanceRepository,
    categories: dict[tuple[str, str], int],
    today: date,
) -> None:
    budgets = [
        MonthlyBudget(
            id=None,
            anno=today.year,
            mese=today.month,
            category_id=categories[("Casa", "Bollette")],
            importo_previsto=Decimal("180"),
            ambito="personale",
            note="Limite mensile utenze domestiche.",
        ),
        MonthlyBudget(
            id=None,
            anno=today.year,
            mese=today.month,
            category_id=categories[("Agricoltura", "Carburante")],
            importo_previsto=Decimal("300"),
            ambito="agricolo",
            note="Esempio sforato dal gasolio demo.",
        ),
        MonthlyBudget(
            id=None,
            anno=today.year,
            mese=today.month,
            category_id=categories[("Agricoltura", "Manutenzione")],
            importo_previsto=Decimal("700"),
            ambito="agricolo",
            note="Margine per manutenzioni ordinarie.",
        ),
    ]
    for budget in budgets:
        repo.create_monthly_budget(budget)


def _create_debts(repo: FinanceRepository, accounts: dict[str, int], today: date) -> None:
    debts = [
        Debt(
            id=None,
            nome="Finanziamento auto",
            creditore="Banca Demo",
            capitale_iniziale=Decimal("14500"),
            capitale_residuo=Decimal("9800"),
            tasso_annuo=Decimal("6.2"),
            rata=Decimal("315"),
            frequenza="mensile",
            data_inizio=today.replace(day=1),
            data_fine_prevista=None,
            account_id=accounts["Conto principale personale"],
            modalita_rata="manuale",
            prossima_scadenza=today + timedelta(days=12),
            crea_scadenza_automatica=True,
        ),
        Debt(
            id=None,
            nome="Prestito attrezzatura agricola",
            creditore="Credito Agricolo Demo",
            capitale_iniziale=Decimal("18000"),
            capitale_residuo=Decimal("18000"),
            tasso_annuo=Decimal("5.1"),
            rata=Decimal("0"),
            frequenza="mensile",
            data_inizio=today.replace(day=1),
            data_fine_prevista=None,
            account_id=accounts["Conto agricolo incluso"],
            modalita_rata="automatica",
            durata_mesi=48,
            prossima_scadenza=today + timedelta(days=20),
            crea_scadenza_automatica=True,
            ambito="agricolo",
        ),
        Debt(
            id=None,
            nome="Fido conto agricolo",
            creditore="Banca Demo",
            capitale_iniziale=Decimal("8000"),
            capitale_residuo=Decimal("3500"),
            tasso_annuo=Decimal("9.5"),
            rata=Decimal("0"),
            frequenza="mensile",
            data_inizio=today.replace(day=1),
            data_fine_prevista=None,
            account_id=accounts["Conto agricolo incluso"],
            tipo_debito="fido",
            limite_fido=Decimal("8000"),
            frequenza_interessi="trimestrale",
            prossima_scadenza=today + timedelta(days=25),
            crea_scadenza_automatica=True,
            ambito="agricolo",
        ),
        Debt(
            id=None,
            nome="Prestito familiare senza interessi",
            creditore="Famiglia",
            capitale_iniziale=Decimal("2500"),
            capitale_residuo=Decimal("1800"),
            tasso_annuo=Decimal("0"),
            rata=Decimal("150"),
            frequenza="mensile",
            data_inizio=today.replace(day=1),
            data_fine_prevista=None,
            account_id=None,
            modalita_rata="manuale",
            note="Esempio di debito senza tasso.",
        ),
    ]
    for debt in debts:
        repo.create_debt(debt)


def _create_schedules(
    repo: FinanceRepository,
    accounts: dict[str, int],
    categories: dict[tuple[str, str], int],
    today: date,
) -> None:
    schedules = [
        ScheduleItem(
            id=None,
            descrizione="Affitto garage",
            importo=Decimal("120"),
            data_scadenza=today + timedelta(days=1),
            stato="aperta",
            priorita="alta",
            category_id=categories[("Casa", "Bollette")],
            account_id=accounts["Conto principale personale"],
            ricorrenza="mensile",
        ),
        ScheduleItem(
            id=None,
            descrizione="Assicurazione mezzo agricolo",
            importo=Decimal("480"),
            data_scadenza=today + timedelta(days=9),
            stato="aperta",
            priorita="alta",
            category_id=categories[("Agricoltura", "Manutenzione")],
            account_id=accounts["Conto agricolo incluso"],
            ricorrenza="annuale",
            ambito="agricolo",
            includi_dashboard=True,
        ),
        ScheduleItem(
            id=None,
            descrizione="Fattura officina agricola esclusa dashboard",
            importo=Decimal("610"),
            data_scadenza=today + timedelta(days=16),
            stato="aperta",
            priorita="media",
            category_id=categories[("Agricoltura", "Fatture fornitori")],
            account_id=accounts["Conto agricolo escluso"],
            ricorrenza="nessuna",
            ambito="agricolo",
            includi_dashboard=False,
            imponibile=Decimal("500"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("110"),
        ),
        ScheduleItem(
            id=None,
            descrizione="IVA agricola trimestrale",
            importo=Decimal("720"),
            data_scadenza=today + timedelta(days=34),
            stato="aperta",
            priorita="alta",
            category_id=categories[("Agricoltura", "IVA")],
            account_id=accounts["Conto agricolo incluso"],
            ricorrenza="trimestrale",
            ambito="agricolo",
            includi_dashboard=True,
        ),
    ]
    for schedule in schedules:
        repo.create_schedule_item(schedule)

    paid_demo_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Scadenza gia pagata demo",
            importo=Decimal("95"),
            data_scadenza=today - timedelta(days=4),
            stato="aperta",
            priorita="bassa",
            category_id=categories[("Casa", "Bollette")],
            account_id=accounts["Conto principale personale"],
            ricorrenza="nessuna",
        )
    )
    repo.mark_schedule_paid(paid_demo_id)


def _create_investments(repo: InvestmentRepository, today: date) -> None:
    broker_id = repo.create_broker(
        Broker(None, "Broker Demo", Decimal("5000"), "Conto titoli dimostrativo")
    )
    etf_id = repo.create_asset(
        Asset(None, "VWCE", "ETF globale dimostrativo", "ETF", prezzo_corrente=Decimal("128.50"))
    )
    bond_id = repo.create_asset(
        Asset(None, "BTP-DEMO", "Titolo di Stato dimostrativo", "Obbligazione", prezzo_corrente=Decimal("101.20"))
    )
    repo.register_operation(
        InvestmentOperation(None, today - timedelta(days=180), broker_id, etf_id, "acquisto", Decimal("12"), Decimal("105"), Decimal("4.90"))
    )
    repo.register_operation(
        InvestmentOperation(None, today - timedelta(days=80), broker_id, etf_id, "acquisto", Decimal("8"), Decimal("118"), Decimal("4.90"))
    )
    repo.register_operation(
        InvestmentOperation(None, today - timedelta(days=30), broker_id, bond_id, "acquisto", Decimal("10"), Decimal("98.50"), Decimal("3"))
    )
    repo.register_operation(
        InvestmentOperation(None, today - timedelta(days=10), broker_id, etf_id, "dividendo", Decimal("0"), Decimal("0"), importo=Decimal("24.60"))
    )
    pac_id = repo.create_pac(
        PacPlan(None, "PAC globale", broker_id, etf_id, Decimal("250"), "mensile", today.replace(day=1), Decimal("6"))
    )
    for months_ago in range(3, -1, -1):
        payment_date = today - timedelta(days=30 * months_ago)
        repo.register_pac_payment(PacPayment(None, pac_id, payment_date, Decimal("250"), "Versamento demo"))


def _create_plans(repo: FinanceRepository, planning: PlanningService, today: date) -> None:
    for debt in repo.list_debts():
        if debt.id is None:
            continue
        if debt.tipo_debito == "fido":
            planning.register_credit_interest_estimate(debt.id, today, today + timedelta(days=29))
        else:
            planning.save_amortization_plan(debt.id)


def main() -> int:
    parser = argparse.ArgumentParser(description="Crea il database demo del gestionale.")
    parser.add_argument(
        "--activate",
        action="store_true",
        help="Copia il database demo su gestionale_v3.db dopo averlo creato.",
    )
    args = parser.parse_args()

    demo_path = create_demo_database()
    print(f"Database demo creato: {demo_path}")

    if args.activate:
        active_path = activate_demo_database(demo_path)
        print(f"Database demo attivato: {active_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
