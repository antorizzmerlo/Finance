"""Test del nucleo finanziario della v3."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from core.calculations.recurrence import next_due_date
from core.errors import ValidationError
from core.models import Account, Category, Debt, MonthlyBudget, ScheduleItem, Transaction
from data.database import Database
from data.auth import AuthService
from data.backup import BackupService
from data.repositories.finance_repository import FinanceRepository
from data.repositories.investment_repository import InvestmentRepository
from features.investments.models import Asset, Broker, InvestmentOperation, PacPlan
from features.planning.service import PlanningService
from features.reports.service import ReportService
from features.dashboard.service import DashboardService
from scripts.seed_demo_db import create_demo_database


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def build_repo(tmp_path) -> FinanceRepository:
    """Crea un repository SQLite temporaneo per i test."""

    db = Database(
        db_path=tmp_path / "test.db",
        migrations_path=PROJECT_ROOT / "data" / "migrations",
    )
    db.apply_migrations()
    return FinanceRepository(db.connect())


def test_account_and_transaction_update_balance(tmp_path) -> None:
    """Controlla che un movimento aggiorni correttamente il saldo del conto."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )

    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("-125.50"),
            tipo="uscita",
            category_id=None,
            descrizione="Pagamento rata",
        )
    )

    account = repo.get_account(account_id)
    assert account.saldo_corrente == Decimal("874.5")


def test_manual_transaction_normalizes_sign_from_type(tmp_path) -> None:
    """Controlla che entrate e uscite manuali abbiano segno coerente col tipo."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )

    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("100"),
            tipo="uscita",
            category_id=None,
            descrizione="Spesa manuale",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 11),
            account_id=account_id,
            importo=Decimal("-250"),
            tipo="entrata",
            category_id=None,
            descrizione="Entrata manuale",
        )
    )

    transactions = repo.list_transactions()
    assert transactions[0].importo == Decimal("250")
    assert transactions[0].tipo == "entrata"
    assert transactions[1].importo == Decimal("-100")
    assert transactions[1].tipo == "uscita"
    assert repo.get_account(account_id).saldo_corrente == Decimal("1150")


def test_transactions_can_be_filtered_by_type_and_account(tmp_path) -> None:
    """Controlla filtri movimenti per tipo e conto."""

    repo = build_repo(tmp_path)
    first_id = repo.create_account(
        Account(
            id=None,
            nome="Conto A",
            tipo="conto corrente",
            saldo_iniziale=Decimal("0"),
            saldo_corrente=Decimal("0"),
        )
    )
    second_id = repo.create_account(
        Account(
            id=None,
            nome="Conto B",
            tipo="conto corrente",
            saldo_iniziale=Decimal("0"),
            saldo_corrente=Decimal("0"),
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=first_id,
            importo=Decimal("100"),
            tipo="entrata",
            category_id=None,
            descrizione="Entrata A",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 11),
            account_id=first_id,
            importo=Decimal("40"),
            tipo="uscita",
            category_id=None,
            descrizione="Uscita A",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 12),
            account_id=second_id,
            importo=Decimal("60"),
            tipo="uscita",
            category_id=None,
            descrizione="Uscita B",
        )
    )

    assert [item.descrizione for item in repo.list_transactions(tipo="entrata")] == ["Entrata A"]
    assert [item.descrizione for item in repo.list_transactions(tipo="uscita")] == [
        "Uscita B",
        "Uscita A",
    ]
    assert [item.descrizione for item in repo.list_transactions(account_id=first_id)] == [
        "Uscita A",
        "Entrata A",
    ]


def test_transactions_can_be_filtered_by_category(tmp_path) -> None:
    """Controlla filtro movimenti per categoria."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    food_id = repo.create_category(Category(id=None, macro="Spese", sotto="Cibo"))
    fuel_id = repo.create_category(Category(id=None, macro="Auto", sotto="Carburante"))
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("30"),
            tipo="uscita",
            category_id=food_id,
            descrizione="Spesa supermercato",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 11),
            account_id=account_id,
            importo=Decimal("70"),
            tipo="uscita",
            category_id=fuel_id,
            descrizione="Rifornimento",
        )
    )

    assert [item.descrizione for item in repo.list_transactions(category_id=food_id)] == [
        "Spesa supermercato"
    ]
    assert [item.descrizione for item in repo.list_transactions(category_id=fuel_id)] == [
        "Rifornimento"
    ]


def test_category_period_summary_groups_income_and_expenses(tmp_path) -> None:
    """Controlla riepilogo periodo per categoria con entrate, uscite e netto."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("0"),
            saldo_corrente=Decimal("0"),
        )
    )
    salary_id = repo.create_category(Category(id=None, macro="Reddito", sotto="Stipendio"))
    home_id = repo.create_category(Category(id=None, macro="Casa", sotto="Bollette"))
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 5),
            account_id=account_id,
            importo=Decimal("1800"),
            tipo="entrata",
            category_id=salary_id,
            descrizione="Stipendio",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 7),
            account_id=account_id,
            importo=Decimal("100"),
            tipo="uscita",
            category_id=home_id,
            descrizione="Luce",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 8),
            account_id=account_id,
            importo=Decimal("50"),
            tipo="uscita",
            category_id=home_id,
            descrizione="Gas",
        )
    )

    summary = {
        item.categoria: item
        for item in repo.list_category_period_summary(date(2026, 1, 1), date(2026, 1, 31))
    }

    assert summary["Reddito / Stipendio"].entrate == Decimal("1800")
    assert summary["Reddito / Stipendio"].uscite == Decimal("0")
    assert summary["Reddito / Stipendio"].netto == Decimal("1800")
    assert summary["Casa / Bollette"].entrate == Decimal("0")
    assert summary["Casa / Bollette"].uscite == Decimal("150")
    assert summary["Casa / Bollette"].netto == Decimal("-150")
    assert summary["Casa / Bollette"].movimenti == 2


def test_category_period_summary_filters_by_scope_and_dates(tmp_path) -> None:
    """Controlla filtri periodo e ambito nel riepilogo categorie."""

    repo = build_repo(tmp_path)
    personal_account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto personale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("0"),
            saldo_corrente=Decimal("0"),
        )
    )
    farm_account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto agricolo",
            tipo="agricolo",
            saldo_iniziale=Decimal("0"),
            saldo_corrente=Decimal("0"),
            ambito="agricolo",
        )
    )
    category_id = repo.create_category(Category(id=None, macro="Agricoltura", sotto="Carburante"))
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=personal_account_id,
            importo=Decimal("40"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Spesa personale fuori ambito",
            ambito="personale",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 11),
            account_id=farm_account_id,
            importo=Decimal("80"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Gasolio gennaio",
            ambito="agricolo",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 2, 1),
            account_id=farm_account_id,
            importo=Decimal("120"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Gasolio febbraio",
            ambito="agricolo",
        )
    )

    summaries = repo.list_category_period_summary(
        date(2026, 1, 1),
        date(2026, 1, 31),
        scope="agricolo",
    )

    assert len(summaries) == 1
    assert summaries[0].categoria == "Agricoltura / Carburante"
    assert summaries[0].uscite == Decimal("80")
    assert summaries[0].movimenti == 1


def test_monthly_budget_progress_compares_planned_and_spent(tmp_path) -> None:
    """Controlla avanzamento budget mensile contro uscite reali."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    category_id = repo.create_category(Category(id=None, macro="Casa", sotto="Bollette"))
    budget_id = repo.create_monthly_budget(
        MonthlyBudget(
            id=None,
            anno=2026,
            mese=1,
            category_id=category_id,
            importo_previsto=Decimal("120"),
            ambito="personale",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("70"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Luce",
            ambito="personale",
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 20),
            account_id=account_id,
            importo=Decimal("80"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Gas",
            ambito="personale",
        )
    )

    progress = repo.list_budget_progress(2026, 1, scope="personale")[0]

    assert progress.budget_id == budget_id
    assert progress.importo_previsto == Decimal("120")
    assert progress.speso == Decimal("150")
    assert progress.residuo == Decimal("-30")
    assert progress.percentuale == Decimal("125.00")


def test_monthly_budget_is_unique_by_month_category_and_scope(tmp_path) -> None:
    """Controlla unicita del budget per mese, categoria e ambito."""

    repo = build_repo(tmp_path)
    category_id = repo.create_category(Category(id=None, macro="Auto", sotto="Carburante"))
    repo.create_monthly_budget(
        MonthlyBudget(
            id=None,
            anno=2026,
            mese=1,
            category_id=category_id,
            importo_previsto=Decimal("200"),
            ambito="personale",
        )
    )

    try:
        repo.create_monthly_budget(
            MonthlyBudget(
                id=None,
                anno=2026,
                mese=1,
                category_id=category_id,
                importo_previsto=Decimal("250"),
                ambito="personale",
            )
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("Il budget duplicato doveva fallire.")

    repo.create_monthly_budget(
        MonthlyBudget(
            id=None,
            anno=2026,
            mese=1,
            category_id=category_id,
            importo_previsto=Decimal("500"),
            ambito="agricolo",
        )
    )

    assert len(repo.list_monthly_budgets(2026, 1, scope="tutto")) == 2


def test_category_can_be_updated_and_deactivated_without_losing_history(tmp_path) -> None:
    """Controlla modifica categoria e storico mantenuto dopo disattivazione."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    category_id = repo.create_category(Category(id=None, macro="Casa", sotto="Vecchia"))
    repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("50"),
            tipo="uscita",
            category_id=category_id,
            descrizione="Pagamento categorizzato",
        )
    )

    repo.update_category(Category(id=category_id, macro="Casa", sotto="Bollette", attivo=True))
    repo.deactivate_category(category_id)

    assert repo.list_categories() == []
    inactive_category = repo.list_categories(include_inactive=True)[0]
    assert inactive_category.sotto == "Bollette"
    assert inactive_category.attivo is False
    assert repo.list_transactions(category_id=category_id)[0].descrizione == "Pagamento categorizzato"


def test_create_category_reactivates_existing_category(tmp_path) -> None:
    """Controlla riattivazione di una categoria gia presente."""

    repo = build_repo(tmp_path)
    category_id = repo.create_category(Category(id=None, macro="Auto", sotto="Carburante"))
    repo.deactivate_category(category_id)

    same_id = repo.create_category(Category(id=None, macro="Auto", sotto="Carburante"))

    assert same_id == category_id
    assert repo.list_categories()[0].attivo is True


def test_manual_transaction_can_be_updated_and_rebalances_same_account(tmp_path) -> None:
    """Controlla modifica movimento manuale e ricalcolo saldo sullo stesso conto."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    transaction_id = repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("100"),
            tipo="uscita",
            category_id=None,
            descrizione="Spesa errata",
        )
    )

    repo.update_transaction(
        Transaction(
            id=transaction_id,
            data=date(2026, 1, 11),
            account_id=account_id,
            importo=Decimal("40"),
            tipo="uscita",
            category_id=None,
            descrizione="Spesa corretta",
            tags="corretta",
        )
    )

    transaction = repo.get_transaction(transaction_id)
    assert transaction.importo == Decimal("-40")
    assert transaction.descrizione == "Spesa corretta"
    assert transaction.tags == "corretta"
    assert repo.get_account(account_id).saldo_corrente == Decimal("960")


def test_manual_transaction_update_keeps_category(tmp_path) -> None:
    """Controlla che la modifica movimento salvi anche la categoria scelta."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    old_category_id = repo.create_category(Category(id=None, macro="Casa", sotto="Bollette"))
    new_category_id = repo.create_category(Category(id=None, macro="Auto", sotto="Manutenzione"))
    transaction_id = repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("100"),
            tipo="uscita",
            category_id=old_category_id,
            descrizione="Pagamento da correggere",
        )
    )

    repo.update_transaction(
        Transaction(
            id=transaction_id,
            data=date(2026, 1, 11),
            account_id=account_id,
            importo=Decimal("80"),
            tipo="uscita",
            category_id=new_category_id,
            descrizione="Pagamento corretto",
        )
    )

    transaction = repo.get_transaction(transaction_id)
    assert transaction.category_id == new_category_id
    assert repo.list_transactions(category_id=old_category_id) == []
    assert [item.id for item in repo.list_transactions(category_id=new_category_id)] == [
        transaction_id
    ]


def test_manual_transaction_can_be_moved_between_accounts(tmp_path) -> None:
    """Controlla modifica conto movimento con storno dal vecchio conto."""

    repo = build_repo(tmp_path)
    first_id = repo.create_account(
        Account(
            id=None,
            nome="Conto A",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    second_id = repo.create_account(
        Account(
            id=None,
            nome="Conto B",
            tipo="conto corrente",
            saldo_iniziale=Decimal("500"),
            saldo_corrente=Decimal("500"),
        )
    )
    transaction_id = repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=first_id,
            importo=Decimal("100"),
            tipo="uscita",
            category_id=None,
            descrizione="Pagamento",
        )
    )

    repo.update_transaction(
        Transaction(
            id=transaction_id,
            data=date(2026, 1, 10),
            account_id=second_id,
            importo=Decimal("70"),
            tipo="uscita",
            category_id=None,
            descrizione="Pagamento spostato",
        )
    )

    assert repo.get_account(first_id).saldo_corrente == Decimal("1000")
    assert repo.get_account(second_id).saldo_corrente == Decimal("430")


def test_manual_transaction_can_be_deleted_and_reverts_balance(tmp_path) -> None:
    """Controlla eliminazione movimento manuale con storno saldo."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    transaction_id = repo.create_transaction(
        Transaction(
            id=None,
            data=date(2026, 1, 10),
            account_id=account_id,
            importo=Decimal("250"),
            tipo="entrata",
            category_id=None,
            descrizione="Entrata da annullare",
        )
    )

    repo.delete_transaction(transaction_id)

    assert repo.list_transactions() == []
    assert repo.get_account(account_id).saldo_corrente == Decimal("1000")


def test_generated_transaction_cannot_be_modified_or_deleted_directly(tmp_path) -> None:
    """Controlla blocco modifica diretta dei movimenti generati da scadenze."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    schedule_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Bolletta",
            importo=Decimal("100"),
            data_scadenza=date(2026, 1, 10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=account_id,
        )
    )
    repo.mark_schedule_paid(schedule_id)
    transaction = repo.list_transactions()[0]

    try:
        repo.update_transaction(
            Transaction(
                id=transaction.id,
                data=transaction.data,
                account_id=account_id,
                importo=Decimal("50"),
                tipo="uscita",
                category_id=None,
                descrizione="Tentativo correzione",
            )
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("La modifica diretta del movimento generato doveva fallire.")

    try:
        repo.delete_transaction(transaction.id or 0)
    except ValidationError:
        pass
    else:
        raise AssertionError("L'eliminazione diretta del movimento generato doveva fallire.")

    assert repo.get_account(account_id).saldo_corrente == Decimal("900")
    assert len(repo.list_transactions()) == 1


def test_dashboard_snapshot_with_debts_and_schedules(tmp_path) -> None:
    """Controlla KPI dashboard: liquidita, debiti, scadenze e saldo minimo."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto",
            tipo="conto corrente",
            saldo_iniziale=Decimal("3000"),
            saldo_corrente=Decimal("3000"),
        )
    )
    repo.create_debt(
        Debt(
            id=None,
            nome="Finanziamento",
            creditore="Banca",
            capitale_iniziale=Decimal("10000"),
            capitale_residuo=Decimal("8000"),
            tasso_annuo=Decimal("5"),
            rata=Decimal("250"),
            frequenza="mensile",
            data_inizio=today,
            data_fine_prevista=None,
            account_id=account_id,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Rata gennaio",
            importo=Decimal("250"),
            data_scadenza=today + timedelta(days=5),
            stato="aperta",
            priorita="alta",
            category_id=None,
            account_id=account_id,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Assicurazione",
            importo=Decimal("600"),
            data_scadenza=today + timedelta(days=40),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=account_id,
        )
    )

    snapshot = DashboardService(repo).get_snapshot(today)

    assert snapshot.liquidita == Decimal("3000")
    assert snapshot.debiti_residui == Decimal("8000")
    assert snapshot.patrimonio_netto == Decimal("-5000")
    assert snapshot.uscite_7_giorni == Decimal("250")
    assert snapshot.uscite_30_giorni == Decimal("250")
    assert snapshot.uscite_12_mesi == Decimal("850")
    assert snapshot.interessi_annui_stimati == Decimal("400")
    assert snapshot.saldo_minimo_30_giorni == Decimal("2750")


def test_automatic_payment_and_credit_line_schedule(tmp_path) -> None:
    """Controlla rata automatica, fido e scadenza interessi creata automaticamente."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)

    debt_id = repo.create_debt(
        Debt(
            id=None,
            nome="Mutuo prova",
            creditore="Banca",
            capitale_iniziale=Decimal("12000"),
            capitale_residuo=Decimal("12000"),
            tasso_annuo=Decimal("6"),
            rata=Decimal("0"),
            frequenza="mensile",
            data_inizio=today,
            data_fine_prevista=None,
            account_id=None,
            modalita_rata="automatica",
            durata_mesi=12,
            prossima_scadenza=today + timedelta(days=30),
            crea_scadenza_automatica=True,
        )
    )

    debt = repo.list_debts()[0]
    assert debt.id == debt_id
    assert debt.rata == Decimal("1032.80")
    assert repo.list_schedule_items(stato="aperta")[0].importo == Decimal("1032.8")

    repo.create_debt(
        Debt(
            id=None,
            nome="Fido conto agricolo",
            creditore="Banca",
            capitale_iniziale=Decimal("5000"),
            capitale_residuo=Decimal("2000"),
            tasso_annuo=Decimal("12"),
            rata=Decimal("0"),
            frequenza="mensile",
            data_inizio=today,
            data_fine_prevista=None,
            account_id=None,
            tipo_debito="fido",
            limite_fido=Decimal("5000"),
            frequenza_interessi="trimestrale",
            prossima_scadenza=today + timedelta(days=30),
            crea_scadenza_automatica=True,
            ambito="agricolo",
        )
    )

    schedules = repo.list_schedule_items(stato="aperta")
    assert schedules[1].descrizione == "Fido conto agricolo - interessi fido"
    assert schedules[1].importo == Decimal("60")
    assert schedules[1].ambito == "agricolo"


def test_agricultural_schedule_can_be_excluded_from_dashboard(tmp_path) -> None:
    """Controlla che il conto agricolo escluso non entri nei KPI dashboard."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    repo.create_account(
        Account(
            id=None,
            nome="Conto personale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    repo.create_account(
        Account(
            id=None,
            nome="Conto agricolo",
            tipo="agricolo",
            saldo_iniziale=Decimal("5000"),
            saldo_corrente=Decimal("5000"),
            ambito="agricolo",
            includi_dashboard=False,
            iva_attiva=True,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Fattura agricola non prevista",
            importo=Decimal("122"),
            data_scadenza=today + timedelta(days=10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=None,
            ambito="agricolo",
            includi_dashboard=False,
            imponibile=Decimal("100"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("22"),
        )
    )

    snapshot = DashboardService(repo).get_snapshot(today)

    assert snapshot.liquidita == Decimal("1000")
    assert snapshot.uscite_30_giorni == Decimal("0")


def test_dashboard_scope_filters_personal_agricultural_and_all_data(tmp_path) -> None:
    """Controlla i filtri dashboard: attuale, personale, agricolo e tutto."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    personal_id = repo.create_account(
        Account(
            id=None,
            nome="Personale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
            ambito="personale",
            includi_dashboard=True,
        )
    )
    agricultural_included_id = repo.create_account(
        Account(
            id=None,
            nome="Agricolo incluso",
            tipo="agricolo",
            saldo_iniziale=Decimal("500"),
            saldo_corrente=Decimal("500"),
            ambito="agricolo",
            includi_dashboard=True,
        )
    )
    agricultural_excluded_id = repo.create_account(
        Account(
            id=None,
            nome="Agricolo escluso",
            tipo="agricolo",
            saldo_iniziale=Decimal("700"),
            saldo_corrente=Decimal("700"),
            ambito="agricolo",
            includi_dashboard=False,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Personale incluso",
            importo=Decimal("100"),
            data_scadenza=today + timedelta(days=5),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=personal_id,
            ambito="personale",
            includi_dashboard=True,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Agricolo incluso",
            importo=Decimal("200"),
            data_scadenza=today + timedelta(days=5),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=agricultural_included_id,
            ambito="agricolo",
            includi_dashboard=True,
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Agricolo escluso",
            importo=Decimal("300"),
            data_scadenza=today + timedelta(days=5),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=agricultural_excluded_id,
            ambito="agricolo",
            includi_dashboard=False,
        )
    )

    service = DashboardService(repo)
    dashboard = service.get_snapshot(today, scope="dashboard")
    personal = service.get_snapshot(today, scope="personale")
    agricultural = service.get_snapshot(today, scope="agricolo")
    all_data = service.get_snapshot(today, scope="tutto")

    assert dashboard.liquidita == Decimal("1500")
    assert dashboard.uscite_30_giorni == Decimal("300")
    assert personal.liquidita == Decimal("1000")
    assert personal.uscite_30_giorni == Decimal("100")
    assert agricultural.liquidita == Decimal("1200")
    assert agricultural.uscite_30_giorni == Decimal("500")
    assert all_data.liquidita == Decimal("2200")
    assert all_data.uscite_30_giorni == Decimal("600")


def test_vat_summary_separates_sales_purchases_and_scheduled_costs(tmp_path) -> None:
    """Controlla il riepilogo IVA agricola tra vendite, acquisti e scadenze previste."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Agricolo",
            tipo="agricolo",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
            ambito="agricolo",
            iva_attiva=True,
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=today,
            account_id=account_id,
            importo=Decimal("1220"),
            tipo="entrata",
            category_id=None,
            descrizione="Vendita agricola",
            ambito="agricolo",
            imponibile=Decimal("1000"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("220"),
        )
    )
    repo.create_transaction(
        Transaction(
            id=None,
            data=today,
            account_id=account_id,
            importo=Decimal("-366"),
            tipo="uscita",
            category_id=None,
            descrizione="Acquisto agricolo",
            ambito="agricolo",
            imponibile=Decimal("300"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("66"),
        )
    )
    repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Fattura fornitore prevista",
            importo=Decimal("244"),
            data_scadenza=today + timedelta(days=10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=account_id,
            ambito="agricolo",
            imponibile=Decimal("200"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("44"),
        )
    )

    summary = DashboardService(repo).get_vat_summary(scope="agricolo")

    assert summary.iva_vendite == Decimal("220")
    assert summary.iva_acquisti == Decimal("110")
    assert summary.saldo_iva == Decimal("110")
    assert summary.imponibile_vendite == Decimal("1000")
    assert summary.imponibile_acquisti == Decimal("500")
    assert summary.movimenti_considerati == 2
    assert summary.scadenze_considerate == 1


def test_account_can_be_updated_and_deleted(tmp_path) -> None:
    """Controlla modifica ed eliminazione dei conti."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto vecchio",
            tipo="conto corrente",
            saldo_iniziale=Decimal("100"),
            saldo_corrente=Decimal("100"),
        )
    )

    repo.update_account(
        Account(
            id=account_id,
            nome="Conto modificato",
            tipo="agricolo",
            saldo_iniziale=Decimal("250"),
            saldo_corrente=Decimal("250"),
            ambito="agricolo",
            includi_dashboard=False,
            iva_attiva=True,
            note="aggiornato",
        )
    )

    account = repo.get_account(account_id)
    assert account.nome == "Conto modificato"
    assert account.tipo == "agricolo"
    assert account.saldo_corrente == Decimal("250")
    assert account.ambito == "agricolo"
    assert account.includi_dashboard is False
    assert account.iva_attiva is True

    repo.delete_account(account_id)
    assert repo.list_accounts() == []


def test_debt_can_be_updated_and_deleted(tmp_path) -> None:
    """Controlla modifica ed eliminazione dei debiti."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    debt_id = repo.create_debt(
        Debt(
            id=None,
            nome="Debito vecchio",
            creditore="Banca",
            capitale_iniziale=Decimal("1000"),
            capitale_residuo=Decimal("1000"),
            tasso_annuo=Decimal("5"),
            rata=Decimal("100"),
            frequenza="mensile",
            data_inizio=today,
            data_fine_prevista=None,
            account_id=None,
        )
    )

    repo.update_debt(
        Debt(
            id=debt_id,
            nome="Debito modificato",
            creditore="Banca aggiornata",
            capitale_iniziale=Decimal("900"),
            capitale_residuo=Decimal("900"),
            tasso_annuo=Decimal("6"),
            rata=Decimal("0"),
            frequenza="mensile",
            data_inizio=today,
            data_fine_prevista=None,
            account_id=None,
            modalita_rata="automatica",
            durata_mesi=12,
            prossima_scadenza=today + timedelta(days=30),
        )
    )

    debt = repo.get_debt(debt_id)
    assert debt.nome == "Debito modificato"
    assert debt.creditore == "Banca aggiornata"
    assert debt.rata == Decimal("77.46")

    repo.delete_debt(debt_id)
    assert repo.list_debts() == []


def test_schedule_can_be_updated_and_deleted(tmp_path) -> None:
    """Controlla modifica ed eliminazione delle scadenze."""

    repo = build_repo(tmp_path)
    today = date(2026, 1, 1)
    item_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Scadenza vecchia",
            importo=Decimal("122"),
            data_scadenza=today,
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=None,
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("22"),
        )
    )

    repo.update_schedule_item(
        ScheduleItem(
            id=item_id,
            descrizione="Scadenza modificata",
            importo=Decimal("244"),
            data_scadenza=today + timedelta(days=10),
            stato="pagata",
            priorita="alta",
            category_id=None,
            account_id=None,
            ambito="agricolo",
            includi_dashboard=False,
            imponibile=Decimal("200"),
            iva_aliquota=Decimal("22"),
            iva_importo=Decimal("44"),
        )
    )

    item = repo.get_schedule_item(item_id)
    assert item.descrizione == "Scadenza modificata"
    assert item.importo == Decimal("244")
    assert item.stato == "pagata"
    assert item.priorita == "alta"
    assert item.ambito == "agricolo"
    assert item.includi_dashboard is False
    assert item.iva_importo == Decimal("44")

    repo.delete_schedule_item(item_id)
    assert repo.list_schedule_items() == []


def test_recurrence_next_due_date_handles_month_end() -> None:
    """Controlla il calcolo della prossima data ricorrente, anche a fine mese."""

    assert next_due_date(date(2026, 1, 31), "mensile") == date(2026, 2, 28)
    assert next_due_date(date(2026, 1, 31), "trimestrale") == date(2026, 4, 30)
    assert next_due_date(date(2026, 2, 1), "settimanale") == date(2026, 2, 8)
    assert next_due_date(date(2026, 2, 1), "nessuna") is None


def test_paid_recurring_schedule_generates_next_open_item_once(tmp_path) -> None:
    """Controlla pagamento scadenza ricorrente e generazione singola della prossima."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto agricolo",
            tipo="agricolo",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
            ambito="agricolo",
        )
    )
    item_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Affitto terreno",
            importo=Decimal("300"),
            data_scadenza=date(2026, 1, 31),
            stato="aperta",
            priorita="alta",
            category_id=None,
            account_id=account_id,
            ricorrenza="mensile",
            ambito="agricolo",
            includi_dashboard=True,
        )
    )

    next_id = repo.mark_schedule_paid(item_id)
    repeated_next_id = repo.mark_schedule_paid(item_id)

    paid_item = repo.get_schedule_item(item_id)
    next_item = repo.get_schedule_item(next_id)
    all_items = repo.list_schedule_items()
    transactions = repo.list_transactions()
    account = repo.get_account(account_id)

    assert repeated_next_id == next_id
    assert paid_item.stato == "pagata"
    assert paid_item.generated_next_id == next_id
    assert paid_item.payment_transaction_id is not None
    assert next_item.generated_from_id == item_id
    assert next_item.stato == "aperta"
    assert next_item.data_scadenza == date(2026, 2, 28)
    assert next_item.ricorrenza == "mensile"
    assert next_item.ambito == "agricolo"
    assert len(all_items) == 2
    assert len(transactions) == 1
    assert transactions[0].origine == f"scadenza:{item_id}"
    assert transactions[0].importo == Decimal("-300")
    assert account.saldo_corrente == Decimal("700")


def test_schedule_payment_can_override_planned_account(tmp_path) -> None:
    """Controlla che il pagamento possa usare un conto diverso da quello previsto."""

    repo = build_repo(tmp_path)
    planned_id = repo.create_account(
        Account(
            id=None,
            nome="Conto domiciliazioni",
            tipo="conto corrente",
            saldo_iniziale=Decimal("100"),
            saldo_corrente=Decimal("100"),
        )
    )
    real_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    item_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Bolletta",
            importo=Decimal("150"),
            data_scadenza=date(2026, 2, 10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=planned_id,
        )
    )

    repo.mark_schedule_paid(item_id, account_id=real_id)

    paid_item = repo.get_schedule_item(item_id)
    transactions = repo.list_transactions()
    assert paid_item.account_id == real_id
    assert paid_item.payment_transaction_id == transactions[0].id
    assert transactions[0].account_id == real_id
    assert repo.get_account(planned_id).saldo_corrente == Decimal("100")
    assert repo.get_account(real_id).saldo_corrente == Decimal("850")


def test_paid_non_recurring_schedule_does_not_generate_next_item(tmp_path) -> None:
    """Controlla che una scadenza non ricorrente pagata non generi nuove scadenze."""

    repo = build_repo(tmp_path)
    item_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Bollo annuale singolo",
            importo=Decimal("180"),
            data_scadenza=date(2026, 4, 10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=None,
            ricorrenza="nessuna",
        )
    )

    next_id = repo.mark_schedule_paid(item_id)

    assert next_id is None
    assert repo.get_schedule_item(item_id).stato == "pagata"
    assert len(repo.list_schedule_items()) == 1


def test_paid_schedule_lists_move_between_open_and_paid_states(tmp_path) -> None:
    """Controlla separazione tra scadenze da pagare e gia pagate."""

    repo = build_repo(tmp_path)
    item_id = repo.create_schedule_item(
        ScheduleItem(
            id=None,
            descrizione="Scadenza singola",
            importo=Decimal("80"),
            data_scadenza=date(2026, 5, 10),
            stato="aperta",
            priorita="media",
            category_id=None,
            account_id=None,
        )
    )

    assert [item.id for item in repo.list_schedule_items(stato="aperta")] == [item_id]
    assert repo.list_schedule_items(stato="pagata") == []

    repo.mark_schedule_paid(item_id)

    assert repo.list_schedule_items(stato="aperta") == []
    assert [item.id for item in repo.list_schedule_items(stato="pagata")] == [item_id]


def test_debt_payment_creates_transaction_and_reduces_residual(tmp_path) -> None:
    """Controlla pagamento parziale e pagamento finale di un debito."""

    repo = build_repo(tmp_path)
    account_id = repo.create_account(
        Account(
            id=None,
            nome="Conto principale",
            tipo="conto corrente",
            saldo_iniziale=Decimal("1000"),
            saldo_corrente=Decimal("1000"),
        )
    )
    debt_id = repo.create_debt(
        Debt(
            id=None,
            nome="Prestito personale",
            creditore="Banca",
            capitale_iniziale=Decimal("500"),
            capitale_residuo=Decimal("500"),
            tasso_annuo=Decimal("0"),
            rata=Decimal("120"),
            frequenza="mensile",
            data_inizio=date(2026, 1, 1),
            data_fine_prevista=None,
            account_id=account_id,
        )
    )

    first_transaction = repo.pay_debt(debt_id, account_id, Decimal("120"), date(2026, 1, 10))
    debt = repo.get_debt(debt_id)
    assert first_transaction is not None
    assert debt.capitale_residuo == Decimal("380")
    assert debt.stato == "attivo"
    assert repo.get_account(account_id).saldo_corrente == Decimal("880")

    repo.pay_debt(debt_id, account_id, Decimal("999"), date(2026, 2, 10))
    debt = repo.get_debt(debt_id)
    transactions = repo.list_transactions()
    assert debt.capitale_residuo == Decimal("0")
    assert debt.stato == "chiuso"
    assert transactions[0].importo == Decimal("-380")
    assert repo.get_account(account_id).saldo_corrente == Decimal("500")


def test_demo_database_contains_representative_data(tmp_path) -> None:
    """Controlla che il database demo contenga conti, debiti, fidi, IVA e scadenze."""

    demo_path = create_demo_database(tmp_path / "demo.db", today=date(2026, 8, 6))
    db = Database(db_path=demo_path, migrations_path=PROJECT_ROOT / "data" / "migrations")
    repo = FinanceRepository(db.connect())

    accounts = repo.list_accounts()
    debts = repo.list_debts()
    schedules = repo.list_schedule_items()
    transactions = repo.list_transactions()
    snapshot = DashboardService(repo).get_snapshot(date(2026, 8, 6))

    assert len(accounts) >= 5
    assert len(debts) >= 4
    assert len(schedules) >= 8
    assert len(transactions) >= 4
    assert any(account.ambito == "agricolo" and account.iva_attiva for account in accounts)
    assert any(debt.tipo_debito == "fido" for debt in debts)
    assert any(debt.modalita_rata == "automatica" for debt in debts)
    assert any(schedule.iva_importo > Decimal("0") for schedule in schedules)
    assert any(schedule.ricorrenza != "nessuna" for schedule in schedules)
    assert any(not schedule.includi_dashboard for schedule in schedules)
    assert any(schedule.stato == "pagata" and schedule.payment_transaction_id for schedule in schedules)
    assert snapshot.liquidita > Decimal("0")


def test_transfer_is_atomic_and_updates_both_balances(tmp_path) -> None:
    """Controlla la doppia scrittura atomica di un trasferimento tra conti."""

    repo = build_repo(tmp_path)
    source = repo.create_account(Account(None, "Origine", "corrente", Decimal("1000"), Decimal("1000")))
    destination = repo.create_account(Account(None, "Destinazione", "corrente", Decimal("200"), Decimal("200")))
    ids = repo.create_transfer(source, destination, Decimal("250"), date(2026, 8, 10), "Giroconto")
    assert len(ids) == 2
    assert repo.get_account(source).saldo_corrente == Decimal("750")
    assert repo.get_account(destination).saldo_corrente == Decimal("450")
    movements = repo.list_transactions(start_date=date(2026, 8, 1), end_date=date(2026, 8, 31))
    assert len(movements) == 2
    assert sum((item.importo for item in movements), Decimal("0")) == Decimal("0")
    assert all(item.origine.startswith("trasferimento:") for item in movements)


def test_transaction_filters_date_and_scope(tmp_path) -> None:
    """Controlla i filtri movimenti per data e ambito personale/agricolo."""

    repo = build_repo(tmp_path)
    account = repo.create_account(Account(None, "Conto", "corrente", Decimal("0"), Decimal("0")))
    for movement_date, scope, amount in [
        (date(2026, 1, 1), "personale", Decimal("10")),
        (date(2026, 2, 1), "agricolo", Decimal("20")),
        (date(2026, 3, 1), "personale", Decimal("30")),
    ]:
        repo.create_transaction(Transaction(None, movement_date, account, amount, "entrata", None, "Test", ambito=scope))
    result = repo.list_transactions(start_date=date(2026, 1, 15), end_date=date(2026, 3, 15), scope="agricolo")
    assert [item.importo for item in result] == [Decimal("20")]


def test_investment_pma_sale_and_plusvalue(tmp_path) -> None:
    """Controlla PMA, vendita parziale e plusvalenza al netto commissioni."""

    finance = build_repo(tmp_path)
    repo = InvestmentRepository(finance.conn)
    broker = repo.create_broker(Broker(None, "Broker", Decimal("10000")))
    asset = repo.create_asset(Asset(None, "ETF", "ETF Test", "ETF", prezzo_corrente=Decimal("130")))
    repo.register_operation(InvestmentOperation(None, date(2026, 1, 1), broker, asset, "acquisto", Decimal("10"), Decimal("100"), Decimal("10")))
    repo.register_operation(InvestmentOperation(None, date(2026, 2, 1), broker, asset, "acquisto", Decimal("10"), Decimal("120"), Decimal("10")))
    position = repo.get_position(broker, asset)
    assert position is not None
    assert position.quantita == Decimal("20")
    assert position.pma == Decimal("111.00")
    operation_id = repo.register_operation(InvestmentOperation(None, date(2026, 3, 1), broker, asset, "vendita", Decimal("5"), Decimal("130"), Decimal("5")))
    sale = next(item for item in repo.list_operations() if item.id == operation_id)
    assert sale.plusvalenza == Decimal("90.00")
    assert repo.get_position(broker, asset).quantita == Decimal("15")


def test_pac_projection_compounds_and_tracks_contributions(tmp_path) -> None:
    """Controlla capitale versato e crescita composta del PAC."""

    finance = build_repo(tmp_path)
    repo = InvestmentRepository(finance.conn)
    broker = repo.create_broker(Broker(None, "Broker", Decimal("0")))
    asset = repo.create_asset(Asset(None, "PAC", "Asset PAC", "ETF", prezzo_corrente=Decimal("1")))
    pac = repo.create_pac(PacPlan(None, "Piano", broker, asset, Decimal("100"), "mensile", date(2026, 1, 1), Decimal("6")))
    result = repo.simulate_pac(pac, 10)
    assert result.capitale_versato == Decimal("12000.00")
    assert result.valore_stimato > result.capitale_versato
    assert result.rendimento_stimato == result.valore_stimato - result.capitale_versato


def _debt_for_planning(repo: FinanceRepository, debt_type: str = "debito") -> int:
    return repo.create_debt(
        Debt(None, "Piano", "Banca", Decimal("10000"), Decimal("10000"), Decimal("6"), Decimal("0") if debt_type == "debito" else Decimal("1"), "mensile", date(2026, 1, 1), None, None, tipo_debito=debt_type, modalita_rata="automatica" if debt_type == "debito" else "manuale", durata_mesi=36 if debt_type == "debito" else None, limite_fido=Decimal("15000") if debt_type == "fido" else None)
    )


def test_amortization_plan_reaches_zero(tmp_path) -> None:
    """Controlla quote capitale/interessi e residuo finale del piano rate."""

    repo = build_repo(tmp_path)
    debt_id = _debt_for_planning(repo)
    planning = PlanningService(repo.conn, repo)
    plan = planning.build_amortization_plan(debt_id)
    assert len(plan) == 36
    assert plan[-1].capitale_residuo == Decimal("0.00")
    assert sum((item.quota_capitale for item in plan), Decimal("0")) == Decimal("10000.00")
    assert plan[0].quota_interessi > plan[-1].quota_interessi


def test_early_repayment_reduces_time_and_interest(tmp_path) -> None:
    """Controlla che il risparmio extra riduca durata e interessi."""

    repo = build_repo(tmp_path)
    debt_id = _debt_for_planning(repo)
    planning = PlanningService(repo.conn, repo)
    base = planning.simulate_early_repayment(debt_id, Decimal("0"), date(2026, 1, 1))
    accelerated = planning.simulate_early_repayment(debt_id, Decimal("200"), date(2026, 1, 1))
    assert accelerated.mesi < base.mesi
    assert accelerated.interessi_totali < base.interessi_totali


def test_credit_line_projection_uses_actual_days(tmp_path) -> None:
    """Controlla interessi fido con formula giorni/365 e residuo disponibile."""

    repo = build_repo(tmp_path)
    debt_id = _debt_for_planning(repo, "fido")
    result = PlanningService(repo.conn, repo).project_credit_line(debt_id, 30)
    assert result.interessi == Decimal("49.32")
    assert result.residuo_disponibile == Decimal("5000.00")


def test_reports_export_valid_csv_and_xlsx(tmp_path) -> None:
    """Controlla export CSV italiano e pacchetto XLSX leggibile."""

    repo = build_repo(tmp_path)
    account = repo.create_account(Account(None, "Conto", "corrente", Decimal("0"), Decimal("0")))
    repo.create_transaction(Transaction(None, date(2026, 8, 1), account, Decimal("100"), "entrata", None, "Entrata"))
    investments = InvestmentRepository(repo.conn)
    planning = PlanningService(repo.conn, repo)
    reports = ReportService(repo, investments, planning)
    table = reports.transactions_report(date(2026, 1, 1), date(2026, 12, 31))
    csv_path = reports.export_csv(table, tmp_path / "movimenti.csv")
    xlsx_path = reports.export_xlsx([table], tmp_path / "report.xlsx")
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert b";" in csv_path.read_bytes()
    import zipfile
    with zipfile.ZipFile(xlsx_path) as archive:
        assert archive.testzip() is None
        assert "xl/worksheets/sheet1.xml" in archive.namelist()


def test_backup_restore_recovers_database(tmp_path) -> None:
    """Controlla backup consistente e ripristino sulla connessione attiva."""

    repo = build_repo(tmp_path)
    repo.create_account(Account(None, "Prima", "corrente", Decimal("10"), Decimal("10")))
    service = BackupService(repo.conn, tmp_path / "test.db")
    backup = service.create_backup(tmp_path / "backup")
    repo.create_account(Account(None, "Dopo", "corrente", Decimal("20"), Decimal("20")))
    service.restore_backup(backup)
    assert [item.nome for item in repo.list_accounts()] == ["Prima"]


def test_local_profiles_use_strong_password_and_separate_databases(tmp_path) -> None:
    """Controlla credenziali locali e isolamento database tra profili."""

    auth = AuthService(tmp_path / "profiles.db", tmp_path)
    first = auth.create_user("antonio", "Password1")
    second = auth.create_user("famiglia", "Password2")
    assert auth.authenticate("antonio", "Password1").id == first.id
    assert first.database_path != second.database_path
    try:
        auth.authenticate("antonio", "sbagliata")
    except ValidationError:
        pass
    else:
        raise AssertionError("Una password errata non deve autenticare il profilo.")
