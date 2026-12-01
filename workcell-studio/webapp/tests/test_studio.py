import io
import json
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from threading import Event
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"webapp"), str(ROOT/"shared/src")]
import live
from planner import compile_plan, EXAMPLE
from server import App, open_studio_window


class Exchange:
    def __init__(self, path, body=None, origin="http://localhost:8737", page_loaded=None):
        method = "POST" if body is not None else "GET"
        message = json.dumps(body).encode() if body is not None else b""
        head = (f"{method} {path} HTTP/1.0\r\nHost: localhost:8737\r\nOrigin: {origin}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(message)}\r\n\r\n").encode()
        self.input, self.output = io.BytesIO(head+message), bytearray()
        App(self, ("127.0.0.1",1000), type("Server",(),{"server_port":8737, "page_loaded":page_loaded})())
        headers, self.body = bytes(self.output).split(b"\r\n\r\n",1)
        self.code = int(headers.split()[1])

    def makefile(self, *args):
        return self.input

    def sendall(self, data):
        self.output.extend(data)

    def json(self):
        return json.loads(self.body)


class StudioWindowTests(unittest.TestCase):
    url = "http://127.0.0.1:8743"

    def test_default_browser_accepts_url(self):
        with patch("server.webbrowser.open_new", return_value=True) as default, patch("server.subprocess.Popen") as launch:
            self.assertTrue(open_studio_window(self.url))
            default.assert_called_once_with(self.url)
            launch.assert_not_called()

    def test_only_serving_start_page_signals_load(self):
        page_loaded = Event()
        self.assertEqual(Exchange("/cell.css", page_loaded=page_loaded).code, 200)
        self.assertFalse(page_loaded.is_set())
        self.assertEqual(Exchange("/", page_loaded=page_loaded).code, 200)
        self.assertTrue(page_loaded.is_set())

    def test_accepted_browser_without_page_request_triggers_fallback(self):
        self.enterContext(patch("server.sys.platform", "win32"))
        self.enterContext(patch("server.webbrowser.open_new", return_value=True))
        fallback = self.enterContext(patch("server.request_windows_browser", return_value=True))
        for fallback_loaded in (False, True):
            with self.subTest(fallback_loaded=fallback_loaded):
                page_loaded = Mock(spec=Event)
                page_loaded.wait.side_effect = [False, fallback_loaded]
                with redirect_stdout(io.StringIO()) as notice:
                    self.assertEqual(open_studio_window(self.url, page_loaded), fallback_loaded)
                self.assertEqual(page_loaded.wait.call_args_list, [call(5), call(5)])
                fallback.assert_called_once_with(self.url)
                fallback.reset_mock()
                self.assertEqual(self.url in notice.getvalue(), not fallback_loaded)

    def test_windows_tries_installed_browser_when_default_fails(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        edge = Path(folder) / "Microsoft/Edge/Application/msedge.exe"
        edge.parent.mkdir(parents=True)
        edge.touch()
        self.enterContext(patch("server.sys.platform", "win32"))
        self.enterContext(patch.dict("os.environ", {"ProgramFiles": folder}, clear=True))
        self.enterContext(patch("server.webbrowser.open_new", return_value=False))
        launch = self.enterContext(patch("server.subprocess.Popen"))
        self.assertTrue(open_studio_window(self.url))
        launch.assert_called_once_with([str(edge), "--new-window", self.url])

        with patch.dict("os.environ", {"LOCALAPPDATA": folder}):
            launch.reset_mock()
            self.assertTrue(open_studio_window(self.url))
            profile = Path(folder) / "WorkcellStudio" / "PreviewBrowser" / "msedge"
            launch.assert_called_once_with([str(edge), "--new-window", "--no-first-run",
                                            f"--user-data-dir={profile}", self.url])

        launch.side_effect = OSError("launch failed")
        with redirect_stdout(io.StringIO()) as notice:
            self.assertFalse(open_studio_window(self.url))
        self.assertIn(self.url, notice.getvalue())


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(live,"DB",Path(tmp.name)/"test.db"))

    def test_preview_offline_and_start_without_access(self):
        preview = Exchange("/plan",{"source":EXAMPLE})
        self.assertEqual(preview.code,200,preview.body)
        data = preview.json()
        self.assertEqual(len(data["steps"]),12)
        self.assertEqual(len(data["result"]["readings"]),96)
        self.assertEqual(data["result"]["plate"],"PREVIEW")
        self.assertEqual(data["steps"][-1][0],"bench")
        with patch.object(live,"config",return_value={}), patch.object(live,"invoke") as invoke:
            self.assertEqual(Exchange("/start",{"id":data["id"]}).code,400)
            invoke.assert_not_called()

    def test_variation_reaches_preview_and_real_command(self):
        src = "Mix the plate for 2 minutes at 650 rpm. Read all 96 wells at 492 nm. Flag wells above 0.02 OD."
        p=Exchange("/plan",{"source":src}).json()
        self.assertTrue(p["result"]["passed"])
        self.assertIn("120 s bei 650 rpm",p["steps"][2][2])
        with patch.object(live,"availability",return_value=""), patch.object(live.threading,"Thread") as thread:
            live.start(p["id"])
            live.start(p["id"])
            thread.assert_called_once()
            params = thread.call_args.kwargs["args"][1]
        with patch.object(live,"invoke",side_effect=["", "run aa-11 started (SCHEDULED)."]) as invoke:
            live.execute(p["id"],params)
            args = invoke.call_args_list[-1].args
            self.assertIn("seconds=120",args)
            self.assertIn("rpm=650",args)
            self.assertIn("threshold=0.02",args)
            self.assertEqual(live.status(p["id"])["run"],"aa-11")

    def test_original_challenge(self):
        self.assertEqual(compile_plan((ROOT/"challenges/level-1-wash-check.md").read_text(encoding="utf-8")), compile_plan(EXAMPLE))

    def test_unknown_stops(self):
        for text in (EXAMPLE+" Zentrifugiere danach.",EXAMPLE.replace("492","450"),EXAMPLE.replace("60 Sekunden","kurz"),EXAMPLE.replace("500 rpm","500 rpm 37 nm")):
            with self.subTest(text=text):
                self.assertEqual(Exchange("/plan",{"source":text}).code,400)

    def test_same_origin_and_static_files(self):
        for path in ("/","/app.js","/style.css","/config"):
            self.assertEqual(Exchange(path).code,200)
        self.assertEqual(Exchange("/plan",{"source":EXAMPLE},"https://example.com").code,403)
        self.assertEqual(Exchange("/.env").code,404)
