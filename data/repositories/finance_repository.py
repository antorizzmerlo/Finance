"""Repository SQLite per i dati finanziari principali."""

from datetime import date
from decimal import Decimal
import sqlite3
from typing import Iterable, List, Optional

from core.errors import NotFoundError, ValidationError
from core.calculations.debts import calculate_amortized_payment, estimate_credit_line_interest
from core.calculations.recurrence import next_due_date
from core.models import (
    Account,
    BudgetProgress,
    Category,
    CategoryPeriodSummary,
    Debt,
    MonthlyBudget,
    ScheduleItem,
    Transaction,
)


def _money(value: object) -> Decimal:
    """Converte un valore SQLite in Decimal senza passare da float."""

    return Decimal(str(value))


class FinanceRepository:
    """Repository unico iniziale.

    Per la prima versione e piu leggibile avere un repository compatto. Quando il
    progetto cresce, lo divideremo in AccountRepository, DebtRepository, ecc.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create_account(self, account: Account) -> int:
        """Crea un conto e restituisce il suo id."""

        if not account.nome.strip():
            raise ValidationError("Il nome del conto e obbligatorio.")

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO accounts(
                    nome, tipo, saldo_iniziale, saldo_corrente, valuta, attivo, note,
                    ambito, includi_dashboard, iva_attiva
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account.nome,
                    account.tipo,
                    str(account.saldo_iniziale),
                    str(account.saldo_corrente),
                    account.valuta,
                    int(account.attivo),
                    account.note,
                    account.ambito,
                    int(account.includi_dashboard),
                    int(account.iva_attiva),
                ),
            )
        return int(cursor.lastrowid)

    def list_accounts(self) -> List[Account]:
        """Restituisce tutti i conti attivi e inattivi."""

        rows = self.conn.execute("SELECT * FROM accounts ORDER BY nome").fetchall()
        return [self._account_from_row(row) for row in rows]

    def get_account(self, account_id: int) -> Account:
        """Restituisce un conto tramite id."""

        row = self.conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Conto non trovato: {account_id}")
        return self._account_from_row(row)

    def update_account(self, account: Account) -> None:
        """Aggiorna un conto esistente."""

        if account.id is None:
            raise ValidationError("Per modificare un conto serve il suo id.")
        if not account.nome.strip():
            raise ValidationError("Il nome del conto e obbligatorio.")

        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE accounts
                SET nome = ?, tipo = ?, saldo_iniziale = ?, saldo_corrente = ?,
                    valuta = ?, attivo = ?, note = ?, ambito = ?,
                    includi_dashboard = ?, iva_attiva = ?
                WHERE id = ?
                """,
                (
                    account.nome,
                    account.tipo,
                    str(account.saldo_iniziale),
                    str(account.saldo_corrente),
                    account.valuta,
                    int(account.attivo),
                    account.note,
                    account.ambito,
                    int(account.includi_dashboard),
                    int(account.iva_attiva),
                    account.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Conto non trovato: {account.id}")

    def delete_account(self, account_id: int) -> None:
        """Elimina un conto, se non e usato da altri record."""

        try:
            with self.conn:
                cursor = self.conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Non puoi eliminare questo conto perche e collegato a movimenti, debiti o scadenze."
            ) from exc

        if cursor.rowcount == 0:
            raise NotFoundError(f"Conto non trovato: {account_id}")

    def create_category(self, category: Category) -> int:
        """Crea una categoria o restituisce quella gia esistente."""

        normalized = self._normalize_category(category)
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO categories(macro, sotto, attivo) VALUES (?, ?, ?)",
                (normalized.macro, normalized.sotto, int(normalized.attivo)),
            )
            self.conn.execute(
                "UPDATE categories SET attivo = ? WHERE macro = ? AND sotto = ?",
                (int(normalized.attivo), normalized.macro, normalized.sotto),
            )
        row = self.conn.execute(
            "SELECT id FROM categories WHERE macro = ? AND sotto = ?",
            (normalized.macro, normalized.sotto),
        ).fetchone()
        return int(row["id"])

    def list_categories(self, include_inactive: bool = False) -> List[Category]:
        """Restituisce le categorie ordinate per macro e sotto-categoria."""

        sql = "SELECT * FROM categories"
        params: tuple[object, ...] = ()
        if not include_inactive:
            sql += " WHERE attivo = ?"
            params = (1,)
        sql += " ORDER BY macro, sotto"
        rows = self.conn.execute(sql, params).fetchall()
        return [self._category_from_row(row) for row in rows]

    def get_category(self, category_id: int) -> Category:
        """Restituisce una categoria tramite id."""

        row = self.conn.execute(
            "SELECT * FROM categories WHERE id = ?", (category_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Categoria non trovata: {category_id}")
        return self._category_from_row(row)

    def update_category(self, category: Category) -> None:
        """Aggiorna una categoria esistente."""

        if category.id is None:
            raise ValidationError("Per modificare una categoria serve il suo id.")
        normalized = self._normalize_category(category)

        try:
            with self.conn:
                cursor = self.conn.execute(
                    """
                    UPDATE categories
                    SET macro = ?, sotto = ?, attivo = ?
                    WHERE id = ?
                    """,
                    (
                        normalized.macro,
                        normalized.sotto,
                        int(normalized.attivo),
                        normalized.id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Esiste gia una categoria con questa macro e sotto-categoria.") from exc
        if cursor.rowcount == 0:
            raise NotFoundError(f"Categoria non trovata: {category.id}")

    def deactivate_category(self, category_id: int) -> None:
        """Disattiva una categoria senza rompere lo storico."""

        with self.conn:
            cursor = self.conn.execute(
                "UPDATE categories SET attivo = 0 WHERE id = ?", (category_id,)
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Categoria non trovata: {category_id}")

    def create_transaction(self, transaction: Transaction) -> int:
        """Registra un movimento e aggiorna il saldo del conto in transazione unica."""

        self.get_account(transaction.account_id)
        normalized_transaction = self._normalize_transaction(transaction)
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO transactions(
                    data, account_id, importo, tipo, category_id, descrizione, tags, origine,
                    ambito, imponibile, iva_aliquota, iva_importo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_transaction.data.isoformat(),
                    normalized_transaction.account_id,
                    str(normalized_transaction.importo),
                    normalized_transaction.tipo,
                    normalized_transaction.category_id,
                    normalized_transaction.descrizione,
                    normalized_transaction.tags,
                    normalized_transaction.origine,
                    normalized_transaction.ambito,
                    str(normalized_transaction.imponibile)
                    if normalized_transaction.imponibile is not None
                    else None,
                    str(normalized_transaction.iva_aliquota),
                    str(normalized_transaction.iva_importo),
                ),
            )
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente = saldo_corrente + ? WHERE id = ?",
                (str(normalized_transaction.importo), normalized_transaction.account_id),
            )
        return int(cursor.lastrowid)

    def list_transactions(
        self,
        limit: int = 200,
        tipo: Optional[str] = None,
        account_id: Optional[int] = None,
        category_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        scope: str = "tutto",
    ) -> List[Transaction]:
        """Restituisce gli ultimi movimenti con filtri operativi completi."""

        conditions: list[str] = []
        params: list[object] = []
        if tipo and tipo != "tutto":
            conditions.append("tipo = ?")
            params.append(tipo)
        if account_id is not None:
            conditions.append("account_id = ?")
            params.append(account_id)
        if category_id is not None:
            conditions.append("category_id = ?")
            params.append(category_id)
        if start_date is not None:
            conditions.append("data >= ?")
            params.append(start_date.isoformat())
        if end_date is not None:
            conditions.append("data <= ?")
            params.append(end_date.isoformat())
        if start_date is not None and end_date is not None and end_date < start_date:
            raise ValidationError("La data finale non puo essere precedente alla data iniziale.")
        if scope not in {"tutto", "personale", "agricolo"}:
            raise ValidationError("Ambito movimenti non valido.")
        if scope != "tutto":
            conditions.append("ambito = ?")
            params.append(scope)

        sql = "SELECT * FROM transactions"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY data DESC, id DESC LIMIT ?"
        params.append(limit)

        rows = self.conn.execute(sql, params).fetchall()
        return [self._transaction_from_row(row) for row in rows]

    def create_transfer(
        self,
        source_account_id: int,
        destination_account_id: int,
        amount: Decimal,
        movement_date: date,
        description: str,
    ) -> tuple[int, int]:
        """Trasferisce denaro tra due conti con due movimenti atomici collegati."""

        if source_account_id == destination_account_id:
            raise ValidationError("Conto origine e destinazione devono essere diversi.")
        if amount <= 0:
            raise ValidationError("L'importo del trasferimento deve essere positivo.")
        if not description.strip():
            raise ValidationError("La descrizione del trasferimento e obbligatoria.")
        source = self.get_account(source_account_id)
        destination = self.get_account(destination_account_id)

        with self.conn:
            source_cursor = self.conn.execute(
                """
                INSERT INTO transactions(
                    data, account_id, importo, tipo, category_id, descrizione, tags,
                    origine, ambito, imponibile, iva_aliquota, iva_importo
                ) VALUES (?, ?, ?, 'uscita', NULL, ?, 'trasferimento', ?, ?, NULL, 0, 0)
                """,
                (
                    movement_date.isoformat(), source_account_id, str(-amount),
                    description.strip(), "trasferimento:uscita", source.ambito,
                ),
            )
            source_id = int(source_cursor.lastrowid)
            destination_cursor = self.conn.execute(
                """
                INSERT INTO transactions(
                    data, account_id, importo, tipo, category_id, descrizione, tags,
                    origine, ambito, imponibile, iva_aliquota, iva_importo
                ) VALUES (?, ?, ?, 'entrata', NULL, ?, 'trasferimento', ?, ?, NULL, 0, 0)
                """,
                (
                    movement_date.isoformat(), destination_account_id, str(amount),
                    description.strip(), f"trasferimento:{source_id}", destination.ambito,
                ),
            )
            destination_id = int(destination_cursor.lastrowid)
            self.conn.execute(
                "UPDATE transactions SET origine=? WHERE id=?",
                (f"trasferimento:{destination_id}", source_id),
            )
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente=saldo_corrente-? WHERE id=?",
                (str(amount), source_account_id),
            )
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente=saldo_corrente+? WHERE id=?",
                (str(amount), destination_account_id),
            )
        return source_id, destination_id

    def get_transaction(self, transaction_id: int) -> Transaction:
        """Restituisce un movimento tramite id."""

        row = self.conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (transaction_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Movimento non trovato: {transaction_id}")
        return self._transaction_from_row(row)

    def update_transaction(self, transaction: Transaction) -> None:
        """Aggiorna un movimento manuale e riallinea i saldi dei conti coinvolti."""

        if transaction.id is None:
            raise ValidationError("Per modificare un movimento serve il suo id.")

        old_transaction = self.get_transaction(transaction.id)
        self._ensure_manual_transaction(old_transaction)
        self.get_account(transaction.account_id)
        normalized_transaction = self._normalize_transaction(transaction)

        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente = saldo_corrente - ? WHERE id = ?",
                (str(old_transaction.importo), old_transaction.account_id),
            )
            cursor = self.conn.execute(
                """
                UPDATE transactions
                SET data = ?, account_id = ?, importo = ?, tipo = ?, category_id = ?,
                    descrizione = ?, tags = ?, origine = ?, ambito = ?,
                    imponibile = ?, iva_aliquota = ?, iva_importo = ?
                WHERE id = ?
                """,
                (
                    normalized_transaction.data.isoformat(),
                    normalized_transaction.account_id,
                    str(normalized_transaction.importo),
                    normalized_transaction.tipo,
                    normalized_transaction.category_id,
                    normalized_transaction.descrizione,
                    normalized_transaction.tags,
                    normalized_transaction.origine,
                    normalized_transaction.ambito,
                    str(normalized_transaction.imponibile)
                    if normalized_transaction.imponibile is not None
                    else None,
                    str(normalized_transaction.iva_aliquota),
                    str(normalized_transaction.iva_importo),
                    normalized_transaction.id,
                ),
            )
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente = saldo_corrente + ? WHERE id = ?",
                (str(normalized_transaction.importo), normalized_transaction.account_id),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Movimento non trovato: {transaction.id}")

    def delete_transaction(self, transaction_id: int) -> None:
        """Elimina un movimento manuale e storna il suo effetto dal saldo conto."""

        transaction = self.get_transaction(transaction_id)
        self._ensure_manual_transaction(transaction)

        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente = saldo_corrente - ? WHERE id = ?",
                (str(transaction.importo), transaction.account_id),
            )
            cursor = self.conn.execute(
                "DELETE FROM transactions WHERE id = ?", (transaction_id,)
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Movimento non trovato: {transaction_id}")

    def list_category_period_summary(
        self,
        start_date: date,
        end_date: date,
        scope: str = "tutto",
    ) -> List[CategoryPeriodSummary]:
        """Aggrega entrate e uscite per categoria in un intervallo date."""

        if end_date < start_date:
            raise ValidationError("La data finale non puo essere precedente alla data iniziale.")
        if scope not in {"tutto", "personale", "agricolo"}:
            raise ValidationError("Ambito analisi non valido.")

        conditions = ["t.data >= ?", "t.data <= ?"]
        params: list[object] = [start_date.isoformat(), end_date.isoformat()]
        if scope != "tutto":
            conditions.append("t.ambito = ?")
            params.append(scope)

        rows = self.conn.execute(
            f"""
            SELECT
                t.category_id AS category_id,
                COALESCE(c.macro || ' / ' || c.sotto, 'Senza categoria') AS categoria,
                SUM(CASE WHEN t.tipo = 'entrata' THEN t.importo ELSE 0 END) AS entrate,
                SUM(CASE WHEN t.tipo = 'uscita' THEN ABS(t.importo) ELSE 0 END) AS uscite,
                SUM(t.importo) AS netto,
                COUNT(*) AS movimenti
            FROM transactions t
            LEFT JOIN categories c ON c.id = t.category_id
            WHERE {" AND ".join(conditions)}
            GROUP BY t.category_id, categoria
            ORDER BY ABS(SUM(t.importo)) DESC, categoria
            """,
            params,
        ).fetchall()

        return [
            CategoryPeriodSummary(
                category_id=row["category_id"],
                categoria=row["categoria"],
                entrate=_money(row["entrate"] or "0"),
                uscite=_money(row["uscite"] or "0"),
                netto=_money(row["netto"] or "0"),
                movimenti=int(row["movimenti"]),
            )
            for row in rows
        ]

    def create_monthly_budget(self, budget: MonthlyBudget) -> int:
        """Crea un budget mensile per categoria."""

        normalized = self._normalize_budget(budget)
        self.get_category(normalized.category_id)
        try:
            with self.conn:
                cursor = self.conn.execute(
                    """
                    INSERT INTO monthly_budgets(
                        anno, mese, category_id, importo_previsto, ambito, note
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        normalized.anno,
                        normalized.mese,
                        normalized.category_id,
                        str(normalized.importo_previsto),
                        normalized.ambito,
                        normalized.note,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Esiste gia un budget per questa categoria, mese e ambito."
            ) from exc
        return int(cursor.lastrowid)

    def update_monthly_budget(self, budget: MonthlyBudget) -> None:
        """Aggiorna un budget mensile esistente."""

        if budget.id is None:
            raise ValidationError("Per modificare un budget serve il suo id.")
        normalized = self._normalize_budget(budget)
        self.get_category(normalized.category_id)
        try:
            with self.conn:
                cursor = self.conn.execute(
                    """
                    UPDATE monthly_budgets
                    SET anno = ?, mese = ?, category_id = ?, importo_previsto = ?,
                        ambito = ?, note = ?
                    WHERE id = ?
                    """,
                    (
                        normalized.anno,
                        normalized.mese,
                        normalized.category_id,
                        str(normalized.importo_previsto),
                        normalized.ambito,
                        normalized.note,
                        normalized.id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Esiste gia un budget per questa categoria, mese e ambito."
            ) from exc
        if cursor.rowcount == 0:
            raise NotFoundError(f"Budget non trovato: {budget.id}")

    def delete_monthly_budget(self, budget_id: int) -> None:
        """Elimina un budget mensile."""

        with self.conn:
            cursor = self.conn.execute("DELETE FROM monthly_budgets WHERE id = ?", (budget_id,))
        if cursor.rowcount == 0:
            raise NotFoundError(f"Budget non trovato: {budget_id}")

    def get_monthly_budget(self, budget_id: int) -> MonthlyBudget:
        """Restituisce un budget mensile tramite id."""

        row = self.conn.execute(
            "SELECT * FROM monthly_budgets WHERE id = ?", (budget_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Budget non trovato: {budget_id}")
        return self._budget_from_row(row)

    def list_monthly_budgets(
        self,
        anno: Optional[int] = None,
        mese: Optional[int] = None,
        scope: str = "tutto",
    ) -> List[MonthlyBudget]:
        """Restituisce i budget mensili, opzionalmente filtrati."""

        conditions: list[str] = []
        params: list[object] = []
        if anno is not None:
            conditions.append("anno = ?")
            params.append(anno)
        if mese is not None:
            conditions.append("mese = ?")
            params.append(mese)
        if scope != "tutto":
            if scope not in {"personale", "agricolo"}:
                raise ValidationError("Ambito budget non valido.")
            conditions.append("ambito = ?")
            params.append(scope)

        sql = "SELECT * FROM monthly_budgets"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY anno DESC, mese DESC, ambito, category_id"

        rows = self.conn.execute(sql, params).fetchall()
        return [self._budget_from_row(row) for row in rows]

    def list_budget_progress(
        self,
        anno: int,
        mese: int,
        scope: str = "tutto",
    ) -> List[BudgetProgress]:
        """Confronta budget mensile e uscite reali per categoria."""

        if mese < 1 or mese > 12:
            raise ValidationError("Il mese deve essere compreso tra 1 e 12.")
        if scope not in {"tutto", "personale", "agricolo"}:
            raise ValidationError("Ambito budget non valido.")

        conditions = ["b.anno = ?", "b.mese = ?"]
        params: list[object] = [anno, mese]
        if scope != "tutto":
            conditions.append("b.ambito = ?")
            params.append(scope)

        rows = self.conn.execute(
            f"""
            SELECT
                b.id AS budget_id,
                b.anno,
                b.mese,
                b.category_id,
                c.macro || ' / ' || c.sotto AS categoria,
                b.ambito,
                b.importo_previsto,
                b.note,
                COALESCE(SUM(
                    CASE
                        WHEN t.tipo = 'uscita' THEN ABS(t.importo)
                        ELSE 0
                    END
                ), 0) AS speso
            FROM monthly_budgets b
            JOIN categories c ON c.id = b.category_id
            LEFT JOIN transactions t
                ON t.category_id = b.category_id
                AND t.ambito = b.ambito
                AND CAST(strftime('%Y', t.data) AS INTEGER) = b.anno
                AND CAST(strftime('%m', t.data) AS INTEGER) = b.mese
            WHERE {" AND ".join(conditions)}
            GROUP BY b.id
            ORDER BY b.ambito, c.macro, c.sotto
            """,
            params,
        ).fetchall()

        progress: list[BudgetProgress] = []
        for row in rows:
            planned = _money(row["importo_previsto"])
            spent = _money(row["speso"] or "0")
            residual = planned - spent
            percentage = (spent / planned * Decimal("100")).quantize(Decimal("0.01"))
            progress.append(
                BudgetProgress(
                    budget_id=int(row["budget_id"]),
                    anno=int(row["anno"]),
                    mese=int(row["mese"]),
                    category_id=int(row["category_id"]),
                    categoria=row["categoria"],
                    ambito=row["ambito"],
                    importo_previsto=planned,
                    speso=spent,
                    residuo=residual,
                    percentuale=percentage,
                    note=row["note"],
                )
            )
        return progress

    def create_debt(self, debt: Debt) -> int:
        """Crea un debito, mutuo o finanziamento."""

        if debt.capitale_residuo < 0:
            raise ValidationError("Il capitale residuo non puo essere negativo.")
        normalized_debt = self._normalize_debt(debt)
        if normalized_debt.rata <= 0:
            raise ValidationError("La rata deve essere maggiore di zero.")

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO debts(
                    nome, creditore, capitale_iniziale, capitale_residuo, tasso_annuo, rata,
                    frequenza, data_inizio, data_fine_prevista, account_id, stato, note,
                    tipo_debito, modalita_rata, durata_mesi, limite_fido, frequenza_interessi,
                    prossima_scadenza, crea_scadenza_automatica, ambito
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_debt.nome,
                    normalized_debt.creditore,
                    str(normalized_debt.capitale_iniziale),
                    str(normalized_debt.capitale_residuo),
                    str(normalized_debt.tasso_annuo),
                    str(normalized_debt.rata),
                    normalized_debt.frequenza,
                    normalized_debt.data_inizio.isoformat(),
                    normalized_debt.data_fine_prevista.isoformat()
                    if normalized_debt.data_fine_prevista
                    else None,
                    normalized_debt.account_id,
                    normalized_debt.stato,
                    normalized_debt.note,
                    normalized_debt.tipo_debito,
                    normalized_debt.modalita_rata,
                    normalized_debt.durata_mesi,
                    str(normalized_debt.limite_fido)
                    if normalized_debt.limite_fido is not None
                    else None,
                    normalized_debt.frequenza_interessi,
                    normalized_debt.prossima_scadenza.isoformat()
                    if normalized_debt.prossima_scadenza
                    else None,
                    int(normalized_debt.crea_scadenza_automatica),
                    normalized_debt.ambito,
                ),
            )
            debt_id = int(cursor.lastrowid)
            if normalized_debt.crea_scadenza_automatica and normalized_debt.prossima_scadenza:
                self._create_debt_schedule(normalized_debt)
        return debt_id

    def get_debt(self, debt_id: int) -> Debt:
        """Restituisce un debito tramite id."""

        row = self.conn.execute("SELECT * FROM debts WHERE id = ?", (debt_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Debito non trovato: {debt_id}")
        return self._debt_from_row(row)

    def update_debt(self, debt: Debt) -> None:
        """Aggiorna un debito, mutuo, finanziamento o fido."""

        if debt.id is None:
            raise ValidationError("Per modificare un debito serve il suo id.")
        if debt.capitale_residuo < 0:
            raise ValidationError("Il capitale residuo non puo essere negativo.")

        normalized_debt = self._normalize_debt(debt)
        if normalized_debt.rata <= 0:
            raise ValidationError("La rata deve essere maggiore di zero.")

        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE debts
                SET nome = ?, creditore = ?, capitale_iniziale = ?, capitale_residuo = ?,
                    tasso_annuo = ?, rata = ?, frequenza = ?, data_inizio = ?,
                    data_fine_prevista = ?, account_id = ?, stato = ?, note = ?,
                    tipo_debito = ?, modalita_rata = ?, durata_mesi = ?, limite_fido = ?,
                    frequenza_interessi = ?, prossima_scadenza = ?,
                    crea_scadenza_automatica = ?, ambito = ?
                WHERE id = ?
                """,
                (
                    normalized_debt.nome,
                    normalized_debt.creditore,
                    str(normalized_debt.capitale_iniziale),
                    str(normalized_debt.capitale_residuo),
                    str(normalized_debt.tasso_annuo),
                    str(normalized_debt.rata),
                    normalized_debt.frequenza,
                    normalized_debt.data_inizio.isoformat(),
                    normalized_debt.data_fine_prevista.isoformat()
                    if normalized_debt.data_fine_prevista
                    else None,
                    normalized_debt.account_id,
                    normalized_debt.stato,
                    normalized_debt.note,
                    normalized_debt.tipo_debito,
                    normalized_debt.modalita_rata,
                    normalized_debt.durata_mesi,
                    str(normalized_debt.limite_fido)
                    if normalized_debt.limite_fido is not None
                    else None,
                    normalized_debt.frequenza_interessi,
                    normalized_debt.prossima_scadenza.isoformat()
                    if normalized_debt.prossima_scadenza
                    else None,
                    int(normalized_debt.crea_scadenza_automatica),
                    normalized_debt.ambito,
                    normalized_debt.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Debito non trovato: {debt.id}")

    def delete_debt(self, debt_id: int) -> None:
        """Elimina un debito."""

        with self.conn:
            cursor = self.conn.execute("DELETE FROM debts WHERE id = ?", (debt_id,))
        if cursor.rowcount == 0:
            raise NotFoundError(f"Debito non trovato: {debt_id}")

    def list_debts(self, only_active: bool = True) -> List[Debt]:
        """Restituisce i debiti."""

        sql = "SELECT * FROM debts"
        params: tuple[object, ...] = ()
        if only_active:
            sql += " WHERE stato = ?"
            params = ("attivo",)
        sql += " ORDER BY nome"

        rows = self.conn.execute(sql, params).fetchall()
        return [self._debt_from_row(row) for row in rows]

    def create_schedule_item(self, item: ScheduleItem) -> int:
        """Crea una scadenza futura."""

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO schedule_items(
                    descrizione, importo, data_scadenza, stato, priorita,
                    category_id, account_id, ricorrenza, ambito, includi_dashboard,
                    imponibile, iva_aliquota, iva_importo, generated_from_id,
                    generated_next_id, payment_transaction_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.descrizione,
                    str(item.importo),
                    item.data_scadenza.isoformat(),
                    item.stato,
                    item.priorita,
                    item.category_id,
                    item.account_id,
                    item.ricorrenza,
                    item.ambito,
                    int(item.includi_dashboard),
                    str(item.imponibile) if item.imponibile is not None else None,
                    str(item.iva_aliquota),
                    str(item.iva_importo),
                    item.generated_from_id,
                    item.generated_next_id,
                    item.payment_transaction_id,
                ),
            )
        return int(cursor.lastrowid)

    def get_schedule_item(self, item_id: int) -> ScheduleItem:
        """Restituisce una scadenza tramite id."""

        row = self.conn.execute("SELECT * FROM schedule_items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Scadenza non trovata: {item_id}")
        return self._schedule_from_row(row)

    def update_schedule_item(self, item: ScheduleItem) -> None:
        """Aggiorna una scadenza."""

        if item.id is None:
            raise ValidationError("Per modificare una scadenza serve il suo id.")

        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE schedule_items
                SET descrizione = ?, importo = ?, data_scadenza = ?, stato = ?,
                    priorita = ?, category_id = ?, account_id = ?, ricorrenza = ?,
                    ambito = ?, includi_dashboard = ?, imponibile = ?,
                    iva_aliquota = ?, iva_importo = ?, generated_from_id = ?,
                    generated_next_id = ?, payment_transaction_id = ?
                WHERE id = ?
                """,
                (
                    item.descrizione,
                    str(item.importo),
                    item.data_scadenza.isoformat(),
                    item.stato,
                    item.priorita,
                    item.category_id,
                    item.account_id,
                    item.ricorrenza,
                    item.ambito,
                    int(item.includi_dashboard),
                    str(item.imponibile) if item.imponibile is not None else None,
                    str(item.iva_aliquota),
                    str(item.iva_importo),
                    item.generated_from_id,
                    item.generated_next_id,
                    item.payment_transaction_id,
                    item.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Scadenza non trovata: {item.id}")
        if item.stato == "pagata":
            self._ensure_schedule_payment(item.id)
            self._ensure_next_schedule(item.id)

    def delete_schedule_item(self, item_id: int) -> None:
        """Elimina una scadenza."""

        with self.conn:
            cursor = self.conn.execute("DELETE FROM schedule_items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise NotFoundError(f"Scadenza non trovata: {item_id}")

    def mark_schedule_paid(
        self, item_id: int, account_id: Optional[int] = None
    ) -> Optional[int]:
        """Marca una scadenza come pagata e genera la prossima se e ricorrente."""

        item = self.get_schedule_item(item_id)
        if item.stato == "pagata":
            self._ensure_schedule_payment(item_id, account_id)
            return item.generated_next_id

        payment_transaction_id = self._ensure_schedule_payment(item_id, account_id)
        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE schedule_items
                SET stato = ?, payment_transaction_id = ?
                WHERE id = ?
                """,
                ("pagata", payment_transaction_id, item_id),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Scadenza non trovata: {item_id}")
        return self._ensure_next_schedule(item_id)

    def pay_debt(
        self, debt_id: int, account_id: int, amount: Decimal, payment_date: Optional[date] = None
    ) -> int:
        """Registra un pagamento su un debito e riduce il capitale residuo."""

        if amount <= 0:
            raise ValidationError("L'importo del pagamento deve essere maggiore di zero.")

        debt = self.get_debt(debt_id)
        self.get_account(account_id)
        paid_amount = min(amount, debt.capitale_residuo)
        new_residual = debt.capitale_residuo - paid_amount
        new_state = "chiuso" if new_residual <= 0 else "attivo"
        movement_amount = -abs(paid_amount)

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO transactions(
                    data, account_id, importo, tipo, category_id, descrizione, tags, origine,
                    ambito, imponibile, iva_aliquota, iva_importo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    (payment_date or date.today()).isoformat(),
                    account_id,
                    str(movement_amount),
                    "uscita",
                    None,
                    f"Pagamento debito: {debt.nome}",
                    "",
                    f"debito:{debt.id}",
                    debt.ambito,
                    None,
                    "0",
                    "0",
                ),
            )
            self.conn.execute(
                "UPDATE accounts SET saldo_corrente = saldo_corrente + ? WHERE id = ?",
                (str(movement_amount), account_id),
            )
            self.conn.execute(
                "UPDATE debts SET capitale_residuo = ?, stato = ? WHERE id = ?",
                (str(new_residual), new_state, debt_id),
            )
        return int(cursor.lastrowid)

    def _ensure_schedule_payment(
        self, item_id: int, account_id: Optional[int] = None
    ) -> Optional[int]:
        """Crea una sola volta il movimento collegato a una scadenza."""

        item = self.get_schedule_item(item_id)
        payment_account_id = account_id if account_id is not None else item.account_id
        if payment_account_id is None:
            return item.payment_transaction_id
        if item.payment_transaction_id is not None:
            return item.payment_transaction_id

        with self.conn:
            if payment_account_id != item.account_id:
                self.conn.execute(
                    "UPDATE schedule_items SET account_id = ? WHERE id = ?",
                    (payment_account_id, item.id),
                )
                item = self.get_schedule_item(item_id)
            payment_transaction_id = self._create_schedule_payment_transaction(
                item, payment_account_id
            )
            self.conn.execute(
                "UPDATE schedule_items SET payment_transaction_id = ? WHERE id = ?",
                (payment_transaction_id, item.id),
            )
        return payment_transaction_id

    def list_schedule_items(
        self, stato: Optional[str] = None, until: Optional[date] = None
    ) -> List[ScheduleItem]:
        """Restituisce le scadenze, opzionalmente filtrate per stato e data."""

        conditions: list[str] = []
        params: list[object] = []

        if stato:
            conditions.append("stato = ?")
            params.append(stato)
        if until:
            conditions.append("data_scadenza <= ?")
            params.append(until.isoformat())

        sql = "SELECT * FROM schedule_items"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY data_scadenza, priorita DESC"

        rows = self.conn.execute(sql, params).fetchall()
        return [self._schedule_from_row(row) for row in rows]

    def seed_default_categories(self) -> None:
        """Inserisce categorie iniziali utili per partire subito."""

        defaults = [
            ("Casa", "Mutuo"),
            ("Casa", "Bollette"),
            ("Debiti", "Rata finanziamento"),
            ("Agricoltura", "Carburante"),
            ("Agricoltura", "Manutenzione"),
            ("Agricoltura", "IVA"),
            ("Agricoltura", "Fatture fornitori"),
            ("Banca", "Interessi fido"),
            ("Investimenti", "PAC"),
            ("Reddito", "Stipendio"),
        ]
        for macro, sotto in defaults:
            self.create_category(Category(id=None, macro=macro, sotto=sotto))

    @staticmethod
    def _account_from_row(row: sqlite3.Row) -> Account:
        return Account(
            id=row["id"],
            nome=row["nome"],
            tipo=row["tipo"],
            saldo_iniziale=_money(row["saldo_iniziale"]),
            saldo_corrente=_money(row["saldo_corrente"]),
            valuta=row["valuta"],
            attivo=bool(row["attivo"]),
            note=row["note"],
            ambito=row["ambito"],
            includi_dashboard=bool(row["includi_dashboard"]),
            iva_attiva=bool(row["iva_attiva"]),
        )

    @staticmethod
    def _category_from_row(row: sqlite3.Row) -> Category:
        return Category(
            id=row["id"],
            macro=row["macro"],
            sotto=row["sotto"],
            attivo=bool(row["attivo"]),
        )

    @staticmethod
    def _transaction_from_row(row: sqlite3.Row) -> Transaction:
        return Transaction(
            id=row["id"],
            data=date.fromisoformat(row["data"]),
            account_id=row["account_id"],
            importo=_money(row["importo"]),
            tipo=row["tipo"],
            category_id=row["category_id"],
            descrizione=row["descrizione"],
            tags=row["tags"],
            origine=row["origine"],
            ambito=row["ambito"],
            imponibile=_money(row["imponibile"]) if row["imponibile"] is not None else None,
            iva_aliquota=_money(row["iva_aliquota"]),
            iva_importo=_money(row["iva_importo"]),
        )

    @staticmethod
    def _budget_from_row(row: sqlite3.Row) -> MonthlyBudget:
        return MonthlyBudget(
            id=row["id"],
            anno=int(row["anno"]),
            mese=int(row["mese"]),
            category_id=int(row["category_id"]),
            importo_previsto=_money(row["importo_previsto"]),
            ambito=row["ambito"],
            note=row["note"],
        )

    def _ensure_next_schedule(self, item_id: int) -> Optional[int]:
        """Crea una sola prossima scadenza per una scadenza ricorrente pagata."""

        item = self.get_schedule_item(item_id)
        if item.generated_next_id is not None:
            return item.generated_next_id

        next_date = next_due_date(item.data_scadenza, item.ricorrenza)
        if next_date is None:
            return None

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO schedule_items(
                    descrizione, importo, data_scadenza, stato, priorita,
                    category_id, account_id, ricorrenza, ambito, includi_dashboard,
                    imponibile, iva_aliquota, iva_importo, generated_from_id,
                    generated_next_id, payment_transaction_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.descrizione,
                    str(item.importo),
                    next_date.isoformat(),
                    "aperta",
                    item.priorita,
                    item.category_id,
                    item.account_id,
                    item.ricorrenza,
                    item.ambito,
                    int(item.includi_dashboard),
                    str(item.imponibile) if item.imponibile is not None else None,
                    str(item.iva_aliquota),
                    str(item.iva_importo),
                    item.id,
                    None,
                    None,
                ),
            )
            next_id = int(cursor.lastrowid)
            self.conn.execute(
                "UPDATE schedule_items SET generated_next_id = ? WHERE id = ?",
                (next_id, item.id),
            )
        return next_id

    def _create_schedule_payment_transaction(self, item: ScheduleItem, account_id: int) -> int:
        """Registra il movimento di uscita collegato al pagamento di una scadenza."""

        amount = -abs(item.importo)
        cursor = self.conn.execute(
            """
            INSERT INTO transactions(
                data, account_id, importo, tipo, category_id, descrizione, tags, origine,
                ambito, imponibile, iva_aliquota, iva_importo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                date.today().isoformat(),
                account_id,
                str(amount),
                "uscita",
                item.category_id,
                f"Pagamento scadenza: {item.descrizione}",
                "",
                f"scadenza:{item.id}",
                item.ambito,
                str(item.imponibile) if item.imponibile is not None else None,
                str(item.iva_aliquota),
                str(item.iva_importo),
            ),
        )
        self.conn.execute(
            "UPDATE accounts SET saldo_corrente = saldo_corrente + ? WHERE id = ?",
            (str(amount), account_id),
        )
        return int(cursor.lastrowid)

    @staticmethod
    def _debt_from_row(row: sqlite3.Row) -> Debt:
        return Debt(
            id=row["id"],
            nome=row["nome"],
            creditore=row["creditore"],
            capitale_iniziale=_money(row["capitale_iniziale"]),
            capitale_residuo=_money(row["capitale_residuo"]),
            tasso_annuo=_money(row["tasso_annuo"]),
            rata=_money(row["rata"]),
            frequenza=row["frequenza"],
            data_inizio=date.fromisoformat(row["data_inizio"]),
            data_fine_prevista=(
                date.fromisoformat(row["data_fine_prevista"])
                if row["data_fine_prevista"]
                else None
            ),
            account_id=row["account_id"],
            stato=row["stato"],
            note=row["note"],
            tipo_debito=row["tipo_debito"],
            modalita_rata=row["modalita_rata"],
            durata_mesi=row["durata_mesi"],
            limite_fido=_money(row["limite_fido"]) if row["limite_fido"] is not None else None,
            frequenza_interessi=row["frequenza_interessi"],
            prossima_scadenza=(
                date.fromisoformat(row["prossima_scadenza"]) if row["prossima_scadenza"] else None
            ),
            crea_scadenza_automatica=bool(row["crea_scadenza_automatica"]),
            ambito=row["ambito"],
        )

    @staticmethod
    def _schedule_from_row(row: sqlite3.Row) -> ScheduleItem:
        return ScheduleItem(
            id=row["id"],
            descrizione=row["descrizione"],
            importo=_money(row["importo"]),
            data_scadenza=date.fromisoformat(row["data_scadenza"]),
            stato=row["stato"],
            priorita=row["priorita"],
            category_id=row["category_id"],
            account_id=row["account_id"],
            ricorrenza=row["ricorrenza"],
            ambito=row["ambito"],
            includi_dashboard=bool(row["includi_dashboard"]),
            imponibile=_money(row["imponibile"]) if row["imponibile"] is not None else None,
            iva_aliquota=_money(row["iva_aliquota"]),
            iva_importo=_money(row["iva_importo"]),
            generated_from_id=(
                row["generated_from_id"] if "generated_from_id" in row.keys() else None
            ),
            generated_next_id=(
                row["generated_next_id"] if "generated_next_id" in row.keys() else None
            ),
            payment_transaction_id=(
                row["payment_transaction_id"] if "payment_transaction_id" in row.keys() else None
            ),
        )

    @staticmethod
    def _normalize_category(category: Category) -> Category:
        macro = category.macro.strip()
        sotto = category.sotto.strip()
        if not macro:
            raise ValidationError("La macro-categoria e obbligatoria.")
        if not sotto:
            raise ValidationError("La sotto-categoria e obbligatoria.")
        return Category(id=category.id, macro=macro, sotto=sotto, attivo=category.attivo)

    @staticmethod
    def _normalize_transaction(transaction: Transaction) -> Transaction:
        """Rende coerente il segno dell'importo con il tipo movimento."""

        if transaction.tipo not in {"entrata", "uscita"}:
            raise ValidationError("Il tipo movimento deve essere 'entrata' o 'uscita'.")
        if transaction.importo == 0:
            raise ValidationError("L'importo movimento deve essere diverso da zero.")
        if not transaction.descrizione.strip():
            raise ValidationError("La descrizione movimento e obbligatoria.")

        amount = abs(transaction.importo)
        if transaction.tipo == "uscita":
            amount = -amount

        return Transaction(
            id=transaction.id,
            data=transaction.data,
            account_id=transaction.account_id,
            importo=amount,
            tipo=transaction.tipo,
            category_id=transaction.category_id,
            descrizione=transaction.descrizione.strip(),
            tags=transaction.tags,
            origine=transaction.origine,
            ambito=transaction.ambito,
            imponibile=transaction.imponibile,
            iva_aliquota=transaction.iva_aliquota,
            iva_importo=transaction.iva_importo,
        )

    @staticmethod
    def _normalize_budget(budget: MonthlyBudget) -> MonthlyBudget:
        """Valida e normalizza un budget mensile."""

        if budget.anno < 2000 or budget.anno > 2100:
            raise ValidationError("L'anno budget non e valido.")
        if budget.mese < 1 or budget.mese > 12:
            raise ValidationError("Il mese deve essere compreso tra 1 e 12.")
        if budget.importo_previsto <= 0:
            raise ValidationError("Il budget mensile deve essere maggiore di zero.")
        if budget.ambito not in {"personale", "agricolo"}:
            raise ValidationError("Ambito budget non valido.")
        return MonthlyBudget(
            id=budget.id,
            anno=budget.anno,
            mese=budget.mese,
            category_id=budget.category_id,
            importo_previsto=budget.importo_previsto,
            ambito=budget.ambito,
            note=budget.note.strip(),
        )

    @staticmethod
    def _ensure_manual_transaction(transaction: Transaction) -> None:
        """Blocca modifiche dirette a movimenti generati da altri moduli."""

        if transaction.origine != "manuale":
            raise ValidationError(
                "Puoi modificare o eliminare solo movimenti manuali. "
                "I movimenti generati da scadenze o debiti vanno gestiti dal modulo di origine."
            )

    def _normalize_debt(self, debt: Debt) -> Debt:
        """Applica le regole automatiche prima del salvataggio."""

        rata = debt.rata
        if debt.tipo_debito == "fido":
            rata = estimate_credit_line_interest(
                used_amount=debt.capitale_residuo,
                annual_rate_percent=debt.tasso_annuo,
                months=self._frequency_to_months(debt.frequenza_interessi),
            )
        elif debt.modalita_rata == "automatica":
            if not debt.durata_mesi:
                raise ValidationError("Per la rata automatica devi indicare la durata in mesi.")
            rata = calculate_amortized_payment(
                principal=debt.capitale_residuo,
                annual_rate_percent=debt.tasso_annuo,
                duration_months=debt.durata_mesi,
            )

        return Debt(
            id=debt.id,
            nome=debt.nome,
            creditore=debt.creditore,
            capitale_iniziale=debt.capitale_iniziale,
            capitale_residuo=debt.capitale_residuo,
            tasso_annuo=debt.tasso_annuo,
            rata=rata,
            frequenza=debt.frequenza,
            data_inizio=debt.data_inizio,
            data_fine_prevista=debt.data_fine_prevista,
            account_id=debt.account_id,
            stato=debt.stato,
            note=debt.note,
            tipo_debito=debt.tipo_debito,
            modalita_rata=debt.modalita_rata,
            durata_mesi=debt.durata_mesi,
            limite_fido=debt.limite_fido,
            frequenza_interessi=debt.frequenza_interessi,
            prossima_scadenza=debt.prossima_scadenza,
            crea_scadenza_automatica=debt.crea_scadenza_automatica,
            ambito=debt.ambito,
        )

    def _create_debt_schedule(self, debt: Debt) -> None:
        """Crea la prima scadenza collegata a debito o fido."""

        descrizione = f"{debt.nome} - interessi fido" if debt.tipo_debito == "fido" else debt.nome
        self.conn.execute(
            """
            INSERT INTO schedule_items(
                descrizione, importo, data_scadenza, stato, priorita,
                category_id, account_id, ricorrenza, ambito, includi_dashboard,
                imponibile, iva_aliquota, iva_importo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                descrizione,
                str(debt.rata),
                debt.prossima_scadenza.isoformat(),
                "aperta",
                "alta",
                None,
                debt.account_id,
                debt.frequenza if debt.tipo_debito != "fido" else debt.frequenza_interessi,
                debt.ambito,
                1,
                None,
                "0",
                "0",
            ),
        )

    @staticmethod
    def _frequency_to_months(frequency: str) -> int:
        if frequency == "trimestrale":
            return 3
        if frequency == "annuale":
            return 12
        return 1
