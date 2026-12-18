"""以固定输入和参考输出检查 HandShake 命令行。"""

import codecs
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPT = ROOT / "skills/handshake/scripts/recall.py"


def sample(name):
    return (HERE / name).read_text(encoding="utf-8")


class RecallTest(unittest.TestCase):
    def setUp(self):
        tmp = ROOT / "tmp"
        tmp.mkdir(exist_ok=True)
        project = tempfile.TemporaryDirectory(dir=tmp)
        self.addCleanup(self.cleanup_project, project)
        self.project = Path(project.name)
        self.path = self.project / "docs/codex/STATUS.md"
        self.path.parent.mkdir(parents=True)

    @staticmethod
    def cleanup_project(project):
        # Windows 同步程序可能短暂持有新文件，仅清理临时目录时重试。
        for _ in range(15):
            try:
                project.cleanup()
                return
            except PermissionError:
                time.sleep(0.2)
        project.cleanup()

    def load_fixture(self):
        self.path.write_bytes(sample("data/STATUS.md").encode())

    def call(self, *args, data="", error=False):
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", SCRIPT, self.project, *args],
            cwd=self.project, input=data.encode(), capture_output=True,
        )
        self.assertEqual(proc.returncode, 2 if error else 0, proc.stderr.decode())
        return proc.stdout.decode()

    def test_resume(self):
        self.load_fixture()
        before = self.path.read_bytes()
        self.assertEqual(self.call(), sample("ref/overview.txt"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_legacy(self):
        self.path.write_bytes(sample("data/legacy.md").encode())
        self.assertEqual(self.call(), sample("ref/legacy.txt"))

    def test_search_and_expand(self):
        self.load_fixture()
        for query in ("解码器超时", "DRAIN_queue", "解码器 sample.mkv"):
            self.assertEqual(self.call("--search", query), sample("ref/search.txt"))
        self.assertEqual(self.call("--expand", "L15"), sample("ref/expand.txt"))
        self.assertEqual(self.call("--search", "unrelated"), "No matches.\n")

    def test_isolation(self):
        self.load_fixture()
        nested = self.project / "child/docs/codex"
        nested.mkdir(parents=True)
        (nested / "STATUS.md").write_bytes(sample("data/legacy.md").encode())
        self.assertEqual(self.call("--search", "早期记录"), "No matches.\n")

    def test_retry(self):
        raw = codecs.BOM_UTF8 + sample("data/STATUS.md").replace("\n", "\r\n").encode()
        self.path.write_bytes(raw)
        entry = sample("data/entry.md")
        replies = [self.call("--append", data=entry) for _ in range(2)]
        self.assertEqual("".join(replies), sample("ref/append.txt"))
        self.assertEqual(self.path.read_bytes(), raw + b"\r\n" + entry.replace("\n", "\r\n").encode())
        self.assertIn("检查完成", self.call())

    def test_invalid(self):
        self.load_fixture()
        before = self.path.read_bytes()
        self.call("--append", data="not an entry", error=True)
        self.call("--append", data=sample("data/entry.md") + "```md", error=True)
        self.call("--expand", "L777", error=True)
        self.call("--budget", "120", error=True)
        self.call("--search", "  ", error=True)
        self.assertEqual(self.path.read_bytes(), before)

    def test_nonstandard_append(self):
        self.path.write_bytes(sample("data/legacy.md").encode())
        self.call("--append", data=sample("data/entry.md"), error=True)

    def test_missing(self):
        self.call(error=True)
        self.assertFalse(self.path.exists())

    def test_large_log(self):
        # 旧命中必须仍可定位，不能只在摘要或日志尾部搜索。
        records = "".join(
            f"\n### 2026-10-{day:02} {hour:02}:30 - Codex\n- 信息" + "甲" * 160 + "\n"
            for day in range(1, 29) for hour in range(24)
        )
        self.path.write_bytes((sample("data/STATUS.md") + records * 3).encode())
        for size in (160, 800, 2400):
            out = self.call("--budget", str(size))
            self.assertLessEqual(len(out), size)
            self.assertIn("2026-10-28 23:30", out)
            self.assertNotIn("drain_queue", out)
        self.assertEqual(self.call("--search", "drain_queue"), sample("ref/search.txt"))
        self.assertEqual(self.call("--search", "信息", "--limit", "2").count("信息"), 2)

    def test_paging(self):
        block = "## 当前状态\n" + "甲" * 3700 + "命中位置" + "乙" * 400
        self.path.write_bytes(block.encode())
        result = self.call("--search", "命中位置")
        ref = re.match(r"\[(L1:\d+)\]", result)[1]
        self.assertIn("命中位置", self.call("--expand", ref))
        chunks = []
        ref = "L1"
        for _ in range(10):
            page = self.call("--expand", ref, "--budget", "700")
            self.assertLessEqual(len(page), 700)
            text, sep, tail = page[:-1].partition("\n[next --expand ")
            chunks.append(text)
            if not sep:
                break
            ref = tail[:-1]
        self.assertEqual("".join(chunks), block)

    def test_ledger(self):
        self.path.write_bytes(sample("data/ledger.md").encode())
        actual = self.call("--state")
        stripped = re.sub(r"^\[L[0-9:]+\] - ", "", actual, flags=re.M)
        self.assertEqual(stripped, sample("ref/ledger.txt"))
        current = self.call()
        self.assertIn("只用公开来源", current)
        self.assertNotIn("插图待验收", current)
        pending = self.call("--search", "待办")
        for word in ("缺少授权", "等待确认", "复核脚注"):
            self.assertIn(word, pending)
        for word in ("插图待验收", "开始调查", "旧口径", "仅作示例"):
            self.assertNotIn(word, pending)

    def test_state_page(self):
        self.path.write_bytes(sample("data/ledger.md").encode())
        page = self.call("--state", "--budget", "180")
        self.assertLessEqual(len(page), 180)
        offset = re.search(r"--skip (\d+)", page)[1]
        after = self.call("--state", "--skip", offset)
        self.assertEqual(page[:page.rfind("[")] + after, self.call("--state"))

    def test_resolution(self):
        self.path.write_bytes(sample("data/review.md").encode())
        self.assertEqual(self.call(), sample("ref/review.txt"))
        self.assertEqual(self.call("--search", "五倍缩放"), sample("ref/scale.txt"))
        self.assertIn("翻译仍需双人核对", self.call("--search", "翻译待办"))
        self.assertNotIn("v4.1.0 待验收", self.call("--search", "待办"))

    def test_collection(self):
        self.path.write_bytes(sample("data/archive.md").encode())
        for term in ("permanent exclusions", "ff7801234"):
            self.assertEqual(self.call("--search", term), sample("ref/archive.txt"))
        partial = self.call("--search", "permanent exclusions", "--budget", "210")
        self.assertLessEqual(len(partial), 210)
        count, ref = re.search(r"(\d+)/5 rows, --expand (L[0-9:]+)", partial).groups()
        tail = self.call("--expand", ref)
        self.assertEqual(len(tail.splitlines()) + int(count), 5)
        self.assertIn("ff7801234", self.call("--search", "ff7801234", "--budget", "180"))

    def test_scoped_tasks(self):
        self.path.write_bytes(sample("data/ledger.md").encode())
        self.assertEqual(self.call("--search", "脚注待办"), sample("ref/footnote.txt"))
        self.assertEqual(self.call("--search", "插图待办"), "No matches.\n")
        self.assertEqual(self.call("--search", "pending translation"), "No matches.\n")

    def test_multiple_tables(self):
        self.path.write_bytes(sample("data/regions.md").encode())
        self.assertEqual(self.call("--search", "永久排除"), sample("ref/regions.txt"))

    def test_rewrite(self):
        self.path.write_bytes(sample("data/catalog.md").encode())
        before = self.path.read_bytes()
        self.assertEqual(self.call("--probe", "buying freeze"), "No matches.\n")
        result = self.call("--probe", "acquisition", "--anchor", "ＡＴＬＡＳ", "--limit", "1")
        self.assertEqual(result, sample("ref/probe.txt"))
        ref = result.split("]")[0][1:]
        self.assertTrue(self.call("--expand", ref).startswith("- Acquisition suspended"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_probe_context(self):
        self.path.write_bytes(sample("data/catalog.md").encode())
        self.assertEqual(self.call("--probe", "Atlas", "--limit", "1"), sample("ref/catalog.txt"))
        self.assertEqual(self.call("--probe", "pending", "--anchor", "Atlas"), "No matches.\n")
        self.assertEqual(self.call("--search", "acquisition", "--anchor", "unknown"), "No matches.\n")
        self.assertIn("west wing", self.call("--search", "acquisition", "--anchor", "Terra"))
        self.assertNotIn("east wing", self.call("--search", "acquisition", "--anchor", "Terra"))

    def test_probe_collection(self):
        self.path.write_bytes(sample("data/archive.md").encode())
        self.assertEqual(self.call("--probe", "permanent exclusions"), sample("ref/archive.txt"))
        self.assertIn("--expand L2:", self.call("--probe", "permanent exclusions", "--budget", "210"))

    def test_probe_limits(self):
        self.path.write_bytes(sample("data/catalog.md").encode())
        for args in (("--probe", " "), ("--anchor", "Atlas"), ("--probe", "a", "--search", "b"),
                     ("--probe", "a", "--anchor", " "), ("--state", "--anchor", "Atlas")):
            self.call(*args, error=True)
        page = self.call("--probe", "acquisition", "--budget", "160")
        self.assertLessEqual(len(page), 160)
        self.assertIn("Acquisition", page)
