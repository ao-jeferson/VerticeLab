"""Paridade do clima: o Python e o Rust leem o mesmo tests/fixtures/weather_casos.json.

Cobre a montagem da previsão e a lista de lugares. As chamadas ao Open-Meteo ficam de fora.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import weather  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "weather_casos.json").read_text(encoding="utf-8"))


class ParidadeDoClima(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if caso["tipo"] == "previsao":
                    if "esperado_erro" in caso:
                        with self.assertRaises(weather.WeatherError) as ctx:
                            weather.forecast_from(caso["entrada"])
                        self.assertEqual(str(ctx.exception), caso["esperado_erro"])
                    else:
                        self.assertEqual(weather.forecast_from(caso["entrada"]), caso["esperado"])
                else:
                    self.assertEqual(weather.places_from(caso["entrada"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
