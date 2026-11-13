import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from studyhub.services.anki import AnkiError
from studyhub.services.todo import Todo
from studyhub.services.weather import Weather
from studyhub.protocol import encode_frame


class PanelServiceTests(unittest.TestCase):
    def test_task_edits_persist_replay_once_and_reject_stale_version(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"tasks.sqlite3"
            todo=Todo(path,"Asia/Shanghai")
            first=todo.execute("todo.create",{"title":"Finish the lab report"},"add-1")
            again=todo.execute("todo.create",{"title":"Finish the lab report"},"add-1")
            self.assertEqual(again["total"],1)
            task=first["tasks"][0]
            payload={"task_id":task["id"],"version":task["version"],"completed":True}
            self.assertEqual(todo.execute("todo.complete",payload,"done-1")["completed"],1)
            self.assertTrue(todo.execute("todo.complete",payload,"done-1")["replayed"])
            with self.assertRaises(AnkiError): todo.execute("todo.complete",payload,"different-op")
            restored=Todo(path,"Asia/Shanghai").execute("todo.list",{})
            self.assertTrue(restored["tasks"][0]["completed"])
            self.assertEqual(restored["tasks"][0]["version"],2)

    def test_five_long_tasks_fit_wire_limit_and_paginate(self):
        with tempfile.TemporaryDirectory() as temp:
            todo=Todo(Path(temp)/"tasks.sqlite3","Asia/Shanghai")
            for i in range(6): todo.execute("todo.create",{"title":"学"*80+str(i)},f"add-{i}")
            page=todo.execute("todo.list",{"page":0})
            self.assertEqual(len(page["tasks"]),5)
            self.assertEqual(page["pages"],2)
            self.assertEqual(len(todo.execute("todo.list",{"page":1})["tasks"]),1)
            frame=encode_frame(dict(v=1,type="response",session="test",request_id="tasks",op="todo.list",status="ok",payload={"result":page}))
            self.assertLessEqual(len(frame),4096)

    def test_weather_requests_only_visible_metrics_and_handles_missing_high_low(self):
        weather=Weather(SimpleNamespace(latitude=39.9,longitude=116.4,timezone="Asia/Shanghai",city="北京"))
        class Reply:
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def read(self,*a): return json.dumps({"current":{"time":"2026-11-14T00:30","temperature_2m":7.4,"weather_code":0},
                                               "daily":{"temperature_2m_max":[None]}}).encode()
        with patch("studyhub.services.weather.urlopen",return_value=Reply()) as request:
            data=weather._read()
        query=parse_qs(urlparse(request.call_args.args[0]).query)
        self.assertEqual(query["current"],["temperature_2m,weather_code"])
        self.assertNotIn("relative_humidity_2m",request.call_args.args[0])
        self.assertEqual(data["temperature"],"7")
        self.assertEqual(data["high_low"],"H --°  /  L --°")
        self.assertNotIn("Fetched:",data["text"])
        self.assertEqual(data["updated"],"11-14 00:30")
