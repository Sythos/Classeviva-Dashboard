# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the first-read date of a grade, with made-up data.
# The real parser and the real first-read module run. aiohttp is replaced by a small stub.
# Run: python -m unittest discover -s tests
import asyncio
import copy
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
        for nome in ("const", "web", "first_read"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_moduli = _carica()
web = _moduli["web"]
first_read = _moduli["first_read"]


def _pagina(extra=""):
    return (
        '<tr class="riga_materia_componente" sessione="S1" materia_id="1">'
        '<div class="materia_desc">Matematica</div>'
        '<td class="registro cella_voto" componente="1" evento_codice="X" evento_id="1">'
        '<span class="voto_data cella_data">14/12</span>'
        f'<div class="cella_div" title="Prova" {extra}><p>7</p></div></td></tr>'
    )


class ParserTest(unittest.TestCase):
    def test_grade_keeps_event_id_and_has_no_registration_date(self):
        voto = web.parse_voti(_pagina(), 2026)["voti"][0]
        self.assertEqual(voto["evento_id"], "1")
        self.assertEqual(voto["data"], "2026-12-14")
        self.assertNotIn("data_registrazione", voto)


class NumericGradeTest(unittest.TestCase):
    def test_valid_grades_keep_their_value(self):
        casi = {
            "0": 0, "10": 10, "6.5": 6.5, "6,75": 6.75, "7½": 7.5,
            "6+": 6.25, "6-": 5.75, "10-": 9.75, "0+": 0.25,
        }
        for testo, atteso in casi.items():
            with self.subTest(testo=testo):
                self.assertEqual(web.voto_a_numero(testo), atteso)

    def test_invalid_numbers_and_letters_have_no_value(self):
        casi = (
            "NaN", "nan+", "Infinity", "+Infinity", "-Infinity", "inf", "1e999", "-1e999",
            "1e308", "-1", "11", "99", "10.001", "-0.25",
            # a modifier cannot leave the scale or repair a base value outside it
            "10+", "10½", "0-", "10.25-", "-0.25+", "b", "nv", "",
        )
        for testo in casi:
            with self.subTest(testo=testo):
                self.assertIsNone(web.voto_a_numero(testo))

    def test_averages_use_only_values_on_the_scale(self):
        pagina = '<li><a href="#S1">Primo</a></li>' + "".join(
            _pagina().replace("<p>7</p>", f"<p>{testo}</p>")
            for testo in ("0", "7½", "NaN", "Infinity", "1e999", "99", "10+", "b")
        )
        voti = web.parse_voti(pagina, 2026)["voti"]
        self.assertEqual(len(voti), 8)
        medie = web.calcola_medie(voti)
        self.assertEqual(medie["media"], 3.75)
        self.assertEqual([m["media"] for m in medie["medie_materia"]], [3.75])
        self.assertEqual(medie["medie_periodo"], {"Primo": 3.75})

    def test_only_invalid_values_give_no_average(self):
        voti = web.parse_voti(_pagina().replace("<p>7</p>", "<p>NaN</p>"), 2026)["voti"]
        self.assertEqual(
            web.calcola_medie(voti), {"media": None, "medie_materia": [], "medie_periodo": {}}
        )


class DateTest(unittest.TestCase):
    def _leggi(self, data_breve, anno=2026, voto="7"):
        pagina = _pagina().replace("14/12", data_breve).replace("<p>7</p>", f"<p>{voto}</p>")
        dati = web.parse_voti(pagina, anno)
        return [v["data"] for v in dati["voti"]], dati["date_non_valide"]

    def test_impossible_or_unreadable_date_is_not_a_grade(self):
        for data in ("31/02", "31/04", "00/10", "10/13", "10/00", "", "14", "aa/bb",
                     f"1/{10 ** 30}"):
            with self.subTest(data=data):
                self.assertEqual(self._leggi(data), ([], 1))

    def test_leap_day_needs_a_leap_year(self):
        # February of the school year 2027 is in 2028, a leap year
        self.assertEqual(self._leggi("29/02", 2027), (["2028-02-29"], 0))
        self.assertEqual(self._leggi("29/02", 2026), ([], 1))

    def test_without_a_school_year_the_text_stays(self):
        self.assertEqual(self._leggi("29/02", None), (["29/02"], 0))
        self.assertEqual(self._leggi("", None), ([""], 0))
        self.assertEqual(self._leggi("31/02", None), ([], 1))

    def test_letter_and_half_point_grades_stay(self):
        for voto in ("s", "7½"):
            with self.subTest(voto=voto):
                self.assertEqual(self._leggi("14/12", voto=voto), (["2026-12-14"], 0))

    def test_empty_placeholder_and_empty_value_are_not_invalid(self):
        for pagina in (_pagina().replace('evento_id="1"', 'evento_id=""'),
                       _pagina().replace("<p>7</p>", "<p></p>")):
            dati = web.parse_voti(pagina.replace("14/12", "31/02"), 2026)
            self.assertEqual((dati["voti"], dati["date_non_valide"]), ([], 0))


class _Response:
    url = "https://web.example/voti"

    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def text(self):
        return "page"


class GradePageStatusTest(unittest.TestCase):
    def test_http_error_page_is_a_failed_read(self):
        for status, attesa in ((200, "page"), (503, None)):
            with self.subTest(status=status):
                sessione = types.SimpleNamespace(get=lambda *a, s=status, **k: _Response(s))
                client = web.CvvDashboardWebApi(sessione, "user", "password")
                self.assertEqual(asyncio.run(client._scarica_voti("web.example")), attesa)


class FakeStore:
    def __init__(self, content=None, fail_load=False):
        self.content = content
        self.fail_load = fail_load
        self.fail_save = False
        self.saves = 0

    async def async_load(self):
        if self.fail_load:
            raise OSError("lost")
        return self.content

    async def async_save(self, data):
        if self.fail_save:
            raise OSError("full")
        self.content = copy.deepcopy(data)
        self.saves += 1


def _voti(*ids):
    return [{"evento_id": i, "materia": "m", "voto": "7"} for i in ids]


def _esegui(prima, voti, oggi):
    asyncio.run(prima.async_aggiorna(voti, oggi))
    return [v.get("ricevuto_il") for v in voti]


class FirstReadTest(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.scope = first_read.chiave_ambito("1", 2026)

    def _prima(self, store=None):
        return first_read.PrimaLettura(store or self.store, self.scope)

    def test_first_read_is_a_baseline(self):
        self.assertEqual(_esegui(self._prima(), _voti("1", "2"), "2026-12-28"), [None, None])

    def test_new_grade_gets_one_date_and_keeps_it(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        with self.assertLogs(first_read.__name__, "INFO") as log:
            self.assertEqual(_esegui(prima, _voti("1", "2"), "2026-12-28"), [None, "2026-12-28"])
        self.assertEqual(len(log.records), 1)
        # a repeated poll: same date, no new log record, no new save
        saves = self.store.saves
        self.assertEqual(_esegui(prima, _voti("1", "2"), "2026-12-30"), [None, "2026-12-28"])
        self.assertEqual(self.store.saves, saves)

    def test_date_survives_a_restart(self):
        _esegui(self._prima(), _voti("1"), "2026-12-20")
        _esegui(self._prima(), _voti("1", "2"), "2026-12-28")
        self.assertEqual(_esegui(self._prima(), _voti("1", "2"), "2027-01-05"), [None, "2026-12-28"])

    def test_log_has_only_an_opaque_key_and_the_date(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        voti = [{"evento_id": "2", "materia": "Matematica", "voto": "9"}]
        voti.append({"evento_id": "1"})
        with self.assertLogs(first_read.__name__, "INFO") as log:
            _esegui(prima, voti, "2026-12-28")
        testo = log.output[0]
        self.assertNotIn("Matematica", testo)
        self.assertNotIn("9", testo.split("date=")[0].split("key=")[0])
        self.assertIn(first_read.chiave_voto(self.scope, "2"), testo)

    def test_empty_answer_changes_nothing(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        self.assertEqual(_esegui(prima, [], "2026-12-28"), [])
        # the known grade is still known: it is not new when it comes back
        self.assertEqual(_esegui(prima, _voti("1"), "2026-12-29"), [None])

    def test_empty_baseline_dates_the_next_grade(self):
        prima = self._prima()
        asyncio.run(prima.async_baseline_vuota())
        self.assertEqual(self.store.content, {"v": 1, "visti": {}})
        self.assertEqual(_esegui(prima, _voti("1"), "2026-12-28"), ["2026-12-28"])

    def test_empty_baseline_survives_a_restart(self):
        asyncio.run(self._prima().async_baseline_vuota())
        self.assertEqual(_esegui(self._prima(), _voti("1"), "2026-12-28"), ["2026-12-28"])

    def test_empty_read_keeps_the_saved_baseline(self):
        _esegui(self._prima(), _voti("1"), "2026-12-20")
        saved, saves = self.store.content, self.store.saves
        asyncio.run(self._prima().async_baseline_vuota())
        self.assertEqual((self.store.content, self.store.saves), (saved, saves))
        self.assertEqual(_esegui(self._prima(), _voti("1"), "2026-12-28"), [None])

    def test_empty_read_does_not_save_when_the_store_does_not_load(self):
        store = FakeStore(fail_load=True)
        prima = self._prima(store)
        asyncio.run(prima.async_baseline_vuota())
        self.assertEqual(store.saves, 0)
        store.fail_load = False
        asyncio.run(prima.async_baseline_vuota())
        self.assertEqual(store.saves, 1)

    def test_missing_or_repeated_identity_gets_no_date(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        voti = _voti("", "5", "5", "6")
        voti[0]["evento_id"] = None
        self.assertEqual(_esegui(prima, voti, "2026-12-28"), [None, None, None, "2026-12-28"])

    def test_failed_load_keeps_the_saved_dates_and_is_tried_again(self):
        _esegui(self._prima(), _voti("1"), "2026-12-20")
        _esegui(self._prima(), _voti("1", "2"), "2026-12-21")
        saved, saves = self.store.content, self.store.saves
        prima = self._prima()
        self.store.fail_load = True
        for _ in range(2):
            self.assertEqual(_esegui(prima, _voti("1", "2", "3"), "2026-12-28"), [None, None, None])
            self.assertEqual((self.store.content, self.store.saves), (saved, saves))
        self.store.fail_load = False
        self.assertEqual(
            _esegui(prima, _voti("1", "2", "3"), "2026-12-29"),
            [None, "2026-12-21", "2026-12-29"],
        )

    def test_failed_save_is_tried_again_and_keeps_the_first_date(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        saved = self.store.content
        self.store.fail_save = True
        for giorno in ("2026-12-28", "2026-12-29"):
            self.assertEqual(_esegui(prima, _voti("1", "2"), giorno), [None, "2026-12-28"])
            self.assertEqual(self.store.content, saved)
        self.store.fail_save = False
        self.assertEqual(_esegui(prima, _voti("1", "2"), "2026-12-30"), [None, "2026-12-28"])
        self.assertEqual(_esegui(self._prima(), _voti("1", "2"), "2027-01-05"), [None, "2026-12-28"])
        # the confirmed save is not repeated
        saves = self.store.saves
        _esegui(prima, _voti("1", "2"), "2027-01-06")
        self.assertEqual(self.store.saves, saves)

    def test_failed_baseline_save_is_tried_again(self):
        prima = self._prima()
        self.store.fail_save = True
        _esegui(prima, _voti("1"), "2026-12-20")
        self.assertIsNone(self.store.content)
        self.store.fail_save = False
        _esegui(prima, _voti("1"), "2026-12-21")
        self.assertEqual(_esegui(self._prima(), _voti("1", "2"), "2026-12-28"), [None, "2026-12-28"])

    def test_failed_empty_baseline_save_is_tried_again(self):
        prima = self._prima()
        self.store.fail_save = True
        asyncio.run(prima.async_baseline_vuota())
        self.assertIsNone(self.store.content)
        self.store.fail_save = False
        asyncio.run(prima.async_baseline_vuota())
        self.assertEqual(_esegui(self._prima(), _voti("1"), "2026-12-28"), ["2026-12-28"])

    def test_concurrent_updates_save_the_pending_dates(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        salva = self.store.async_save
        chiamate = []

        async def fallisce_la_prima(data):
            chiamate.append(data)
            await asyncio.sleep(0)
            if len(chiamate) == 1:
                raise OSError("full")
            await salva(data)

        self.store.async_save = fallisce_la_prima

        async def due():
            await asyncio.gather(
                prima.async_aggiorna(_voti("1", "2"), "2026-12-28"),
                prima.async_aggiorna(_voti("1", "2"), "2026-12-29"),
            )

        asyncio.run(due())
        self.assertEqual(len(chiamate), 2)
        self.assertEqual(self.store.content["visti"][first_read.chiave_voto(self.scope, "2")], "2026-12-28")

    def test_missing_or_invalid_store_is_a_new_baseline(self):
        for store in (FakeStore(), FakeStore({"v": 9}), FakeStore({"v": 1, "visti": {"a": "xx"}}), FakeStore("text")):
            with self.subTest(content=store.content):
                prima = self._prima(store)
                self.assertEqual(_esegui(prima, _voti("1", "2"), "2026-12-28"), [None, None])
                self.assertEqual(_esegui(prima, _voti("1", "2", "3"), "2026-12-29"), [None, None, "2026-12-29"])

    def test_concurrent_updates_keep_the_first_date(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")

        async def due():
            a, b = _voti("1", "2"), _voti("1", "2")
            await asyncio.gather(
                prima.async_aggiorna(a, "2026-12-28"),
                prima.async_aggiorna(b, "2026-12-29"),
            )
            return a, b

        a, b = asyncio.run(due())
        self.assertEqual([v["ricevuto_il"] for v in a], [None, "2026-12-28"])
        self.assertEqual([v["ricevuto_il"] for v in b], [None, "2026-12-28"])
        self.assertEqual(self.store.content["visti"][first_read.chiave_voto(self.scope, "2")], "2026-12-28")

    def test_shared_tracker_keeps_the_date_of_the_first_reader(self):
        prima = self._prima()
        _esegui(prima, _voti("1"), "2026-12-20")
        _esegui(prima, _voti("1", "2"), "2026-12-28")
        self.assertEqual(_esegui(prima, _voti("1", "2"), "2026-12-29"), [None, "2026-12-28"])
        # a restart loads the saved dates
        self.assertEqual(_esegui(self._prima(), _voti("1", "2"), "2027-01-05"), [None, "2026-12-28"])

    def test_scope_changes_the_key(self):
        a = first_read.chiave_voto(first_read.chiave_ambito("1", 2026), "7")
        b = first_read.chiave_voto(first_read.chiave_ambito("1", 2025), "7")
        c = first_read.chiave_voto(first_read.chiave_ambito("2", 2026), "7")
        self.assertEqual(len({a, b, c}), 3)


if __name__ == "__main__":
    unittest.main()
