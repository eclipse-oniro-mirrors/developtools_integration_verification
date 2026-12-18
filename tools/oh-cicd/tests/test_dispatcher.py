#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_dispatcher.py — dispatcher 单元测试（stdlib unittest，零第三方依赖）

运行:
    python3 tests/test_dispatcher.py            # 精简输出
    python3 tests/test_dispatcher.py -v         # 逐用例输出

覆盖面（对应 oh-cicd issue #3 各条款）:
    - §3.2 声明 schema 校验（version/id/paths/command/timeout/mode、坏文件隔离、json 支持）
    - §3.2 paths 触发过滤（glob 匹配）
    - §3.4 命令白名单（解释器/路径前缀/逃逸/元字符）
    - §3.4 secrets 隔离（敏感环境变量不透传给仓声明命令）
    - §3.2 mode 灰度（warn 命中降级为告警）
    - 执行语义（超时上限钳制、退出码→结果元组映射）
    - 端到端: 伪工作区探测→执行→汇总（零声明仓静默跳过）
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dispatcher import (  # noqa: E402
    CheckDecl, _load_decl_file, _result, paths_match, run_declared,
    scrub_secrets, validate_command, dispatch, _fail_detail,
    _echo_declared_output, _clip_output,
)

try:
    import yaml                                     # 仅 *.yaml 声明用例需要
    HAS_YAML = bool(yaml)                           # 引用一次，避免误报 unused
except ImportError:
    HAS_YAML = False

def make_decl(**kw) -> CheckDecl:
    """构造一条声明（字段可覆盖），供退出码映射/执行类用例使用"""
    base = dict(repo_key="demo-repo", repo_dir=Path("."), source="prcheck.yaml",
                id="check", paths=["**"], command="python3 .gitcode/scripts/x.py",
                timeout=60, mode="strict")
    base.update(kw)
    return CheckDecl(**base)


class TestPathsMatch(unittest.TestCase):
    """§3.2 paths 触发过滤"""

    def test_exact_path(self):
        self.assertTrue(paths_match(["src/a.py"], ["src/a.py"]))

    def test_glob_star_cross_slash(self):
        self.assertTrue(paths_match(["src/**"], ["src/b/c.py"]))
        self.assertTrue(paths_match([".gitcode/**"], [".gitcode/ci/prcheck.yaml"]))

    def test_glob_any(self):
        self.assertTrue(paths_match(["**"], ["anything/x"]))

    def test_no_match(self):
        self.assertFalse(paths_match(["docs/**"], ["src/a.py"]))

    def test_empty_changed(self):
        self.assertFalse(paths_match(["**"], []))


class TestValidateCommand(unittest.TestCase):
    """§3.4 命令白名单安全校验"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(self._td.name)
        script = self.repo / ".gitcode" / "scripts" / "x.py"
        script.parent.mkdir(parents=True)
        script.write_text("print('x')\n", encoding="utf-8")

    def tearDown(self):
        self._td.cleanup()

    def test_ok_with_placeholder(self):
        tokens, err = validate_command(
            "python3 .gitcode/scripts/x.py ${CHANGED_PATHS}", self.repo)
        self.assertEqual(err, "")
        self.assertEqual(tokens[0], "python3")
        self.assertIn("${CHANGED_PATHS}", tokens)

    def test_reject_bad_interpreter(self):
        tokens, err = validate_command("curl http://evil.example.com", self.repo)
        self.assertIsNone(tokens)
        self.assertIn("白名单", err)

    def test_reject_interpreter_path(self):
        tokens, err = validate_command("/usr/bin/python3 .gitcode/scripts/x.py", self.repo)
        self.assertIsNone(tokens)

    def test_reject_absolute_script(self):
        tokens, err = validate_command("python3 /etc/passwd", self.repo)
        self.assertIsNone(tokens)
        self.assertIn("相对路径", err)

    def test_reject_traversal(self):
        tokens, err = validate_command(
            "python3 .gitcode/scripts/../../x.py", self.repo)
        self.assertIsNone(tokens)
        self.assertIn("..", err)

    def test_reject_wrong_prefix(self):
        tokens, err = validate_command("python3 scripts/x.py", self.repo)
        self.assertIsNone(tokens)
        self.assertIn(".gitcode/", err)

    def test_reject_shell_metachars(self):
        for cmd in ("python3 .gitcode/scripts/x.py $(rm -rf /)",
                    "python3 .gitcode/scripts/x.py $HOME",
                    "python3 .gitcode/scripts/x.py a;b",
                    "python3 .gitcode/scripts/x.py a|b"):
            tokens, err = validate_command(cmd, self.repo)
            self.assertIsNone(tokens, cmd)
            self.assertIn("禁止字符", err, cmd)

    def test_reject_single_token(self):
        tokens, err = validate_command("python3", self.repo)
        self.assertIsNone(tokens)
        self.assertIn("解释器", err)


class TestLoadDeclFile(unittest.TestCase):
    """§3.2 声明 schema 校验（json 用例不依赖 PyYAML；yaml 用例条件跳过）"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def _write(self, name: str, content: str) -> Path:
        p = self.repo / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_valid_json_defaults(self):
        p = self._write("prcheck.json", json.dumps(
            {"version": 1, "checks": [
                {"id": "a", "paths": ["src/**"],
                 "command": "python3 .gitcode/scripts/x.py"}]}))
        decls, errors = _load_decl_file(p, "r", self.repo)
        self.assertEqual(errors, [])
        self.assertEqual(len(decls), 1)
        d = decls[0]
        self.assertEqual(d.mode, "warn")          # mode 缺省 warn
        self.assertEqual(d.timeout, 300)          # timeout 缺省 300
        self.assertEqual(d.source, "prcheck.json")

    def test_bad_version(self):
        p = self._write("bad.json", json.dumps({"version": 2, "checks": []}))
        _, errors = _load_decl_file(p, "r", self.repo)
        self.assertTrue(any("version" in e for e in errors))

    def test_missing_id(self):
        p = self._write("bad.json", json.dumps(
            {"version": 1, "checks": [{"paths": ["**"], "command": "x"}]}))
        _, errors = _load_decl_file(p, "r", self.repo)
        self.assertTrue(any("id" in e for e in errors))

    def test_bad_timeout_and_mode(self):
        p = self._write("bad.json", json.dumps(
            {"version": 1, "checks": [
                {"id": "a", "paths": ["**"], "command": "x",
                 "timeout": True, "mode": "loud"}]}))
        _, errors = _load_decl_file(p, "r", self.repo)
        self.assertTrue(any("timeout" in e for e in errors))
        self.assertTrue(any("mode" in e for e in errors))

    def test_empty_checks(self):
        p = self._write("bad.json", json.dumps({"version": 1, "checks": []}))
        _, errors = _load_decl_file(p, "r", self.repo)
        self.assertTrue(any("checks" in e for e in errors))

    def test_malformed_json(self):
        p = self._write("bad.json", "{not json")
        _, errors = _load_decl_file(p, "r", self.repo)
        self.assertTrue(errors)

    @unittest.skipUnless(HAS_YAML, "PyYAML 未安装，跳过 yaml 声明用例")
    def test_valid_yaml(self):
        p = self._write("prcheck.yaml", (
            "version: 1\n"
            "checks:\n"
            "  - id: gate-config\n"
            "    paths: ['.gitcode/**']\n"
            "    command: python3 .gitcode/scripts/validate.py ${CHANGED_PATHS}\n"
            "    timeout: 120\n"
            "    mode: warn\n"))
        decls, errors = _load_decl_file(p, "r", self.repo)
        self.assertEqual(errors, [])
        d = decls[0]
        self.assertEqual(d.id, "gate-config")
        self.assertEqual(d.timeout, 120)
        self.assertEqual(d.mode, "warn")


class TestScrubSecrets(unittest.TestCase):
    """§3.4 secrets 隔离：敏感环境变量不透传给仓声明命令"""

    def test_scrub_exact_and_suffixes(self):
        env = {"GITCODE_TOKEN": "t", "CI_SECRET": "s", "DB_PASSWORD": "p",
               "MY_KEY": "k", "AUTH_CREDENTIAL": "c", "PATH": "/bin", "HOME": "/root",
               "CHANGED_PATHS": "a.py"}
        removed = scrub_secrets(env)
        self.assertEqual(sorted(removed),
                         ["AUTH_CREDENTIAL", "CI_SECRET", "DB_PASSWORD",
                          "GITCODE_TOKEN", "MY_KEY"])
        self.assertNotIn("GITCODE_TOKEN", env)
        self.assertIn("PATH", env)
        self.assertIn("HOME", env)
        self.assertIn("CHANGED_PATHS", env)       # 非敏感变量不受影响

    def test_scrub_empty(self):
        env = {"PATH": "/bin"}
        self.assertEqual(scrub_secrets(env), [])


class TestResultMapping(unittest.TestCase):
    """退出码→结果元组映射 + §3.2 mode 灰度语义"""

    def test_rc0_pass(self):
        r = _result(make_decl(), 0, 5)
        self.assertEqual((r[1], r[2], r[5]), ("通过", True, False))

    def test_rc1_strict_fail(self):
        r = _result(make_decl(mode="strict"), 1, 5)
        self.assertEqual((r[1], r[2], r[5]), ("不通过", True, False))

    def test_rc1_warn_downgrade(self):
        r = _result(make_decl(mode="warn"), 1, 5)
        self.assertEqual(r[2], True)
        self.assertTrue(r[5])                     # warning=True → 不拦截
        self.assertIn("warn", r[1])

    def test_rc2_rc3_broken_even_in_warn(self):
        """超时/跑不起来不因 warn 降级——没跑成≠无问题"""
        for rc in (2, 3):
            r = _result(make_decl(mode="warn"), rc, 5)
            self.assertFalse(r[2])
            self.assertFalse(r[5])

    def test_timeout_marker(self):
        r = _result(make_decl(), "TIMEOUT", 5)
        self.assertEqual(r[1], "超时被杀")
        self.assertFalse(r[2])

    def test_signal_crash(self):
        r = _result(make_decl(), -9, 5)
        self.assertIn("崩溃", r[1])
        self.assertFalse(r[2])


class TestRunDeclared(unittest.TestCase):
    """执行语义: cwd、CHANGED_PATHS 注入、secrets 隔离、超时上限钳制"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(self._td.name)
        (self.repo / ".gitcode" / "scripts").mkdir(parents=True)

    def tearDown(self):
        self._td.cleanup()

    def _script(self, name: str, body: str) -> Path:
        p = self.repo / ".gitcode" / "scripts" / name
        p.write_text(body, encoding="utf-8")
        return p

    def test_run_ok_receives_changed_paths(self):
        self._script("probe.py",
                     "import os, sys\n"
                     "paths = [a for a in sys.argv[1:]]\n"
                     "env_paths = [p for p in os.environ.get('CHANGED_PATHS','').split('\\n') if p]\n"
                     "assert paths == ['src/a.py'], paths\n"
                     "assert env_paths == ['src/a.py'], env_paths\n")
        decl = make_decl(repo_dir=self.repo, id="ok")
        rc, ms, note, raw_output, truncated = run_declared(
            decl, ["python3", ".gitcode/scripts/probe.py", "${CHANGED_PATHS}"],
            ["src/a.py"], timeout_cap=30)
        self.assertEqual(rc, 0)
        self.assertEqual(note, "")
        self.assertFalse(truncated)

    def test_secrets_not_passed_to_child(self):
        """父环境有 GITCODE_TOKEN 时，仓声明命令的执行环境中必须没有"""
        self._script("secret_probe.py",
                     "import os, sys\n"
                     "sys.exit(1 if 'GITCODE_TOKEN' in os.environ else 0)\n")
        decl = make_decl(repo_dir=self.repo, id="secret")
        with mock.patch.dict(os.environ, {"GITCODE_TOKEN": "top-secret"}):
            rc, _, _, _, _ = run_declared(decl, ["python3", ".gitcode/scripts/secret_probe.py"],
                                    ["src/a.py"], timeout_cap=30)
        self.assertEqual(rc, 0)

    def test_timeout_cap_clamped(self):
        """声明 timeout=30 但 cap=1 → 1s 超时被杀（声明可调小、不放宽上限）"""
        self._script("slow.py", "import time\ntime.sleep(30)\n")
        decl = make_decl(repo_dir=self.repo, id="slow", timeout=30)
        rc, ms, note, raw_output, truncated = run_declared(
            decl, ["python3", ".gitcode/scripts/slow.py"], ["src/a.py"], timeout_cap=1)
        self.assertEqual(rc, "TIMEOUT")
        self.assertIn("1s", note)
        self.assertLess(ms, 5000)

    def test_missing_script_launch_error(self):
        decl = make_decl(repo_dir=self.repo, id="ghost")
        rc, ms, note, raw_output, truncated = run_declared(
            decl, ["python3", ".gitcode/scripts/ghost.py"], ["src/a.py"], timeout_cap=10)
        self.assertEqual(rc, "LAUNCH")
        self.assertIn("不存在", note)

    def test_fail_note_carries_violation_detail(self):
        """失败/warn 时输出中的违规明细进入 note（→ PR 评论结果列），输出透出控制台"""
        self._script("bad.py",
                     "import sys\n"
                     "print('- gate_config: sdd-gate.yaml 严格解析失败: 重复键 [strategy]')\n"
                     "print('检查完成')\n"
                     "sys.exit(1)\n")
        decl = make_decl(repo_dir=self.repo, id="bad")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc, ms, note, raw_output, truncated = run_declared(
                decl, ["python3", ".gitcode/scripts/bad.py"], ["src/a.py"], timeout_cap=30)
        self.assertEqual(rc, 1)
        self.assertIn("重复键", note)             # 明细进 note → PR 评论结果列
        self.assertIn("重复键", buf.getvalue())    # 输出透出控制台（CI 日志可追溯）


class TestDispatchEndToEnd(unittest.TestCase):
    """端到端: 伪工作区探测→加载→过滤→执行→结果（含零声明仓静默跳过）"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.ws = Path(self._td.name)
        self._cwd = os.getcwd()

    def tearDown(self):
        os.chdir(self._cwd)
        self._td.cleanup()

    def _build_workspace(self):
        repo = self.ws / "demo-repo"
        (repo / ".gitcode" / "scripts").mkdir(parents=True)
        (repo / ".gitcode" / "ci").mkdir()
        (repo / ".gitcode" / "scripts" / "ok.py").write_text(
            "import sys\nprint('[ok]', sys.argv[1:])\n", encoding="utf-8")
        (repo / ".gitcode" / "scripts" / "fail.py").write_text(
            "import sys\nsys.exit(1)\n", encoding="utf-8")
        # 用 json 声明规避 PyYAML 依赖
        (repo / ".gitcode" / "ci" / "prcheck.json").write_text(json.dumps(
            {"version": 1, "checks": [
                {"id": "ok", "paths": ["src/**"],
                 "command": "python3 .gitcode/scripts/ok.py ${CHANGED_PATHS}",
                 "mode": "strict"},
                {"id": "observe", "paths": ["src/**"],
                 "command": "python3 .gitcode/scripts/fail.py",
                 "mode": "warn"},
                {"id": "skip-me", "paths": ["docs/**"],
                 "command": "python3 .gitcode/scripts/ok.py"},
            ]}), encoding="utf-8")
        (self.ws / "plain-repo").mkdir()          # 无声明仓
        (self.ws / "change_info.json").write_text(json.dumps(
            {"demo-repo": {"name": "demo-repo",
                           "changed_file_list": {"modified": ["src/a.py"]}},
             "plain-repo": {"name": "plain-repo",
                            "changed_file_list": {"modified": ["x.c"]}}}),
            encoding="utf-8")

    def test_dispatch_full_flow(self):
        self._build_workspace()
        os.chdir(self.ws)
        buf = io.StringIO()
        with redirect_stdout(buf):
            results = dispatch(timeout_cap=30)
        out = buf.getvalue()
        by_name = {r[0]: r for r in results}
        self.assertIn("demo-repo:ok", by_name)
        self.assertEqual(by_name["demo-repo:ok"][1], "通过")
        # warn 命中 → 仅告警
        self.assertEqual(by_name["demo-repo:observe"][5], True)
        self.assertIn("warn", by_name["demo-repo:observe"][1])
        # paths 未命中 → 有意跳过
        self.assertIsNone(by_name["demo-repo:skip-me"][2])
        # 无声明仓不产生结果、无报错
        self.assertFalse([r for r in results if r[0].startswith("plain-repo")])
        self.assertIn("发现仓声明: demo-repo", out)


class TestFailDetail(unittest.TestCase):
    """违规明细提取：note 超限部分由渲染端折叠为「详情」，这里负责带全"""

    def test_keeps_all_items_with_newlines(self):
        text = "校验开始\n- item1\n- item2\n- item3\n结束"
        self.assertEqual(_fail_detail(text), "- item1\n- item2\n- item3")

    def test_keeps_all_items_within_limit(self):
        # ≤20 条全保留
        items = [f"- 违规{i}" for i in range(20)]
        self.assertEqual(_fail_detail("\n".join(items)), "\n".join(items))

    def test_caps_item_count(self):
        # PR 评论折叠块只呈现前 20 条，其余指引 CI 日志（完整输出已全量透出）
        note = _fail_detail("\n".join(f"- 违规{i}" for i in range(200)))
        self.assertIn("…(其余 180 条，见 CI 日志)", note)
        self.assertLessEqual(len(note.splitlines()), 21)

    def test_caps_total_length(self):
        # 单条超长兜底（20 条内也可超 60000 字符）
        note = _fail_detail("\n".join(f"- 违规{'x' * 25000}{i}" for i in range(3)))
        self.assertIn("…(其余 ", note)
        self.assertLessEqual(len(note), 60200)

    def test_fallbacks(self):
        self.assertEqual(_fail_detail(""), "")
        self.assertEqual(_fail_detail("[FAIL] bad"), "[FAIL] bad")
        self.assertEqual(_fail_detail("随便一行"), "随便一行")


class TestClipOutput(unittest.TestCase):
    """输出裁剪: 截断标志在裁剪点产生，边界值不误标/不漏标"""

    def test_clip_boundaries(self):
        from common import RAW_OUTPUT_LIMIT
        # 未超限: 原样 + 未截断
        text, truncated = _clip_output("x" * (RAW_OUTPUT_LIMIT - 1))
        self.assertEqual((len(text), truncated), (RAW_OUTPUT_LIMIT - 1, False))
        # 恰好等于上限: 原样保留 + 未截断（旧实现从长度反推会把这里误标为截断）
        text, truncated = _clip_output("x" * RAW_OUTPUT_LIMIT)
        self.assertEqual((len(text), truncated), (RAW_OUTPUT_LIMIT, False))
        # 超限: 裁到上限 + 已截断
        text, truncated = _clip_output("x" * (RAW_OUTPUT_LIMIT + 1))
        self.assertEqual((len(text), truncated), (RAW_OUTPUT_LIMIT, True))

    def test_clip_empty(self):
        self.assertEqual(_clip_output(""), ("", False))


class TestEchoDeclaredOutput(unittest.TestCase):
    """CI 日志完整性：仓声明命令输出必须全量透出，不做任何截断"""

    def test_full_output_no_truncation(self):
        text = "\n".join(f"line{i}" for i in range(3000))
        buf = io.StringIO()
        with redirect_stdout(buf):
            _echo_declared_output(text)
        out = buf.getvalue().splitlines()
        self.assertEqual(len(out), 3000)
        self.assertNotIn("已截断", buf.getvalue())
        self.assertEqual(out[0].strip(), "line0")
        self.assertEqual(out[-1].strip(), "line2999")

    def test_empty_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            _echo_declared_output("")
        self.assertEqual(buf.getvalue(), "")

    def test_timeout_partial_output_echoed_to_console(self):
        """超时被杀前的已产出输出同样透出 CI 日志（run_declared 超时分支）"""
        import shutil
        from dispatcher import kill_group  # noqa: F401  引用确认可导入

        tmp = Path(tempfile.mkdtemp())
        try:
            repo = tmp / "repo"
            (repo / ".gitcode/scripts").mkdir(parents=True)
            (repo / ".gitcode/scripts/slow.py").write_text(
                "print('TIMEOUT-PARTIAL-OUTPUT', flush=True)\n"
                "import time; time.sleep(10)\n", encoding="utf-8")
            interp = "python" if os.name == "nt" else "python3"
            decl = CheckDecl(
                repo_key="repo", repo_dir=repo, source=".gitcode/ci/decl.json",
                id="slow", paths=[".gitcode/**"],
                command=f"{interp} .gitcode/scripts/slow.py",
                timeout=1, mode="warn")
            tokens, err = validate_command(decl.command, repo)
            self.assertFalse(err, err)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc, ms, note, raw_output, truncated = run_declared(
                    decl, tokens, [".gitcode/ci/decl.json"], 1)
            self.assertEqual(rc, "TIMEOUT")
            # 数据源: 被杀前的部分输出已留存（gate_stats 回传用）
            self.assertIn("TIMEOUT-PARTIAL-OUTPUT", raw_output)
            self.assertFalse(truncated)
            # CI 日志: 部分输出同样透出（超时排障依赖命令现场）
            self.assertIn("TIMEOUT-PARTIAL-OUTPUT", buf.getvalue())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
