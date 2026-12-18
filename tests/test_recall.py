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
