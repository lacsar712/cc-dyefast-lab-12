# -*- coding: utf-8 -*-
"""race_df_pendgrade_12 · 双会话并发抢封脚本。

两个联读席（各自独立登录会话）对同一坯布批并发点封样：
  场景甲：色差已判 A 级 —— 只许一成，另一席被拒；
  场景乙：色差仍待判   —— 两席都必须被拦，零封样零账册。

用法：
  python -I race_df_pendgrade_12.py --base http://127.0.0.1:13400
脚本只调只读/状态 HTTP 口，不直连数据库；断言失败以退出码 1 报红。
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

LOT = "LOT-玄青21"
USER = "dispatcher"
PASSWORD = "dyefast"


class Session:
    def __init__(self, base: str, tag: str) -> None:
        self.base = base.rstrip("/")
        self.tag = tag
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def _call(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                payload = json.loads(exc.read().decode("utf-8"))
            except json.JSONDecodeError:
                payload = {"detail": exc.reason}
            return exc.code, payload

    def login(self) -> None:
        code, data = self._call("POST", "/api/login", {"username": USER, "password": PASSWORD})
        if code != 200 or not data.get("ok"):
            raise RuntimeError(f"[{self.tag}] 登录失败：{code} {data}")

    def find_card_id(self) -> int:
        code, data = self._call("GET", "/api/cards")
        if code != 200:
            raise RuntimeError(f"[{self.tag}] 读色卡列表失败：{code} {data}")
        for row in data.get("items", []):
            if row.get("lot_no") == LOT and row.get("status") != "作废":
                return int(row["id"])
        raise RuntimeError(f"[{self.tag}] 未找到 {LOT} 的色卡")

    def find_grade_id(self) -> int:
        code, data = self._call("GET", "/api/grades")
        if code != 200:
            raise RuntimeError(f"[{self.tag}] 读判级列表失败：{code} {data}")
        for row in data.get("items", []):
            if row.get("lot_no") == LOT:
                return int(row["id"])
        raise RuntimeError(f"[{self.tag}] 未找到 {LOT} 的判级记录")

    def lamp(self) -> dict:
        code, data = self._call("GET", f"/api/dye/report/{urllib.parse.quote(LOT)}")
        if code != 200:
            raise RuntimeError(f"[{self.tag}] 看灯失败：{code} {data}")
        return data["seal_lamp"]

    def adjudge_a(self, grade_id: int) -> tuple[int, dict]:
        return self._call("POST", f"/api/grades/{grade_id}/adjudge", {"rank": "A级"})

    def seal(self, card_id: int) -> tuple[int, dict]:
        return self._call("POST", f"/api/cards/{card_id}/status", {"status": "已封样"})


def _build_pending_chain() -> None:
    """在当前进程的隔离库里补齐 LOT-玄青21 主链，色差停在待判、色卡为草稿。"""
    from seed import seed_data
    from services import (
        card_svc, grade_svc, light_svc, pad_svc, recipe_svc, rub_svc, wash_svc,
    )
    seed_data()
    a = "race-setup"
    recipe_svc.create_item(
        {"recipe_no": "RC-玄青-E", "lot_no": LOT, "dye_code": "BLACK-E", "status": "定方"}, a)
    pad_svc.create_item(
        {"run_no": "PAD-21", "lot_no": LOT, "recipe_no": "RC-玄青-E",
         "speed_mpm": 26.0, "status": "已落布"}, a)
    wash_svc.create_item({"test_no": "WS-21", "lot_no": LOT, "grade": 4.0, "status": "达标"}, a)
    rub_svc.create_item(
        {"test_no": "RB-21", "lot_no": LOT, "dry_grade": 4.0, "wet_grade": 3.5, "status": "达标"}, a)
    light_svc.create_item(
        {"test_no": "LT-21", "lot_no": LOT, "hours": 20.0, "grade": 4.0, "status": "达标"}, a)
    grade_svc.create_item(
        {"grade_no": "DG-21", "lot_no": LOT, "de_cmc": 1.1, "rank": "待定", "status": "待判"}, a)
    card_svc.create_item(
        {"card_no": "SC-玄青21", "lot_no": LOT, "grade_no": "DG-21", "status": "草稿色卡"}, a)


class _IsolatedServer:
    """独立数据目录 + 独立端口的真实 waitress 服务，跑完即关。"""

    def __init__(self, port: int) -> None:
        self.data_dir = tempfile.mkdtemp(prefix="df12_race_")
        self.port = port
        self._thread: threading.Thread | None = None
        self._server = None

    def __enter__(self) -> str:
        os.environ["DYEFAST_DATA"] = self.data_dir
        import db
        db.DATA_DIR = Path(self.data_dir)
        db.DB_PATH = Path(self.data_dir) / "dyefast.sqlite3"
        _build_pending_chain()
        from waitress import create_server
        from app_factory import create_app
        self._server = create_server(create_app(), host="127.0.0.1", port=self.port, threads=4)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        base = f"http://127.0.0.1:{self.port}"
        _wait_ready(base)
        return base

    def __exit__(self, *exc) -> None:
        if self._server is not None:
            self._server.close()


def _wait_ready(base: str, tries: int = 40) -> None:
    import time
    for _ in range(tries):
        try:
            with urllib.request.urlopen(base + "/api/session", timeout=2):
                return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.25)
    raise RuntimeError(f"测试服务未就绪：{base}")


def run_scenario(base: str, name: str, judge_first: bool) -> int:
    s1 = Session(base, "联读席甲")
    s2 = Session(base, "联读席乙")
    s1.login(); s2.login()
    card_id = s1.find_card_id()
    grade_id = s1.find_grade_id()

    if judge_first:
        code, data = s1.adjudge_a(grade_id)
        print(f"[{name}] 判级落锤 A级 -> {code} {data.get('detail', 'ok')}")
    lamp_before = s1.lamp()
    print(f"[{name}] 封前齐套灯：{lamp_before['lamp']} sealable={lamp_before['sealable']} reasons={lamp_before['reasons']}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(s1.seal, card_id)
        f2 = pool.submit(s2.seal, card_id)
        r1, r2 = f1.result(), f2.result()
    print(f"[{name}] 席甲封样 -> {r1[0]} {r1[1].get('detail') or r1[1].get('item', {}).get('status')}")
    print(f"[{name}] 席乙封样 -> {r2[0]} {r2[1].get('detail') or r2[1].get('item', {}).get('status')}")

    lamp_after = s1.lamp()
    print(f"[{name}] 封后齐套灯：{lamp_after['lamp']} grade_status={lamp_after['grade_status']}")

    ok_codes = [r1[0], r2[0]]
    if judge_first:
        wins = sum(1 for c in ok_codes if c == 200)
        ok = wins == 1 and sorted(ok_codes) == [200, 400]
        print(f"[{name}] 期望一成一拒，实际成功 {wins} 次 -> {'PASS' if ok else 'FAIL'}")
    else:
        ok = all(c == 400 for c in ok_codes) and lamp_after["grade_status"] == "待判"
        print(f"[{name}] 期望双拒且色差仍待判 -> {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="外置已起服务地址；缺省自动用临时库起两局隔离服务")
    ap.add_argument("--port", type=int, default=13412)
    args = ap.parse_args()

    if args.base:
        rc = run_scenario(args.base, "场景甲·已判抢封", judge_first=True)
        rc |= run_scenario(args.base, "场景乙·待判双拦", judge_first=False)
    else:
        rc = 0
        with _IsolatedServer(args.port) as base_a:
            rc |= run_scenario(base_a, "场景甲·已判抢封", judge_first=True)
        with _IsolatedServer(args.port + 1) as base_b:
            rc |= run_scenario(base_b, "场景乙·待判双拦", judge_first=False)
    print("RACE RESULT:", "PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main())
