# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the grade snapshot (rows and averages of one read), with made-up data.
# The real code runs. The stubs come from the tests of the school year.
# Run: python -m unittest discover -s tests
import asyncio
import copy
import unittest
from datetime import timedelta
from unittest import mock

from test_year import _MODULI, NOW, OLD, _Account, _pagina_voti, sensor

SCHEDE = '<ul><li><a href="#S1">Primo periodo</a></li></ul>'
CAMPI = ("voti", "grades", "medie_materia", "medie_periodo", "periodi", "media",
         "grades_year", "voti_fonte")
RIGA_REST = {"evtDate": "2026-10-05", "subjectDesc": "Materia", "decimalValue": 4,
             "periodDesc": "Primo periodo"}


def _pagina(voto):
    return SCHEDE + _pagina_voti(voto)


class _Store:
    """Stands for the Home Assistant store. The content survives a restart."""

    contenuti: dict = {}
    errore_lettura = False
    errore_scrittura = False

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        if self.errore_lettura:
            raise OSError("lost")
        return self.contenuti.get(self.key)

    async def async_save(self, data):
        if self.errore_scrittura:
            raise OSError("full")
        self.contenuti[self.key] = data


class EmptyBaselineTests(unittest.TestCase):
    """A confirmed empty web page is the baseline of its school year."""

    OGGI = "2026-12-11"

    def setUp(self):
        _Store.contenuti = {}
        patch = mock.patch.object(_MODULI["coordinator"], "Store", _Store)
        patch.start()
        self.addCleanup(patch.stop)

    def _account(self, pagina):
        account = _Account()
        del account.pagine[(OLD, "voti")]
        if pagina is None:
            del account.pagine[(NOW, "voti")]
        else:
            account.pagine[(NOW, "voti")] = pagina
        return account

    def _date(self, account, voto="8"):
        account.pagine[(NOW, "voti")] = _pagina(voto)
        return [v.get("ricevuto_il") for v in account.aggiorna()["voti"]]

    def test_grade_after_an_empty_page_gets_the_date(self):
        account = self._account(SCHEDE)
        data = account.aggiorna()
        self.assertNotIn("voti_anni_vuoti", data)
        self.assertEqual(self._date(account), [self.OGGI])

    def test_empty_baseline_survives_a_restart(self):
        self._account(SCHEDE).aggiorna()
        self.assertEqual(self._date(self._account(None)), [self.OGGI])

    def test_empty_current_year_with_grades_of_the_previous_year(self):
        account = self._account(SCHEDE)
        account.pagine[(OLD, "voti")] = _pagina("7")
        # the server of the current year refuses the grades: both years are read
        account.risposte[(NOW, "grades")] = (404, {})
        # the current year has no other data: the card shows the previous year
        del account.risposte[(NOW, "agenda")]
        del account.risposte[(NOW, "absences/details")]
        self.assertEqual(account.aggiorna()["grades_year"], "2025/2026")
        self.assertEqual(self._date(account), [self.OGGI])

    def test_failed_or_malformed_read_saves_no_baseline(self):
        for pagina in (None, "<html>manutenzione</html>",
                       SCHEDE + '<td class="nuova" evento_id="9"></td>'):
            for rest in ((200, {"grades": []}), (200, {"grades": [RIGA_REST]})):
                with self.subTest(pagina=pagina, rest=rest):
                    _Store.contenuti = {}
                    account = self._account(pagina)
                    account.risposte[(NOW, "grades")] = rest
                    account.aggiorna()
                    self.assertEqual(_Store.contenuti, {})
                    self.assertEqual(self._date(account), [None])

    def test_saved_date_survives_a_failed_store_read(self):
        account = self._account(SCHEDE)
        account.aggiorna()
        self._date(account)
        (chiave, salvato), = _Store.contenuti.items()
        salvato["visti"] = dict.fromkeys(salvato["visti"], "2026-09-30")
        prima = {chiave: dict(salvato)}
        riavviato = self._account(None)
        with mock.patch.object(_Store, "errore_lettura", True):
            self.assertEqual(self._date(riavviato), [None])
        self.assertEqual(_Store.contenuti, prima)
        self.assertEqual(self._date(riavviato), ["2026-09-30"])

    def test_failed_save_is_tried_again_at_the_next_update(self):
        account = self._account(SCHEDE)
        account.aggiorna()
        with mock.patch.object(_Store, "errore_scrittura", True):
            self.assertEqual(self._date(account), [self.OGGI])
        dopo = _MODULI["coordinator"].dt_util.now() + timedelta(days=1)
        with mock.patch.object(_MODULI["coordinator"].dt_util, "now", return_value=dopo):
            self.assertEqual(self._date(account), [self.OGGI])
            self.assertEqual(self._date(self._account(None)), [self.OGGI])

    def test_first_read_with_grades_is_a_baseline(self):
        self.assertEqual(self._date(self._account(None)), [None])

    def test_later_empty_page_keeps_the_baseline(self):
        account = self._account(_pagina("8"))
        account.aggiorna()
        salvati = dict(_Store.contenuti)
        account.pagine[(NOW, "voti")] = SCHEDE
        account.aggiorna()
        self.assertEqual(_Store.contenuti, salvati)
        self.assertEqual(self._date(account), [None])


class GradeSnapshotTests(unittest.TestCase):
    def _account(self, voto="8"):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina(voto)
        return account

    def _verifica(self, account, media, righe):
        """The sensors and the card data show the same rows and averages."""
        sensore = sensor.MediaSensor(account.coordinator, "entry")
        voti = sensor.GradesSensor(account.coordinator, "entry")
        card = account.card()["entita"]
        self.assertEqual(sensore.native_value, media)
        self.assertEqual(card["media"]["state"], media)
        for chiave in ("per_materia", "per_periodo"):
            self.assertEqual(card["media"]["attributes"][chiave],
                             sensore.extra_state_attributes[chiave], chiave)
            self.assertEqual(bool(sensore.extra_state_attributes[chiave]),
                             media is not None, chiave)
        self.assertEqual(voti.native_value, righe)
        self.assertEqual(card["voti"]["state"], righe)

    def test_normal_read(self):
        account = self._account()
        account.aggiorna()
        self._verifica(account, 8, 1)

    def test_rows_without_an_average_remove_the_old_average(self):
        account = self._account()
        account.aggiorna()
        account.pagine[(NOW, "voti")] = _pagina("s")
        for _ in range(2):
            data = account.aggiorna()
            self.assertEqual([v["voto"] for v in data["voti"]], ["s"])
            self._verifica(account, None, 1)

    def test_valid_empty_read_removes_the_old_snapshot(self):
        account = self._account()
        account.aggiorna()
        account.pagine[(NOW, "voti")] = SCHEDE
        data = account.aggiorna()
        self.assertFalse(data.get("voti"))
        self._verifica(account, None, 0)

    def test_failed_read_keeps_the_full_snapshot(self):
        for pagina in (None, "<html>manutenzione</html>",
                       SCHEDE + '<td class="nuova" evento_id="9"></td>'):
            for rest in ((200, {"grades": []}), (200, {"grades": [RIGA_REST]}), (503, "")):
                with self.subTest(pagina=pagina, rest=rest):
                    account = self._account()
                    prima = account.aggiorna()
                    account.pagine[(NOW, "voti")] = pagina
                    account.risposte[(NOW, "grades")] = rest
                    for _ in range(2):
                        dopo = account.aggiorna()
                        for campo in CAMPI:
                            self.assertEqual(dopo.get(campo), prima.get(campo), campo)
                        self._verifica(account, 8, 1)

    def test_failed_read_keeps_a_snapshot_without_an_average(self):
        account = self._account("s")
        account.aggiorna()
        del account.pagine[(NOW, "voti")]
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        account.aggiorna()
        self._verifica(account, None, 1)

    def test_failed_rest_read_keeps_the_rest_snapshot(self):
        for risposta in ((503, ""), (200, "text"), (200, {"grades": [None]})):
            with self.subTest(risposta=risposta):
                account = _Account()
                account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
                account.aggiorna()
                self._verifica(account, 4, 1)
                account.risposte[(NOW, "grades")] = risposta
                data = account.aggiorna()
                self.assertEqual(data["grades"], [RIGA_REST])
                self._verifica(account, 4, 1)

    def test_valid_empty_rest_read_replaces_the_rest_snapshot(self):
        account = _Account()
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        account.aggiorna()
        account.risposte[(NOW, "grades")] = (200, {"grades": []})
        account.aggiorna()
        self._verifica(account, None, 0)


class GradeStatusTests(unittest.TestCase):
    """The sensors and the card data tell if the grade rows are current."""

    def _stati(self, account):
        sensori = (sensor.MediaSensor(account.coordinator, "entry"),
                   sensor.GradesSensor(account.coordinator, "entry"))
        entita = account.card()["entita"]
        stati = {s.extra_state_attributes["stato_dati"] for s in sensori}
        stati |= {entita[c]["attributes"]["stato_dati"] for c in ("media", "voti")}
        self.assertEqual(len(stati), 1, stati)
        return stati.pop(), entita["voti"]["state"]

    def _account(self, pagina):
        account = _Account()
        del account.pagine[(OLD, "voti")]
        account.pagine[(NOW, "voti")] = pagina
        account.risposte[(NOW, "grades")] = (200, {"grades": []})
        return account

    def _leggi(self, account, pagina):
        account.pagine[(NOW, "voti")] = pagina
        account.aggiorna()
        return self._stati(account)

    def test_successful_reads(self):
        for pagina, righe in ((_pagina("8"), 1), (SCHEDE, 0)):
            with self.subTest(righe=righe):
                self.assertEqual(self._leggi(self._account(pagina), pagina), ("ok", righe))

    def test_failed_initial_read_then_recovery(self):
        for risposta in ((200, {"grades": []}), (503, "")):
            with self.subTest(risposta=risposta):
                account = self._account(None)
                account.risposte[(NOW, "grades")] = risposta
                for _ in range(2):
                    self.assertEqual(self._leggi(account, None), ("errore", 0))
                self.assertEqual(self._leggi(account, _pagina("8")), ("ok", 1))

    def test_retained_rows_then_recovery(self):
        account = self._account(_pagina("8"))
        self._leggi(account, _pagina("8"))
        for _ in range(2):
            self.assertEqual(self._leggi(account, None), ("conservato", 1))
        self.assertEqual(self._leggi(account, _pagina("7")), ("ok", 1))

    def test_retained_empty_read_is_not_current(self):
        account = self._account(SCHEDE)
        account.risposte[(NOW, "grades")] = (503, "")
        self._leggi(account, SCHEDE)
        self.assertEqual(self._leggi(account, None), ("conservato", 0))

    def test_current_rest_rows_without_the_portal(self):
        account = self._account(None)
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        self.assertEqual(self._leggi(account, None), ("ok", 1))

    def test_rest_rows_of_another_year_only_are_not_a_successful_read(self):
        righe = [_riga("2026-08-31", 7), _riga("2026-06-01", 4)]
        account = self._account(None)
        account.risposte[(NOW, "grades")] = (200, {"grades": righe})
        self.assertEqual(self._leggi(account, None), ("errore", 0))
        # the response was readable and the stored rows do not change
        self.assertEqual(account.coordinator.data["grades_stato"], "ok")
        self.assertEqual(account.coordinator.data["grades"], righe)

    def test_mixed_rest_rows_are_a_successful_read(self):
        account = self._account(None)
        account.risposte[(NOW, "grades")] = (
            200, {"grades": [_riga("2026-08-31", 7), _riga("2026-09-01", 4)]})
        self.assertEqual(self._leggi(account, None), ("ok", 1))

    def test_rows_of_the_previous_year_do_not_hide_a_failed_read(self):
        account = self._account(None)
        account.pagine[(OLD, "voti")] = _pagina("7")
        self.assertEqual(self._leggi(account, None), ("errore", 0))

    def test_confirmed_empty_year_of_the_card_with_a_failed_previous_year(self):
        account = self._account(SCHEDE)
        account.risposte[(NOW, "grades")] = (404, {})
        self.assertEqual(self._leggi(account, SCHEDE), ("ok", 0))
        self.assertEqual(account.card()["anno"], 2026)

    def test_failed_full_refresh_marks_the_rows_of_the_card(self):
        account = self._account(_pagina("8"))
        self._leggi(account, _pagina("8"))
        account.coordinator.last_update_success = False
        entita = account.card()["entita"]
        for chiave in ("media", "voti"):
            self.assertEqual(entita[chiave]["attributes"]["stato_dati"], "conservato")

    def _aggiornamento_fallito_e_lettura(self, account):
        """A failed full refresh, then a data update from a note or notice read."""
        c = account.coordinator
        with mock.patch.object(c, "_aggiorna_con_sessione", side_effect=OSError):
            asyncio.run(c.async_refresh())
        # as async_set_updated_data: success again, but no new data
        c.last_update_success = True

    def test_status_stays_after_a_data_update_without_a_refresh(self):
        for pagina, atteso in ((_pagina("8"), "conservato"), (None, "errore")):
            with self.subTest(atteso=atteso):
                account = self._account(pagina)
                self._leggi(account, pagina)
                self._aggiornamento_fallito_e_lettura(account)
                self.assertEqual(self._stati(account)[0], atteso)
                entita = account.card()["entita"]
                # the account has no good read of the notes, the homework and the reports
                attesi = {
                    "note": "errore", "agenda": "conservato",
                    "compiti": "errore", "scrutini": "errore",
                }
                self.assertEqual(
                    {c: entita[c]["attributes"]["stato_dati"] for c in attesi}, attesi
                )

    def test_successful_refresh_removes_the_retained_status(self):
        account = self._account(_pagina("8"))
        self._leggi(account, _pagina("8"))
        self._aggiornamento_fallito_e_lettura(account)
        asyncio.run(account.coordinator.async_refresh())
        self.assertEqual(self._stati(account), ("ok", 1))


def _cella(voto, data, evento):
    return (
        f'<td class="registro cella_voto" componente="1" evento_codice="X" evento_id="{evento}">'
        f'<span class="voto_data cella_data">{data}</span>'
        f'<div class="cella_div" title="Prova"><p>{voto}</p></div></td>'
    )


def _righe(*celle):
    return SCHEDE + (
        '<tr class="riga_materia_componente" sessione="S1" materia_id="1">'
        '<div class="materia_desc">Materia</div>' + "".join(celle) + "</tr>"
    )


VALIDO = _cella("8", "23/10", 1)
ERRATO = _cella("6", "31/02", 2)
CORRETTO = _cella("6", "27/02", 2)


class InvalidDateTests(unittest.TestCase):
    """A grade with an invalid date makes the web read partial."""

    OGGI = "2026-12-11"

    def setUp(self):
        _Store.contenuti = {}
        patch = mock.patch.object(_MODULI["coordinator"], "Store", _Store)
        patch.start()
        self.addCleanup(patch.stop)

    def _account(self, pagina):
        account = _Account()
        account.pagine[(NOW, "voti")] = pagina
        account.risposte[(NOW, "grades")] = (200, {"grades": []})
        return account

    def _leggi(self, account, pagina):
        account.pagine[(NOW, "voti")] = pagina
        data = account.aggiorna()
        voti = sensor.GradesSensor(account.coordinator, "entry")
        righe = sorted((v["voto"], v.get("ricevuto_il")) for v in data.get("voti") or [])
        return voti.extra_state_attributes["stato_dati"], righe

    def test_partial_read_keeps_the_good_snapshot_and_the_store(self):
        for pagina in (_righe(VALIDO, ERRATO), _righe(ERRATO)):
            with self.subTest(pagina=pagina):
                _Store.contenuti = {}
                account = self._account(_righe(VALIDO))
                prima = account.aggiorna()
                salvati = copy.deepcopy(_Store.contenuti)
                for _ in range(2):
                    self.assertEqual(self._leggi(account, pagina),
                                     ("conservato", [("8", None)]))
                    for campo in CAMPI:
                        self.assertEqual(account.coordinator.data.get(campo), prima.get(campo))
                self.assertEqual(_Store.contenuti, salvati)

    def test_later_valid_read_dates_the_corrected_grade(self):
        account = self._account(_righe(VALIDO))
        account.aggiorna()
        self._leggi(account, _righe(VALIDO, ERRATO))
        self.assertEqual(self._leggi(account, _righe(VALIDO, CORRETTO)),
                         ("ok", [("6", self.OGGI), ("8", None)]))

    def test_without_a_snapshot_the_valid_rows_are_shown_and_not_saved(self):
        account = self._account(_righe(VALIDO, ERRATO))
        for _ in range(2):
            self.assertEqual(self._leggi(account, _righe(VALIDO, ERRATO)),
                             ("errore", [("8", None)]))
        self.assertEqual(_Store.contenuti, {})
        # the first complete read is the baseline
        self.assertEqual(self._leggi(account, _righe(VALIDO, CORRETTO)),
                         ("ok", [("6", None), ("8", None)]))

    def test_partial_read_does_not_use_the_previous_year(self):
        account = self._account(_righe(ERRATO))
        account.pagine[(OLD, "voti")] = _pagina("7")
        self.assertEqual(self._leggi(account, _righe(ERRATO)), ("errore", []))
        self.assertEqual(_Store.contenuti, {})

    def test_fresh_rest_rows_replace_a_rest_snapshot(self):
        account = self._account(None)
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        account.aggiorna()
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST, RIGA_REST]})
        self.assertEqual(self._leggi(account, _righe(VALIDO, ERRATO)), ("ok", []))
        self.assertEqual(account.card()["entita"]["voti"]["state"], 2)


def _riga(data, voto, **altro):
    return {**RIGA_REST, "evtDate": data, "decimalValue": voto, **altro}


class RestYearTotalsTests(unittest.TestCase):
    """The sensors and the card use only the REST rows of the school year."""

    def _account(self, *righe):
        account = _Account()
        account.risposte[(NOW, "grades")] = (200, {"grades": list(righe)})
        account.aggiorna()
        return account

    def _totali(self, entita):
        return (
            entita["voti"]["state"],
            entita["media"]["state"],
            entita["media"]["attributes"]["per_materia"],
            entita["media"]["attributes"]["per_periodo"],
            entita["voti"]["attributes"]["insufficienze"],
        )

    def _sensori(self, account):
        """The same totals, read from the normal Home Assistant sensors."""
        media = sensor.MediaSensor(account.coordinator, "entry")
        voti = sensor.GradesSensor(account.coordinator, "entry")
        return (
            voti.native_value,
            media.native_value,
            media.extra_state_attributes["per_materia"],
            media.extra_state_attributes["per_periodo"],
            voti.extra_state_attributes["insufficienze"],
        )

    def _date_voti(self, account):
        voti = sensor.GradesSensor(account.coordinator, "entry")
        return [v["data"] for v in voti.extra_state_attributes["items"]]

    def _attesi(self, righe, media, insufficienze):
        materie = [{"materia": "Materia", "media": media, "voti": righe,
                    "insufficienze": insufficienze}]
        return (righe, media, materie, {"Primo periodo": media}, insufficienze)

    def test_prior_year_grade_is_not_in_any_total(self):
        righe = [_riga("2026-09-20", 8), _riga("2026-08-20", 4, subjectDesc="Altra")]
        account = self._account(*righe)
        entita = account.card()["entita"]
        self.assertEqual(self._totali(entita), self._attesi(1, 8, 0))
        self.assertEqual([v["data"] for v in entita["voti"]["attributes"]["items"]],
                         ["2026-09-20"])
        self.assertEqual(self._sensori(account), self._attesi(1, 8, 0))
        self.assertEqual(self._date_voti(account), ["2026-09-20"])
        # the stored REST snapshot does not change
        self.assertEqual(account.coordinator.data["grades"], righe)

    def test_all_rows_outside_the_year(self):
        account = self._account(_riga("2026-08-20", 4), _riga("2026-06-01", 7))
        self.assertEqual(self._totali(account.card()["entita"]), (0, None, [], {}, 0))
        self.assertEqual(self._sensori(account), (0, None, [], {}, 0))
        self.assertEqual(self._date_voti(account), [])

    def test_row_without_a_date_does_not_remove_the_other_rows(self):
        account = self._account(_riga("2026-09-20", 5), _riga(None, 9), _riga("abc", 9))
        self.assertEqual(self._totali(account.card()["entita"]), self._attesi(1, 5, 1))
        self.assertEqual(self._sensori(account), self._attesi(1, 5, 1))

    def test_web_data_replaces_the_rest_rows(self):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina("8")
        account.risposte[(NOW, "grades")] = (200, {"grades": [_riga("2026-09-20", 4)]})
        account.aggiorna()
        self.assertEqual(self._totali(account.card()["entita"]), self._attesi(1, 8, 0))

    def test_rest_and_web_show_the_same_totals(self):
        web = _Account()
        web.pagine[(NOW, "voti")] = _pagina("4").replace(
            'class="cella_div', 'class="cella_div f_reg_voto_negativo')
        web.aggiorna()
        rest = self._account(RIGA_REST)
        self.assertEqual(self._totali(rest.card()["entita"]),
                         self._totali(web.card()["entita"]))

    def test_no_school_year_keeps_all_rows(self):
        account = _Account()
        account.coordinator.api.newest_yy = account.coordinator.api.prev_host = None
        account.risposte[(NOW, "grades")] = (
            200, {"grades": [_riga("2026-09-20", 8), _riga("2026-08-20", 4)]})
        account.aggiorna()
        card = account.card()
        self.assertIsNone(card["anno"])
        self.assertEqual(self._totali(card["entita"]), self._attesi(2, 6, 1))
        self.assertEqual(self._sensori(account), self._attesi(2, 6, 1))

    def test_year_change_changes_the_sensor_rows(self):
        righe = [_riga("2026-09-20", 8), _riga("2025-10-05", 4)]
        account = self._account(*righe)
        account.risposte[(OLD, "grades")] = (200, {"grades": righe})
        # no web grades for the previous year: the REST rows stay the source
        del account.pagine[(OLD, "voti")]
        self.assertEqual(self._sensori(account), self._attesi(1, 8, 0))
        account.coordinator.anno = account.coordinator.api.anno = 2025
        account.aggiorna()
        self.assertEqual(self._sensori(account), self._attesi(1, 4, 1))
        self.assertEqual(self._date_voti(account), ["2025-10-05"])

    def test_web_rows_of_another_year_are_not_in_the_sensors(self):
        account = self._account(RIGA_REST)
        account.pagine[(NOW, "voti")] = _pagina("8")
        account.aggiorna()
        nuova = account.coordinator.data["voti"][0]
        account.coordinator.data["voti"] = [nuova, {**nuova, "data": "2026-08-20", "valore": 4}]
        self.assertEqual(self._sensori(account), self._attesi(1, 8, 0))
        # no web row in the year: the REST rows do not come back
        account.coordinator.data["voti"] = [{**nuova, "data": "2026-08-20"}]
        self.assertEqual(self._sensori(account), (0, None, [], {}, 0))

    def test_rows_limit_applies_after_the_year_filter(self):
        vecchie = [_riga("2026-08-20", 4)] * sensor.VOTI_LIMIT
        account = self._account(*vecchie, _riga("2026-09-20", 8))
        self.assertEqual(self._date_voti(account), ["2026-09-20"])

    def test_invalid_numbers_are_not_in_any_total(self):
        with self.assertLogs(level="WARNING"):
            account = self._account(
                _riga("2026-09-20", 5),
                _riga("2026-09-21", True),
                _riga("2026-09-22", "NaN"),
                _riga("2026-09-23", 10 ** 400),
            )
        self.assertEqual(self._totali(account.card()["entita"]), self._attesi(1, 5, 1))

    def test_rows_without_subject_period_or_number(self):
        account = self._account(
            _riga("2026-09-20", 6, subjectDesc=None, periodDesc=None),
            _riga("2026-09-21", None, periodDesc=["x"]),
        )
        self.assertEqual(self._totali(account.card()["entita"]), (2, 6, [], {}, 0))


if __name__ == "__main__":
    unittest.main()
