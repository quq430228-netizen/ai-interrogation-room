import json
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SERVER_SCRIPT = ROOT_DIR / "server.py"
TEST_PORT = 18791
BASE_URL = f"http://127.0.0.1:{TEST_PORT}"


def http_req(method: str, path: str, payload: dict | None = None) -> tuple[int, str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"} if payload is not None else {}
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


class InterrogationServerTests(unittest.TestCase):
    proc = None

    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.Popen(
            [sys.executable, str(SERVER_SCRIPT), "--port", str(TEST_PORT)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for _ in range(40):
            try:
                code, _ = http_req("GET", "/api/status")
                if code == 200:
                    return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError("Test server failed to start")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=3)
            except Exception:
                cls.proc.kill()

    def test_static_and_traversal(self):
        code, html = http_req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("btnBlindbox", html)
        self.assertIn("hrChartCanvas", html)
        self.assertIn("btnExportPng", html)

        code, css = http_req("GET", "/static/style.css")
        self.assertEqual(code, 200)
        self.assertIn("float-fx", css)

        code, js = http_req("GET", "/static/app.js")
        self.assertEqual(code, 200)
        self.assertIn("exportReportPng", js)

        code, _ = http_req("GET", "/static/../server.py")
        self.assertEqual(code, 404)

    def test_status_six_cases_no_spoilers_and_shuffled(self):
        orders = {cid: set() for cid in ("intern_db", "starship_android", "manor_butler", "studio_ai_render", "livestream_anchor", "manor_will")}
        for _ in range(8):
            code, body = http_req("GET", "/api/status")
            self.assertEqual(code, 200)
            st = json.loads(body)
            self.assertTrue(st["ok"])
            self.assertEqual(st["version"], "4.0.0")
            self.assertEqual(len(st["cases"]), 6)
            for c in st["cases"]:
                self.assertNotIn("truth", c)
                self.assertEqual(len(c["evidences"]), 5)
                self.assertEqual(c["key_evidence_count"], 3)
                for ev in c["evidences"]:
                    self.assertNotIn("is_key", ev)
                    self.assertNotIn("weak_point_id", ev)
                orders[c["id"]].add(tuple(ev["id"] for ev in c["evidences"]))
        self.assertTrue(any(len(v) > 1 for v in orders.values()), "Expected shuffled evidence order across requests")

    def _run_victory_flow(self, case_id: str, key_ev_ids: list[str]):
        bd, pr, hr = 0, 0, 76
        used = []
        plan = [
            ("offer_coffee", True, None, "先喝杯热咖啡，慢慢聊。"),
            ("normal", False, key_ev_ids[0], "解释一下这个关键证据！"),
            ("slam_table", False, key_ev_ids[1], "再给你看一条铁证！"),
            ("fake_confession", False, key_ev_ids[2], "外面的人全招了，你还想瞒？"),
        ]
        last = None
        for idx, (tactic, wt, ev_id, q) in enumerate(plan, 1):
            code, body = http_req("POST", "/api/interrogate", {
                "mode": "demo",
                "difficulty": "normal",
                "case_id": case_id,
                "question": q,
                "turn": idx,
                "max_turns": 6,
                "current_breakdown": bd,
                "current_pressure": pr,
                "current_heart_rate": hr,
                "tactic": tactic,
                "wiretap": wt,
                "evidence_id": ev_id,
                "used_evidences": used,
                "history": [],
            })
            self.assertEqual(code, 200, f"{case_id} turn {idx}: {body}")
            r = json.loads(body)
            self.assertTrue(r["ok"])
            if idx == 1:
                self.assertLessEqual(r["heart_rate"], 95)
            if ev_id and r["evidence_outcome"] == "key_new":
                used.append(ev_id)
            bd, pr, hr = r["breakdown"], r["pressure"], r["heart_rate"]
            last = r
        self.assertTrue(last["confessed"])
        self.assertEqual(last["outcome"], "confessed")
        self.assertEqual(last["breakdown"], 100)
        self.assertIn("case_truth", last)
        self.assertEqual(len(last["key_evidence_ids"]), 3)

    def test_demo_victory_cases_1_5_6(self):
        self._run_victory_flow("intern_db", ["ev_coffee", "ev_card", "ev_ssh"])
        self._run_victory_flow("livestream_anchor", ["ev_price_log", "ev_walkie", "ev_shipping"])
        self._run_victory_flow("manor_will", ["ev_bt_log", "ev_uv_shoe", "ev_safe_fp"])

    def test_hardcore_lawyer_walkout(self):
        code, body = http_req("POST", "/api/interrogate", {
            "mode": "demo", "difficulty": "hardcore", "case_id": "livestream_anchor",
            "question": "这润喉糖就是罪证！", "turn": 1, "max_turns": 4,
            "current_breakdown": 0, "current_pressure": 0, "current_heart_rate": 76,
            "tactic": "slam_table", "evidence_id": "ev_lozenge", "used_evidences": [], "history": [],
        })
        r1 = json.loads(body)
        self.assertEqual(code, 200)
        self.assertTrue(r1["counter_attack"])
        self.assertGreater(r1["pressure_delta"], 58)  # 1.25x hardcore multiplier

        code, body = http_req("POST", "/api/interrogate", {
            "mode": "demo", "difficulty": "hardcore", "case_id": "livestream_anchor",
            "question": "别装了你已经招了！", "turn": 2, "max_turns": 4,
            "current_breakdown": r1["breakdown"], "current_pressure": r1["pressure"], "current_heart_rate": r1["heart_rate"],
            "tactic": "fake_confession", "evidence_id": "ev_cuecard", "used_evidences": [], "history": [],
        })
        r2 = json.loads(body)
        self.assertEqual(code, 200)
        self.assertTrue(r2["lawyer_called"])
        self.assertEqual(r2["outcome"], "lawyer")
        self.assertEqual(r2["pressure"], 100)

    def test_blindbox_all_four_themes(self):
        for theme in ("workplace", "campus", "scifi", "manor"):
            code, body = http_req("POST", "/api/generate-case", {"mode": "demo", "theme": theme})
            self.assertEqual(code, 200, f"theme {theme}: {body}")
            res = json.loads(body)
            self.assertTrue(res["ok"])
            self.assertFalse(res["is_real_ai"])
            c = res["case"]
            self.assertTrue(c["id"].startswith("bb_"))
            self.assertNotIn("truth", c)
            self.assertEqual(len(c["evidences"]), 5)

            code, rev_body = http_req("POST", "/api/reveal", {"case_id": c["id"]})
            rev = json.loads(rev_body)
            self.assertEqual(code, 200)
            self.assertTrue(rev["truth"])
            self.assertEqual(len(rev["key_evidence_ids"]), 3)

            code, turn_body = http_req("POST", "/api/interrogate", {
                "mode": "demo", "case_id": c["id"], "question": "解释这件证据！",
                "turn": 1, "max_turns": 6, "current_breakdown": 0, "current_pressure": 0,
                "current_heart_rate": 76, "tactic": "normal",
                "evidence_id": rev["key_evidence_ids"][0], "used_evidences": [], "history": [],
            })
            t_res = json.loads(turn_body)
            self.assertEqual(code, 200)
            self.assertEqual(t_res["event_type"], "objection_hit")

    def test_api_empty_key_errors(self):
        code, body = http_req("POST", "/api/test-api", {"api_config": {"api_key": ""}})
        self.assertEqual(code, 400)
        err = json.loads(body)
        self.assertFalse(err["ok"])
        self.assertIn("API Key", err["error"])
        self.assertNotIn("Traceback", err["error"])


if __name__ == "__main__":
    unittest.main()
