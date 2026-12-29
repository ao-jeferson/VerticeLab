"""Cotações no Início: python3 -m unittest discover tests"""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import rates  # noqa: E402


def row(compra: float, venda: float) -> dict:
    return {"cotacaoCompra": compra, "cotacaoVenda": venda, "dataHoraCotacao": "2026-12-28 13:06:00.000"}


class Latest(unittest.TestCase):
    def test_skips_days_without_quote(self):
        def fake_day(client, currency, day):
            if day.day == __import__("datetime").date.today().day:
                return None  # hoje ainda não saiu
            return row(5.1, 5.2) if currency == "USD" else None
        with mock.patch.object(rates, "_cache", {}), mock.patch.object(rates, "_day", mock.AsyncMock(side_effect=fake_day)):
            view = asyncio.run(rates.latest())
        self.assertEqual([r["moeda"] for r in view["rates"]], ["USD"])
        self.assertEqual(view["rates"][0]["data"], "2026-12-28")

    def test_nothing_found_is_an_error(self):
        with mock.patch.object(rates, "_cache", {}), mock.patch.object(rates, "_day", mock.AsyncMock(return_value=None)):
            with self.assertRaises(rates.RatesError):
                asyncio.run(rates.latest())


if __name__ == "__main__":
    unittest.main()
