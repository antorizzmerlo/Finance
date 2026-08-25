"""Repository SQLite dedicato a investimenti e PAC."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import sqlite3
from typing import Optional

from core.errors import NotFoundError, ValidationError
from features.investments.models import (
    Asset,
    Broker,
    InvestmentOperation,
    PacPayment,
    PacPlan,
    PacProjection,
    Position,
)


CENT = Decimal("0.01")


def _decimal(value: object) -> Decimal:
    return Decimal(str(value))


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class InvestmentRepository:
    """Gestisce portafoglio e piani di accumulo in transazioni SQLite."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create_broker(self, broker: Broker) -> int:
        nome = broker.nome.strip()
        if not nome:
            raise ValidationError("Il nome del broker e obbligatorio.")
        try:
            with self.conn:
                cursor = self.conn.execute(
                    "INSERT INTO brokers(nome, liquidita, note, attivo) VALUES (?, ?, ?, ?)",
                    (nome, str(broker.liquidita), broker.note.strip(), int(broker.attivo)),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Esiste gia un broker con questo nome.") from exc
        return int(cursor.lastrowid)

    def list_brokers(self, only_active: bool = False) -> list[Broker]:
        sql = "SELECT * FROM brokers"
        params: tuple[object, ...] = ()
        if only_active:
            sql += " WHERE attivo = ?"
            params = (1,)
        rows = self.conn.execute(sql + " ORDER BY nome", params).fetchall()
        return [self._broker(row) for row in rows]

    def get_broker(self, broker_id: int) -> Broker:
        row = self.conn.execute("SELECT * FROM brokers WHERE id = ?", (broker_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Broker non trovato: {broker_id}")
        return self._broker(row)

    def update_broker(self, broker: Broker) -> None:
        if broker.id is None or not broker.nome.strip():
            raise ValidationError("Broker non valido.")
        with self.conn:
            cursor = self.conn.execute(
                "UPDATE brokers SET nome=?, liquidita=?, note=?, attivo=? WHERE id=?",
                (
                    broker.nome.strip(),
                    str(broker.liquidita),
                    broker.note.strip(),
                    int(broker.attivo),
                    broker.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Broker non trovato: {broker.id}")

    def create_asset(self, asset: Asset) -> int:
        simbolo = asset.simbolo.strip().upper()
        if not simbolo or not asset.nome.strip():
            raise ValidationError("Simbolo e nome dell'asset sono obbligatori.")
        if asset.prezzo_corrente < 0:
            raise ValidationError("Il prezzo corrente non puo essere negativo.")
        try:
            with self.conn:
                cursor = self.conn.execute(
                    """
                    INSERT INTO assets(simbolo, nome, tipo, valuta, prezzo_corrente, attivo)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        simbolo,
                        asset.nome.strip(),
                        asset.tipo,
                        asset.valuta,
                        str(asset.prezzo_corrente),
                        int(asset.attivo),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Esiste gia un asset con questo simbolo.") from exc
        return int(cursor.lastrowid)

    def list_assets(self, only_active: bool = False) -> list[Asset]:
        sql = "SELECT * FROM assets"
        params: tuple[object, ...] = ()
        if only_active:
            sql += " WHERE attivo = ?"
            params = (1,)
        rows = self.conn.execute(sql + " ORDER BY simbolo", params).fetchall()
        return [self._asset(row) for row in rows]

    def get_asset(self, asset_id: int) -> Asset:
        row = self.conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Asset non trovato: {asset_id}")
        return self._asset(row)

    def update_asset(self, asset: Asset) -> None:
        if asset.id is None or not asset.simbolo.strip() or not asset.nome.strip():
            raise ValidationError("Asset non valido.")
        if asset.prezzo_corrente < 0:
            raise ValidationError("Il prezzo corrente non puo essere negativo.")
        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE assets SET simbolo=?, nome=?, tipo=?, valuta=?, prezzo_corrente=?, attivo=?
                WHERE id=?
                """,
                (
                    asset.simbolo.strip().upper(),
                    asset.nome.strip(),
                    asset.tipo,
                    asset.valuta,
                    str(asset.prezzo_corrente),
                    int(asset.attivo),
                    asset.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"Asset non trovato: {asset.id}")

    def register_operation(self, operation: InvestmentOperation) -> int:
        """Registra acquisto, vendita o dividendo e calcola la plusvalenza."""

        self.get_broker(operation.broker_id)
        self.get_asset(operation.asset_id)
        tipo = operation.tipo.lower().strip()
        if tipo not in {"acquisto", "vendita", "dividendo"}:
            raise ValidationError("Tipo operazione investimento non valido.")
        if operation.commissioni < 0:
            raise ValidationError("Le commissioni non possono essere negative.")

        quantity = operation.quantita
        price = operation.prezzo
        if tipo in {"acquisto", "vendita"} and (quantity <= 0 or price <= 0):
            raise ValidationError("Quantita e prezzo devono essere maggiori di zero.")
        if tipo == "dividendo" and operation.importo <= 0:
            raise ValidationError("Il dividendo deve essere maggiore di zero.")

        position = self.get_position(operation.broker_id, operation.asset_id)
        plusvalenza = Decimal("0")
        if tipo == "vendita":
            if position is None or quantity > position.quantita:
                raise ValidationError("Quantita venduta superiore alla posizione disponibile.")
            plusvalenza = _money((price - position.pma) * quantity - operation.commissioni)

        gross = quantity * price
        if tipo == "acquisto":
            amount = _money(gross + operation.commissioni)
            liquidity_delta = -amount
        elif tipo == "vendita":
            amount = _money(gross - operation.commissioni)
            liquidity_delta = amount
        else:
            amount = _money(operation.importo)
            liquidity_delta = amount

        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO investment_operations(
                    data, broker_id, asset_id, tipo, quantita, prezzo, commissioni,
                    importo, plusvalenza, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    operation.data.isoformat(),
                    operation.broker_id,
                    operation.asset_id,
                    tipo,
                    str(quantity),
                    str(price),
                    str(operation.commissioni),
                    str(amount),
                    str(plusvalenza),
                    operation.note.strip(),
                ),
            )
            self.conn.execute(
                "UPDATE brokers SET liquidita = liquidita + ? WHERE id = ?",
                (str(liquidity_delta), operation.broker_id),
            )
        return int(cursor.lastrowid)

    def list_operations(self, limit: int = 500) -> list[InvestmentOperation]:
        rows = self.conn.execute(
            "SELECT * FROM investment_operations ORDER BY data DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._operation(row) for row in rows]

    def get_position(self, broker_id: int, asset_id: int) -> Optional[Position]:
        positions = self.list_positions(broker_id=broker_id, include_zero=True)
        return next((item for item in positions if item.asset_id == asset_id), None)

    def list_positions(
        self, broker_id: Optional[int] = None, include_zero: bool = False
    ) -> list[Position]:
        """Ricostruisce quantita e PMA con metodo del costo medio ponderato."""

        conditions = "WHERE o.tipo IN ('acquisto', 'vendita')"
        params: list[object] = []
        if broker_id is not None:
            conditions += " AND o.broker_id = ?"
            params.append(broker_id)
        rows = self.conn.execute(
            f"""
            SELECT o.*, b.nome AS broker_nome, a.simbolo, a.nome AS asset_nome,
                   a.prezzo_corrente
            FROM investment_operations o
            JOIN brokers b ON b.id=o.broker_id
            JOIN assets a ON a.id=o.asset_id
            {conditions}
            ORDER BY o.data, o.id
            """,
            params,
        ).fetchall()

        states: dict[tuple[int, int], dict[str, object]] = {}
        for row in rows:
            key = (int(row["broker_id"]), int(row["asset_id"]))
            state = states.setdefault(
                key,
                {
                    "broker": row["broker_nome"],
                    "simbolo": row["simbolo"],
                    "nome": row["asset_nome"],
                    "prezzo": _decimal(row["prezzo_corrente"]),
                    "quantita": Decimal("0"),
                    "costo": Decimal("0"),
                },
            )
            qty = _decimal(row["quantita"])
            if row["tipo"] == "acquisto":
                state["costo"] = _decimal(state["costo"]) + _decimal(row["importo"])
                state["quantita"] = _decimal(state["quantita"]) + qty
            else:
                old_qty = _decimal(state["quantita"])
                pma = _decimal(state["costo"]) / old_qty if old_qty else Decimal("0")
                state["quantita"] = old_qty - qty
                state["costo"] = max(Decimal("0"), _decimal(state["costo"]) - pma * qty)

        result: list[Position] = []
        for (current_broker_id, asset_id), state in states.items():
            quantity = _decimal(state["quantita"])
            if quantity <= 0 and not include_zero:
                continue
            cost = _decimal(state["costo"])
            average = cost / quantity if quantity > 0 else Decimal("0")
            current_price = _decimal(state["prezzo"])
            value = _money(quantity * current_price)
            invested = _money(cost)
            result.append(
                Position(
                    broker_id=current_broker_id,
                    broker=str(state["broker"]),
                    asset_id=asset_id,
                    simbolo=str(state["simbolo"]),
                    nome=str(state["nome"]),
                    quantita=quantity,
                    pma=_money(average),
                    prezzo_corrente=current_price,
                    valore=value,
                    capitale_investito=invested,
                    risultato=_money(value - invested),
                )
            )
        return sorted(result, key=lambda item: (item.broker, item.simbolo))

    def portfolio_value(self) -> Decimal:
        broker_cash = sum((item.liquidita for item in self.list_brokers()), Decimal("0"))
        positions = sum((item.valore for item in self.list_positions()), Decimal("0"))
        return _money(broker_cash + positions)

    def create_pac(self, plan: PacPlan) -> int:
        self.get_broker(plan.broker_id)
        self.get_asset(plan.asset_id)
        if not plan.nome.strip() or plan.importo_periodico <= 0:
            raise ValidationError("Nome e importo periodico del PAC sono obbligatori.")
        if plan.frequenza not in {"mensile", "trimestrale", "semestrale", "annuale"}:
            raise ValidationError("Frequenza PAC non valida.")
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT INTO pac_plans(
                    nome, broker_id, asset_id, importo_periodico, frequenza,
                    data_inizio, rendimento_atteso, attivo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan.nome.strip(),
                    plan.broker_id,
                    plan.asset_id,
                    str(plan.importo_periodico),
                    plan.frequenza,
                    plan.data_inizio.isoformat(),
                    str(plan.rendimento_atteso),
                    int(plan.attivo),
                ),
            )
        return int(cursor.lastrowid)

    def list_pac(self, only_active: bool = False) -> list[PacPlan]:
        sql = "SELECT * FROM pac_plans"
        params: tuple[object, ...] = ()
        if only_active:
            sql += " WHERE attivo = ?"
            params = (1,)
        rows = self.conn.execute(sql + " ORDER BY nome", params).fetchall()
        return [self._pac(row) for row in rows]

    def get_pac(self, pac_id: int) -> PacPlan:
        row = self.conn.execute("SELECT * FROM pac_plans WHERE id=?", (pac_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"PAC non trovato: {pac_id}")
        return self._pac(row)

    def update_pac(self, plan: PacPlan) -> None:
        if plan.id is None or not plan.nome.strip() or plan.importo_periodico <= 0:
            raise ValidationError("PAC non valido.")
        with self.conn:
            cursor = self.conn.execute(
                """
                UPDATE pac_plans SET nome=?, broker_id=?, asset_id=?, importo_periodico=?,
                    frequenza=?, data_inizio=?, rendimento_atteso=?, attivo=? WHERE id=?
                """,
                (
                    plan.nome.strip(), plan.broker_id, plan.asset_id,
                    str(plan.importo_periodico), plan.frequenza, plan.data_inizio.isoformat(),
                    str(plan.rendimento_atteso), int(plan.attivo), plan.id,
                ),
            )
        if cursor.rowcount == 0:
            raise NotFoundError(f"PAC non trovato: {plan.id}")

    def register_pac_payment(self, payment: PacPayment) -> int:
        self.get_pac(payment.pac_id)
        if payment.importo <= 0:
            raise ValidationError("Il versamento PAC deve essere maggiore di zero.")
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO pac_payments(pac_id, data, importo, note) VALUES (?, ?, ?, ?)",
                (payment.pac_id, payment.data.isoformat(), str(payment.importo), payment.note.strip()),
            )
        return int(cursor.lastrowid)

    def list_pac_payments(self, pac_id: Optional[int] = None) -> list[PacPayment]:
        sql = "SELECT * FROM pac_payments"
        params: tuple[object, ...] = ()
        if pac_id is not None:
            sql += " WHERE pac_id=?"
            params = (pac_id,)
        rows = self.conn.execute(sql + " ORDER BY data DESC, id DESC", params).fetchall()
        return [self._pac_payment(row) for row in rows]

    def simulate_pac(self, pac_id: int, years: int) -> PacProjection:
        plan = self.get_pac(pac_id)
        if years <= 0 or years > 60:
            raise ValidationError("La simulazione PAC deve essere tra 1 e 60 anni.")
        frequency_months = {"mensile": 1, "trimestrale": 3, "semestrale": 6, "annuale": 12}
        step = frequency_months[plan.frequenza]
        months = years * 12
        annual = plan.rendimento_atteso / Decimal("100")
        monthly_rate = annual / Decimal("12")
        value = Decimal("0")
        paid = Decimal("0")
        for month in range(1, months + 1):
            value *= Decimal("1") + monthly_rate
            if month % step == 0:
                value += plan.importo_periodico
                paid += plan.importo_periodico
        value = _money(value)
        paid = _money(paid)
        return PacProjection(
            mesi=months,
            capitale_versato=paid,
            valore_stimato=value,
            rendimento_stimato=_money(value - paid),
        )

    @staticmethod
    def _broker(row: sqlite3.Row) -> Broker:
        return Broker(row["id"], row["nome"], _decimal(row["liquidita"]), row["note"], bool(row["attivo"]))

    @staticmethod
    def _asset(row: sqlite3.Row) -> Asset:
        return Asset(row["id"], row["simbolo"], row["nome"], row["tipo"], row["valuta"], _decimal(row["prezzo_corrente"]), bool(row["attivo"]))

    @staticmethod
    def _operation(row: sqlite3.Row) -> InvestmentOperation:
        return InvestmentOperation(
            row["id"], date.fromisoformat(row["data"]), row["broker_id"], row["asset_id"],
            row["tipo"], _decimal(row["quantita"]), _decimal(row["prezzo"]),
            _decimal(row["commissioni"]), _decimal(row["importo"]),
            _decimal(row["plusvalenza"]), row["note"],
        )

    @staticmethod
    def _pac(row: sqlite3.Row) -> PacPlan:
        return PacPlan(
            row["id"], row["nome"], row["broker_id"], row["asset_id"],
            _decimal(row["importo_periodico"]), row["frequenza"],
            date.fromisoformat(row["data_inizio"]), _decimal(row["rendimento_atteso"]),
            bool(row["attivo"]),
        )

    @staticmethod
    def _pac_payment(row: sqlite3.Row) -> PacPayment:
        return PacPayment(row["id"], row["pac_id"], date.fromisoformat(row["data"]), _decimal(row["importo"]), row["note"])
