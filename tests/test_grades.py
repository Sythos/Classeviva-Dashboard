# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the registration date of a grade, with made-up pages.
# The real parser runs. aiohttp is replaced by a small stub.
# Run: python -m unittest discover -s tests
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvgrades"


def _carica():
    aiohttp = types.ModuleType("aiohttp")
    aiohttp.ClientError = OSError
    aiohttp.ClientSession = object
    pacchetto = types.ModuleType(_PKG)
    pacchetto.__path__ = [str(_DIR)]
    stub = {"aiohttp": aiohttp, _PKG: pacchetto}
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "web"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


web = _carica()["web"]


def _pagina(extra=""):
    return (
        '<tr class="riga_materia_componente" sessione="S1" materia_id="1">'
        '<div class="materia_desc">Matematica</div>'
        '<td class="registro cella_voto" componente="1" evento_codice="X" evento_id="1">'
        '<span class="voto_data cella_data">14/12</span>'
        f'<div class="cella_div" title="Prova" {extra}><p>7</p></div></td></tr>'
    )


class RegistrationDateTest(unittest.TestCase):
    def _voto(self, extra=""):
        return web.parse_voti(_pagina(extra), 2026)["voti"][0]

    def test_valid_date_is_kept_apart_from_the_grade_date(self):
        voto = self._voto('data_registrazione="2026-12-16"')
        self.assertEqual(voto["data"], "2026-12-14")
        self.assertEqual(voto["data_registrazione"], "2026-12-16")

    def test_italian_format_is_normalized(self):
        self.assertEqual(self._voto('data_registrazione="16/12/2026"')["data_registrazione"], "2026-12-16")

    def test_missing_empty_or_invalid_date_gives_none(self):
        for extra in ("", 'data_registrazione=""', 'data_registrazione="xx"', 'data_registrazione="2026-13-40"'):
            with self.subTest(extra=extra):
                voto = self._voto(extra)
                self.assertIsNone(voto["data_registrazione"])
                self.assertEqual(voto["data"], "2026-12-14")


if __name__ == "__main__":
    unittest.main()
