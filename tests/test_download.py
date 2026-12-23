# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests for report download response types and headers.
# Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard"
)


class _Response:
    def __init__(self, *, status=200, body=None, text=None, content_type=None,
                 charset=None, headers=None):
        self.status = status
        self.body = body if body is not None else (text or "").encode()
        self.text = text
        self.content_type = content_type
        self.charset = charset
        self.headers = dict(headers or {})


def _module(name, **attributes):
    module = types.ModuleType(name)
    module.__dict__.update(attributes)
    return module


def _load_download_module():
    web = _module(
        "aiohttp.web",
        Response=_Response,
        Request=object,
        StreamResponse=object,
        HTTPFound=type("HTTPFound", (Exception,), {}),
    )
    aiohttp = _module("aiohttp", web=web)
    aiohttp.__path__ = []

    homeassistant = _module("homeassistant")
    homeassistant.__path__ = []
    components = _module("homeassistant.components")
    components.__path__ = []
    http = _module("homeassistant.components.http", HomeAssistantView=object)
    core = _module("homeassistant.core", HomeAssistant=object)
    homeassistant.components = components

    package = _module("cvvdownload")
    package.__path__ = [str(_DIR)]
    access = _module(
        "cvvdownload.access",
        id_istanza=lambda entry_id: entry_id,
        puo_leggere=lambda hass, user, entry_id: True,
    )
    const = _module("cvvdownload.const", DOMAIN="cvv_dashboard",
                    BASE_HOST="web.spaggiari.eu", WEB_USER_AGENT="test",
                    TESTO_LOGIN_IN_PAUSA="pause", voto_in_scala=lambda numero: numero)
    stubs = {
        "aiohttp": aiohttp,
        "aiohttp.web": web,
        "homeassistant": homeassistant,
        "homeassistant.components": components,
        "homeassistant.components.http": http,
        "homeassistant.core": core,
        "cvvdownload": package,
        "cvvdownload.access": access,
        "cvvdownload.const": const,
    }

    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location(
            "cvvdownload.download", _DIR / "download.py"
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["cvvdownload.download"] = module
        spec.loader.exec_module(module)
    return module


download = _load_download_module()


class _Portal:
    def __init__(self, content, content_type):
        self.content = content
        self.content_type = content_type

    async def async_scarica_scrutinio(self, document):
        return self.content, self.content_type


class _Coordinator:
    def __init__(self, content, content_type):
        self.data = {"scrutini": [{"descrizione": "Pagella"}]}
        self.web = _Portal(content, content_type)
        self.api = types.SimpleNamespace(server="web.spaggiari.eu")


class ReportDownloadTests(unittest.TestCase):
    def _response(self, content, content_type, ref=None):
        coordinator = _Coordinator(content, content_type)
        view = download.CvvDashboardDownloadView(None)
        if ref is None:
            ref = download.impronta_scrutinio("entry", coordinator.data["scrutini"][0])
        return asyncio.run(view._scrutinio(coordinator, "entry", ref))

    def test_html_mime_is_case_insensitive_and_sandboxed(self):
        response = self._response(
            b"<html><head></head><body>report</body></html>",
            "Text/HTML; charset=utf-8",
        )
        self.assertEqual(response.content_type, "text/html")
        self.assertEqual(response.headers["Content-Security-Policy"], "sandbox")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn(
            b'<base href="https://web.spaggiari.eu/sol/app/default/">',
            response.body,
        )

    def test_xhtml_and_svg_are_attachments(self):
        for content_type in ("application/xhtml+xml", "image/svg+xml"):
            with self.subTest(content_type=content_type):
                response = self._response(b"<html>report</html>", content_type)
                self.assertEqual(response.content_type, "application/octet-stream")
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    'attachment; filename="Pagella"',
                )
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertNotIn("Content-Security-Policy", response.headers)

    def test_pdf_signature_overrides_a_general_content_type(self):
        response = self._response(b"%PDF-1.7\nreport", "application/octet-stream")
        self.assertEqual(response.content_type, "application/pdf")
        self.assertEqual(
            response.headers["Content-Disposition"],
            'inline; filename="Pagella.pdf"',
        )
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Content-Security-Policy", response.headers)

    def test_allowed_images_are_inline_and_do_not_use_pdf_names(self):
        for content_type, expected_type, extension in (
            ("Image/PNG", "image/png", ".png"),
            ("IMAGE/JPEG", "image/jpeg", ".jpg"),
        ):
            with self.subTest(content_type=content_type):
                response = self._response(b"image", content_type)
                self.assertEqual(response.content_type, expected_type)
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    f'inline; filename="Pagella{extension}"',
                )
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertNotIn("Content-Security-Policy", response.headers)

    def test_unknown_or_missing_type_is_an_attachment(self):
        for content_type in ("application/javascript", None):
            with self.subTest(content_type=content_type):
                response = self._response(b"content", content_type)
                self.assertEqual(response.content_type, "application/octet-stream")
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    'attachment; filename="Pagella"',
                )
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_error_responses_have_nosniff(self):
        missing = self._response(b"content", "application/pdf", ref="missing")
        empty = self._response(None, "application/pdf")
        self.assertEqual(missing.status, 404)
        self.assertEqual(empty.status, 502)
        self.assertEqual(missing.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(empty.headers["X-Content-Type-Options"], "nosniff")


if __name__ == "__main__":
    unittest.main()
