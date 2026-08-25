"""Report finanziari tracciabili ed esportazioni senza dipendenze aggiuntive."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Sequence
from xml.sax.saxutils import escape
import zipfile

from core.errors import ValidationError
from data.repositories.finance_repository import FinanceRepository
from data.repositories.investment_repository import InvestmentRepository
from features.planning.service import PlanningService


@dataclass(frozen=True)
class ReportTable:
    titolo: str
    headers: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


class ReportService:
    """Costruisce report coerenti usando esclusivamente repository applicativi."""

    def __init__(
        self,
        finance: FinanceRepository,
        investments: InvestmentRepository,
        planning: PlanningService,
    ) -> None:
        self.finance = finance
        self.investments = investments
        self.planning = planning

    def monthly_summary(self, year: int, month: int, scope: str = "tutto") -> ReportTable:
        if month < 1 or month > 12:
            raise ValidationError("Mese report non valido.")
        start = date(year, month, 1)
        end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        summaries = self.finance.list_category_period_summary(start, date.fromordinal(end.toordinal() - 1), scope)
        rows = tuple(
            (item.categoria, item.entrate, item.uscite, item.netto, item.movimenti)
            for item in summaries
        )
        return ReportTable(
            f"Riepilogo {year}-{month:02d}",
            ("Categoria", "Entrate", "Uscite", "Netto", "Movimenti"),
            rows,
        )

    def transactions_report(
        self, start: date, end: date, scope: str = "tutto"
    ) -> ReportTable:
        accounts = {item.id: item.nome for item in self.finance.list_accounts()}
        categories = {
            item.id: f"{item.macro} / {item.sotto}"
            for item in self.finance.list_categories(include_inactive=True)
        }
        items = self.finance.list_transactions(
            limit=100_000, start_date=start, end_date=end, scope=scope
        )
        rows = tuple(
            (
                item.data.isoformat(), item.tipo, item.descrizione,
                categories.get(item.category_id, ""), accounts.get(item.account_id, ""),
                item.importo, item.ambito, item.origine, item.tags,
            )
            for item in items
        )
        return ReportTable(
            "Movimenti", ("Data", "Tipo", "Descrizione", "Categoria", "Conto", "Importo", "Ambito", "Origine", "Tag"), rows
        )

    def debts_report(self) -> ReportTable:
        rows = tuple(
            (
                item.tipo_debito, item.nome, item.creditore, item.capitale_iniziale,
                item.capitale_residuo, item.tasso_annuo, item.rata, item.ambito,
                item.stato,
            )
            for item in self.finance.list_debts(only_active=False)
        )
        return ReportTable(
            "Debiti e fidi",
            ("Tipo", "Nome", "Creditore", "Capitale iniziale", "Residuo/Usato", "Tasso %", "Rata/Interessi", "Ambito", "Stato"),
            rows,
        )

    def schedules_report(self) -> ReportTable:
        rows = tuple(
            (item.data_scadenza.isoformat(), item.descrizione, item.importo, item.stato, item.priorita, item.ricorrenza, item.ambito)
            for item in self.finance.list_schedule_items()
        )
        return ReportTable(
            "Scadenze", ("Data", "Descrizione", "Importo", "Stato", "Priorita", "Ricorrenza", "Ambito"), rows
        )

    def investments_report(self) -> ReportTable:
        rows = tuple(
            (item.broker, item.simbolo, item.nome, item.quantita, item.pma, item.prezzo_corrente, item.valore, item.risultato)
            for item in self.investments.list_positions()
        )
        return ReportTable(
            "Investimenti", ("Broker", "Simbolo", "Asset", "Quantita", "PMA", "Prezzo", "Valore", "Risultato"), rows
        )

    def pac_report(self) -> ReportTable:
        brokers = {item.id: item.nome for item in self.investments.list_brokers()}
        assets = {item.id: item.simbolo for item in self.investments.list_assets()}
        rows = tuple(
            (item.nome, brokers.get(item.broker_id, ""), assets.get(item.asset_id, ""), item.importo_periodico, item.frequenza, item.data_inizio.isoformat(), item.rendimento_atteso, "attivo" if item.attivo else "sospeso")
            for item in self.investments.list_pac()
        )
        return ReportTable(
            "PAC", ("Nome", "Broker", "Asset", "Importo", "Frequenza", "Inizio", "Rendimento atteso %", "Stato"), rows
        )

    def vat_report(self, scope: str = "agricolo") -> ReportTable:
        from core.calculations.forecast import build_vat_summary

        summary = build_vat_summary(
            self.finance.list_transactions(limit=100_000),
            self.finance.list_schedule_items(stato="aperta"),
            scope,
        )
        rows = (
            ("Imponibile vendite", summary.imponibile_vendite),
            ("IVA vendite", summary.iva_vendite),
            ("Imponibile acquisti", summary.imponibile_acquisti),
            ("IVA acquisti/previste", summary.iva_acquisti),
            ("Saldo IVA operativo", summary.saldo_iva),
        )
        return ReportTable("IVA operativa", ("Voce", "Importo"), rows)

    def export_csv(self, table: ReportTable, path: Path) -> Path:
        """Esporta CSV con separatore italiano e BOM per Excel."""

        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, delimiter=";")
            writer.writerow(table.headers)
            for row in table.rows:
                writer.writerow([self._cell(value) for value in row])
        return path

    def export_xlsx(self, tables: Sequence[ReportTable], path: Path) -> Path:
        """Crea un XLSX minimale e valido usando soltanto la libreria standard."""

        if not tables:
            raise ValidationError("Non ci sono report da esportare.")
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", self._content_types(len(tables)))
            archive.writestr("_rels/.rels", self._root_rels())
            archive.writestr("xl/workbook.xml", self._workbook(tables))
            archive.writestr("xl/_rels/workbook.xml.rels", self._workbook_rels(len(tables)))
            archive.writestr("xl/styles.xml", self._styles())
            for index, table in enumerate(tables, start=1):
                archive.writestr(f"xl/worksheets/sheet{index}.xml", self._sheet(table))
        return path

    @staticmethod
    def _cell(value: object) -> str:
        if isinstance(value, Decimal):
            return str(value).replace(".", ",")
        return str(value)

    @staticmethod
    def _column(index: int) -> str:
        result = ""
        current = index
        while current:
            current, remainder = divmod(current - 1, 26)
            result = chr(65 + remainder) + result
        return result

    def _sheet(self, table: ReportTable) -> str:
        rows: list[str] = []
        all_rows: Iterable[tuple[object, ...]] = (tuple(table.headers), *table.rows)
        for row_index, row in enumerate(all_rows, start=1):
            cells: list[str] = []
            for col_index, value in enumerate(row, start=1):
                ref = f"{self._column(col_index)}{row_index}"
                if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                    cells.append(f'<c r="{ref}" s="{1 if row_index == 1 else 0}"><v>{value}</v></c>')
                else:
                    style = ' s="1"' if row_index == 1 else ""
                    cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t>{escape(str(value))}</t></is></c>')
            rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')
        return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>' + "".join(rows) + '</sheetData></worksheet>'

    @staticmethod
    def _content_types(count: int) -> str:
        sheets = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, count + 1))
        return '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + sheets + '</Types>'

    @staticmethod
    def _root_rels() -> str:
        return '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'

    @staticmethod
    def _workbook(tables: Sequence[ReportTable]) -> str:
        sheets = "".join(f'<sheet name="{escape(table.titolo[:31])}" sheetId="{i}" r:id="rId{i}"/>' for i, table in enumerate(tables, start=1))
        return '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + sheets + '</sheets></workbook>'

    @staticmethod
    def _workbook_rels(count: int) -> str:
        rels = "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, count + 1))
        rels += f'<Relationship Id="rId{count + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        return '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + rels + '</Relationships>'

    @staticmethod
    def _styles() -> str:
        return '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font/><font><b/></font></fonts><fills count="1"><fill><patternFill patternType="none"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>'
