"""Runner didattico per i test automatici del gestionale.

Questo file usa pytest, ma aggiunge un riepilogo leggibile:
- prima stampa cosa verra verificato;
- durante l'esecuzione stampa la descrizione di ogni test;
- alla fine stampa quanti test sono passati/falliti.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class TestResult:
    """Risultato sintetico di un singolo test."""

    name: str
    description: str
    outcome: str


class ReadableReportPlugin:
    """Plugin pytest minimale per stampare un report comprensibile."""

    def __init__(self) -> None:
        self.descriptions: dict[str, str] = {}
        self.results: list[TestResult] = []

    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
        print("\nTEST AUTOMATICI PREVISTI")
        print("------------------------")
        for index, item in enumerate(items, start=1):
            description = (getattr(item.obj, "__doc__", "") or item.name).strip()
            self.descriptions[item.nodeid] = description
            print(f"{index}. {description}")

    def pytest_runtest_logstart(self, nodeid: str, location: tuple[str, int | None, str]) -> None:
        description = self.descriptions.get(nodeid, nodeid)
        print(f"\n[TEST] {description}")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when != "call":
            return

        description = self.descriptions.get(report.nodeid, report.nodeid)
        self.results.append(
            TestResult(
                name=report.nodeid,
                description=description,
                outcome=report.outcome,
            )
        )

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        print("\nRISULTATO TEST")
        print("--------------")
        for result in self.results:
            status = "OK" if result.outcome == "passed" else "ERRORE"
            print(f"{status} - {result.description}")

        passed = sum(1 for result in self.results if result.outcome == "passed")
        failed = sum(1 for result in self.results if result.outcome != "passed")
        print(f"\nTotale: {passed} passati, {failed} falliti.")


def main() -> int:
    """Esegue pytest con output leggibile."""

    plugin = ReadableReportPlugin()
    args = [
        str(PROJECT_ROOT / "tests"),
        "--tb=short",
        "--disable-warnings",
        "-q",
    ]
    return pytest.main(args, plugins=[plugin])


if __name__ == "__main__":
    sys.exit(main())
