#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_gate_stats.py — 门禁运行数据回传单元测试（stdlib unittest，零第三方依赖）

运行:
    python3 tests/test_gate_stats.py            # 精简输出
    python3 tests/test_gate_stats.py -v         # 逐用例输出

覆盖面:
    - conclusion 映射（incomplete > failed > passed_with_warnings > passed；PR 级同优先级）
    - 状态归一（入口结果行 _row_status / 落盘结果 _outcome_status，skipped/broken 优先）
    - error_kind 归类（timeout/crash/input_error/internal_error/标记与状态文字两路）
    - rc 归一（int 原样保留，TIMEOUT/LAUNCH/MISSING 标记 → null）
    - payload 顶层结构（schema_version/event/run_id/duration_ms/entry_exit_code/
      comment_post_failed/tool/ci/counts/inputs/config/prs；tool.name 固定枚举值）
    - ci 元信息（system 自动识别 jenkins/gitlab/github-actions/unknown + 环境变量覆盖）
    - inputs 元信息（pr_list_raw/pr_file_paths_raw/change_info_repos/workspace_root）
    - config 快照（timeout_default_s/timeout_overrides/三开关 + 附加字段）
    - PR 集合（pr_list 解析优先，结果文件兜底；pr_list 非法不炸）
    - 中央检查条目（有落盘结果用结果含 hit_details/hits/files_checked/checked_at；
      崩溃/超时合成 broken 条目带现场）
    - 仓声明检查条目（9 元组映射；violations 全量不截断；hits=违规条数；raw_output 64KB 裁剪）
    - PR↔仓声明映射（仓键末段 == PR 仓库名；无对应 PR 不进 prs[]）
    - comment 信息映射（已回传/失败/未回传）与 detail（评论原文/None）
    - 上传重试与失败分类（429/5xx 重试、4xx 立即失败、requests 缺失跳过；stub requests）
    - 回传开关（PRCHECK_STATS_UPLOAD=0 关闭）
    - 仓库白名单（缺省仅 design-docs 灰度试点；环境变量覆盖缺省；"*" 全放开；
      全名/裸名/通配符匹配；命中过滤 prs[]；全不命中或无法归因 → 跳过整次
      回传；白名单进 config 快照）
    - 非阻塞兜底（组装/序列化/上传异常全部消化在 report_gate_run 内，不上抛）
"""
import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gate_stats                                   # noqa: E402
from gate_stats import (                            # noqa: E402
    build_gate_run_payload, conclusion_of, upload_gate_run, _checks_conclusion,
    _error_kind, _outcome_status, _row_status, _rc_payload, _hit_payloads,
    _comment_payload, _detail_payload, _detect_ci_system, _change_info_repos,
    repo_whitelist, repo_allowed,
    RAW_OUTPUT_LIMIT,
)
from common import PRRef, CheckHit, PRCheckOutcome, EXIT_OK, EXIT_FAIL, EXIT_ERROR  # noqa: E402

PR1 = PRRef(url="https://gitcode.com/ns/repo/pull/1", owner="ns", repo="repo", pr_id="1")
PR2 = PRRef(url="https://gitcode.com/ns/other/pull/2", owner="ns", repo="other", pr_id="2")


# ---------------- 测试辅助 ----------------
def make_hit(**kw):
    base = dict(category="w3account", word="l00952412", matched_text="l00952412",
                line_text="account = l00952412", line_no=2947,
                filename=".gitcode/sdd-gate.yaml")
    base.update(kw)
    return CheckHit(**base)


def make_outcome(pr=PR1, rc=0, **kw):
    base = dict(pr=pr, rc=rc, hits=0, files=2, note="", status="✅ 通过",
                result="未发现账号信息", duration=0.5, checked_at="2026-12-15 10:00:00",
                hit_details=[], comment_worthy=True)
    base.update(kw)
    return PRCheckOutcome(**base)


def make_loaded(*outcomes):
    return {"account_info_check.py": {
        "script": "account_info_check.py", "check_name": "账号信息检查",
        "hit_kind": "account", "outcomes": list(outcomes)}}


def make_dispatch_row(name="demo:gate-config", status="通过", executed=True, ms=100,
                      note="", warning=False, rc=0, violations=None, raw_output="",
                      mode="warn", source=".gitcode/ci/prcheck.yaml",
                      raw_output_truncated=False):
    return (name, status, executed, ms, note, warning, rc,
            list(violations or []), raw_output, mode, source, raw_output_truncated)


def make_script_runs(rc=0, ms=120, note="", output=""):
    return {"account_info_check.py": {"rc": rc, "ms": ms, "note": note, "output": output}}


COUNTS_OK = {"total": 1, "executed": 1, "passed": 1, "warned": 0,
             "failed": 0, "broken": 0, "skipped": 0}


def build(**kw):
    """build_gate_run_payload 的便捷封装（缺省一个通过的单 PR 场景）

    :param pr_list: 注入的 pr_list 环境变量（缺省 PR1 链接；None=移除该变量走结果文件兜底）
    :param wl: 注入的上传白名单（缺省 "*" = 不限制，保持用例聚焦 payload 本身；
               None=不动环境变量，由外层用例自行 patch.dict 控制；
               其他值=按该值注入，用于白名单过滤用例）
    """
    pr_list = kw.pop("pr_list", PR1.url)
    wl = kw.pop("wl", "*")
    args = dict(
        entries=[("account_info_check.py", "账号信息检查")],
        script_runs=make_script_runs(),
        loaded=make_loaded(make_outcome()),
        dispatcher_results=[],
        comment_map={},
        gate_rc=0,
        counts=COUNTS_OK,
        started_at=1736812800.0,           # 2025-01-14 08:00:00 UTC（本地时区渲染）
        duration_ms=1928,
        check_timeout=300,
        check_timeouts={},
        comment_post_failed=False,
    )
    args.update(kw)
    with ExitStack() as stack:
        env_updates = {}
        if pr_list is not None:
            env_updates["pr_list"] = pr_list
        if wl is not None:
            env_updates[gate_stats.GATE_STATS_REPOS_ENV] = wl
        stack.enter_context(mock.patch.dict(os.environ, env_updates, clear=False))
        if pr_list is None:
            # 移除 pr_list（patch.dict 退出时按快照恢复，Pop 不影响外部环境）
            os.environ.pop("pr_list", None)
        return build_gate_run_payload(**args)


class TestConclusion(unittest.TestCase):
    """门禁退出码 → 结论（优先级 incomplete > failed > passed_with_warnings > passed）"""

    def test_priority_order(self):
        self.assertEqual(conclusion_of(2, 0), "incomplete")
        self.assertEqual(conclusion_of(1, 0), "failed")
        self.assertEqual(conclusion_of(0, 2), "passed_with_warnings")
        self.assertEqual(conclusion_of(0, 0), "passed")

    def test_incomplete_beats_failed_warning(self):
        self.assertEqual(conclusion_of(2, 3), "incomplete")
        self.assertEqual(conclusion_of(1, 3), "failed")


class TestStatusMapping(unittest.TestCase):
    """入口结果行/落盘结果 → 语义状态"""

    def test_row_status_buckets(self):
        self.assertEqual(_row_status("通过", True, False), "passed")
        self.assertEqual(_row_status("不通过(warn仅告警)", True, True), "warned")
        self.assertEqual(_row_status("不通过", True, False), "failed")
        self.assertEqual(_row_status("超时被杀", False, False), "broken")
        self.assertEqual(_row_status("跳过(paths未命中)", None, False), "skipped")

    def test_row_status_broken_over_warning(self):
        """broken 优先于 warning（没跑成≠告警）"""
        self.assertEqual(_row_status("跑不起来", False, True), "broken")

    def test_outcome_status_emoji_first(self):
        self.assertEqual(_outcome_status(make_outcome(status="✅ 通过", rc=0)), "passed")
        # ➖ 跳过且 rc=0 → passed（口径对齐入口汇总，跳过原因在 result/note）
        self.assertEqual(_outcome_status(make_outcome(status="➖ 跳过", rc=0)), "passed")
        self.assertEqual(_outcome_status(make_outcome(status="❌ 不通过", rc=1)), "failed")
        self.assertEqual(_outcome_status(make_outcome(status="⚠️ 告警", rc=4)), "warned")
        self.assertEqual(_outcome_status(make_outcome(status="🚫 执行出错", rc=2)), "broken")

    def test_outcome_status_rc_fallback(self):
        """状态文字缺失时按 rc 兜底（跳过文字优先级最高，rc=0 也算跳过）"""
        self.assertEqual(_outcome_status(make_outcome(status="", rc=3)), "broken")
        self.assertEqual(_outcome_status(make_outcome(status="", rc=0)), "passed")
        self.assertEqual(_outcome_status(make_outcome(status="➖ 跳过", rc=0)), "passed")


class TestErrorKind(unittest.TestCase):
    """退出码/标记 → 错误归类（broken 条目的机器可读原因）"""

    def test_markers(self):
        self.assertEqual(_error_kind("TIMEOUT"), "timeout")
        self.assertEqual(_error_kind("LAUNCH"), "launch_error")
        self.assertEqual(_error_kind("MISSING"), "missing_script")

    def test_int_codes(self):
        self.assertEqual(_error_kind(2), "input_error")
        self.assertEqual(_error_kind(3), "internal_error")
        self.assertEqual(_error_kind(-9), "crash")
        self.assertIsNone(_error_kind(0))
        self.assertIsNone(_error_kind(1))

    def test_status_text_fallback(self):
        self.assertEqual(_error_kind(None, "超时被杀"), "timeout")
        self.assertEqual(_error_kind(None, "命令被白名单拒绝"), "command_rejected")
        self.assertEqual(_error_kind(None, "声明文件解析失败"), "invalid_declaration")
        self.assertIsNone(_error_kind(None, "通过"))

    def test_rc_payload_normalization(self):
        self.assertEqual(_rc_payload(1), 1)
        self.assertEqual(_rc_payload(-9), -9)      # 被信号杀死原样保留
        self.assertIsNone(_rc_payload("TIMEOUT"))
        self.assertIsNone(_rc_payload(None))


class TestPayloadStructure(unittest.TestCase):
    """payload 顶层结构与关键字段（必填字段对齐服务端 jsonschema 校验）"""

    def test_top_level_fields(self):
        p = build()
        self.assertEqual(p["schema_version"], "1.0")
        self.assertEqual(p["event"], "gate_run")
        self.assertTrue(p["run_id"])
        self.assertEqual(p["duration_ms"], 1928)
        self.assertEqual(p["entry_exit_code"], 0)
        self.assertFalse(p["comment_post_failed"])
        self.assertEqual(p["tool"]["name"], "oh-cicd-prcheck")     # 服务端枚举校验值
        self.assertIn("repo", p["tool"])
        self.assertIn("commit", p["tool"])
        for key in ("system", "job", "build_number", "node", "trigger", "build_url"):
            self.assertIn(key, p["ci"])
        self.assertEqual(p["conclusion"], "passed")
        self.assertEqual(p["counts"], COUNTS_OK)
        for key in ("pr_list_raw", "pr_file_paths_raw", "change_info_repos", "workspace_root"):
            self.assertIn(key, p["inputs"])
        for key in ("timeout_default_s", "timeout_overrides", "pr_comment_enabled",
                    "w3_check_enabled", "w3_bare_digits_enabled"):
            self.assertIn(key, p["config"])

    def test_conclusion_from_gate_rc(self):
        self.assertEqual(build(gate_rc=2, counts={**COUNTS_OK, "broken": 1})["conclusion"],
                         "incomplete")
        self.assertEqual(build(gate_rc=1, counts={**COUNTS_OK, "failed": 1})["conclusion"],
                         "failed")
        self.assertEqual(build(gate_rc=0, counts={**COUNTS_OK, "warned": 2})["conclusion"],
                         "passed_with_warnings")

    def test_entry_exit_code_and_comment_flag(self):
        p = build(gate_rc=2, comment_post_failed=True)
        self.assertEqual(p["entry_exit_code"], 2)
        self.assertTrue(p["comment_post_failed"])

    def test_pr_list_raw_captured(self):
        p = build(pr_list=PR1.url)
        self.assertEqual(p["inputs"]["pr_list_raw"], PR1.url)

    def test_change_info_repos_from_pr_file_paths(self):
        env = {"PR_FILE_PATHS": '{"design-docs": ["a.md"], "src": ["b.py"]}'}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(_change_info_repos(), ["design-docs", "src"])

    def test_workspace_root_env_override(self):
        with mock.patch.dict(os.environ, {"PRCHECK_WORKSPACE_ROOT": "/ws"}):
            p = build()
        self.assertEqual(p["inputs"]["workspace_root"], "/ws")

    def test_pr_conclusion_derived_from_checks(self):
        self.assertEqual(_checks_conclusion([{"status": "passed"}]), "passed")
        self.assertEqual(_checks_conclusion([{"status": "warned"}]), "passed_with_warnings")
        self.assertEqual(_checks_conclusion([{"status": "passed"}, {"status": "failed"}]), "failed")
        self.assertEqual(_checks_conclusion([{"status": "failed"}, {"status": "broken"}]), "incomplete")
        # 全跳过（如非开放 PR）→ passed
        self.assertEqual(_checks_conclusion([{"status": "skipped"}]), "passed")


class TestCiInfo(unittest.TestCase):
    """ci 元信息: system 自动识别 + 环境变量覆盖"""

    def test_detect_jenkins(self):
        with mock.patch.dict(os.environ, {"JENKINS_HOME": "/var/jenkins"}, clear=False):
            os.environ.pop("JENKINS_URL", None)
            os.environ.pop("JOB_NAME", None)
            self.assertEqual(_detect_ci_system(), "jenkins")

    def test_detect_gitlab(self):
        with mock.patch.dict(os.environ, {"GITLAB_CI": "1"}, clear=False):
            self.assertEqual(_detect_ci_system(), "gitlab")

    def test_detect_unknown(self):
        env = {k: "" for k in ("JENKINS_HOME", "JENKINS_URL", "JOB_NAME",
                               "GITLAB_CI", "GITHUB_ACTIONS")}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("JENKINS_HOME", None)
            self.assertEqual(_detect_ci_system(), "unknown")

    def test_env_override_wins(self):
        with mock.patch.dict(os.environ, {"PRCHECK_CI_SYSTEM": "my-ci"}, clear=False):
            self.assertEqual(_detect_ci_system(), "my-ci")

    def test_ci_fields_from_jenkins_env(self):
        env = {"BUILD_URL": "http://ci/job/oh-gate/42/", "JOB_NAME": "oh-gate",
               "BUILD_NUMBER": "42", "NODE_NAME": "node1"}
        with mock.patch.dict(os.environ, env, clear=False):
            p = build()
        self.assertEqual(p["ci"]["system"], "jenkins")
        self.assertEqual(p["ci"]["job"], "oh-gate")
        self.assertEqual(p["ci"]["build_number"], "42")
        self.assertEqual(p["ci"]["node"], "node1")
        self.assertEqual(p["ci"]["build_url"], "http://ci/job/oh-gate/42/")
        self.assertEqual(p["ci"]["trigger"], "ci")


class TestPrCollection(unittest.TestCase):
    """PR 集合: pr_list 解析优先（权威顺序），结果文件兜底"""

    def test_pr_list_order(self):
        raw = f"{PR1.url},{PR2.url}"
        p = build(pr_list=raw, loaded=make_loaded(make_outcome(PR1), make_outcome(PR2)))
        self.assertEqual([e["pr"]["pr_id"] for e in p["prs"]], ["1", "2"])

    def test_result_file_fallback_when_no_pr_list(self):
        p = build(pr_list=None, loaded=make_loaded(make_outcome(PR2)))
        self.assertEqual(len(p["prs"]), 1)
        self.assertEqual(p["prs"][0]["pr"]["repo"], "other")

    def test_invalid_pr_list_does_not_crash(self):
        p = build(pr_list="not-a-valid-link")
        self.assertEqual(len(p["prs"]), 1)          # 回退结果文件中的 PR
        self.assertEqual(p["inputs"]["pr_list_raw"], "not-a-valid-link")

    def test_pr_fields(self):
        p = build()
        pr = p["prs"][0]["pr"]
        self.assertEqual(pr, {"url": PR1.url, "owner": "ns", "repo": "repo", "pr_id": "1"})


class TestCentralCheckEntry(unittest.TestCase):
    """中央检查条目: 落盘结果（含 hit_details/hits/files_checked/checked_at）/ 崩溃合成 broken"""

    def test_outcome_entry(self):
        hit = make_hit()
        outcome = make_outcome(rc=1, hits=1, files=3, status="❌ 不通过",
                               result="检测到账号信息 1 处，请整改后重新提交",
                               checked_at="2026-12-15 10:00:00",
                               hit_details=[hit])
        p = build(loaded=make_loaded(outcome), counts={**COUNTS_OK, "failed": 1}, gate_rc=1)
        check = p["prs"][0]["checks"][0]
        self.assertEqual(check["check_type"], "central")
        self.assertEqual(check["status"], "failed")
        self.assertTrue(check["executed"])
        self.assertFalse(check["warning"])
        self.assertEqual(check["rc"], 1)
        # 中央检查分列: check_name（检查名）/ script（文件名）/ hit_kind
        self.assertEqual(check["check_name"], "账号信息检查")
        self.assertEqual(check["script"], "account_info_check.py")
        self.assertEqual(check["hit_kind"], "account")
        self.assertEqual(check["hits"], 1)
        self.assertEqual(check["files_checked"], 3)
        self.assertEqual(check["checked_at"], "2026-12-15 10:00:00")
        self.assertEqual(check["hit_details"], [{
            "rule": "wordstool-w3account", "category": "w3account",
            "word": "l00952412", "matched_text": "l00952412",
            "line_text": "account = l00952412", "line_no": 2947,
            "filename": ".gitcode/sdd-gate.yaml",
        }])
        self.assertEqual(check["violations"], [])
        self.assertEqual(check["duration_ms"], 500)
        # PR 级结论随检查失败
        self.assertEqual(p["prs"][0]["conclusion"], "failed")

    def test_warn_outcome(self):
        outcome = make_outcome(rc=4, status="⚠️ 告警")
        p = build(loaded=make_loaded(outcome), counts={**COUNTS_OK, "warned": 1})
        check = p["prs"][0]["checks"][0]
        self.assertEqual(check["status"], "warned")
        self.assertTrue(check["warning"])
        self.assertEqual(p["prs"][0]["conclusion"], "passed_with_warnings")

    def test_non_open_pr_skip_counts_as_passed(self):
        """口径对齐入口汇总: 非开放 PR 的「➖ 跳过」（rc=0）按 passed 计，
        跳过原因保留在 result/note——保证 prs 明细与 counts 同口径不出 3跳1通"""
        outcome = make_outcome(status="➖ 跳过", note="状态 merged 非开放，跳过检查",
                               result="PR 状态 merged（非开放），跳过账号检查",
                               duration=1.1, comment_worthy=False)
        p = build(loaded=make_loaded(outcome))
        check = p["prs"][0]["checks"][0]
        self.assertEqual(check["status"], "passed")
        self.assertTrue(check["executed"])
        self.assertIn("非开放", check["result"])        # 跳过原因仍在文本里
        self.assertIn("非开放", check["note"])
        # 未拉取 diff 的跳过: 命中/文件数无意义 → null（前端不展示），耗时真实记录
        self.assertIsNone(check["hits"])
        self.assertIsNone(check["files_checked"])
        self.assertEqual(check["duration_ms"], 1100)
        # PR 级结论与入口口径一致
        self.assertEqual(p["prs"][0]["conclusion"], "passed")

    def test_checked_at_fallback(self):
        """落盘结果缺 checked_at 时兜底 payload 组装时间（不空串）"""
        outcome = make_outcome(status="", checked_at="")
        p = build(loaded=make_loaded(outcome))
        self.assertTrue(p["prs"][0]["checks"][0]["checked_at"])

    def test_crashed_script_synthesized_broken(self):
        """脚本超时未落盘 → 合成 broken 条目（带入口捕获的崩溃现场）"""
        p = build(loaded={}, script_runs=make_script_runs(
            rc="TIMEOUT", ms=300000, note="超过 300s 被杀", output="卡死前的输出"),
            counts={**COUNTS_OK, "broken": 1}, gate_rc=2)
        check = p["prs"][0]["checks"][0]
        self.assertEqual(check["status"], "broken")
        self.assertFalse(check["executed"])
        self.assertIsNone(check["rc"])
        self.assertEqual(check["error_kind"], "timeout")
        self.assertEqual(check["raw_output"], "卡死前的输出")
        self.assertIn("未产出检查报告", check["result"])
        self.assertEqual(p["prs"][0]["conclusion"], "incomplete")

    def test_missing_script_error_kind(self):
        p = build(loaded={}, script_runs=make_script_runs(rc="MISSING"))
        self.assertEqual(p["prs"][0]["checks"][0]["error_kind"], "missing_script")

    def test_raw_output_clipped(self):
        huge = "x" * (RAW_OUTPUT_LIMIT + 1024)
        p = build(loaded={}, script_runs=make_script_runs(rc="TIMEOUT", output=huge))
        self.assertEqual(len(p["prs"][0]["checks"][0]["raw_output"]), RAW_OUTPUT_LIMIT)


class TestDeclaredCheckEntry(unittest.TestCase):
    """仓声明检查条目: 12 元组映射 + PR 归属"""

    def test_declared_entry_not_mapped_to_pr(self):
        """仓键 demo 与 PR repo=repo 不匹配 → 不进 prs[]（与评论回传同一约定）"""
        row = make_dispatch_row(name="demo:gate-config", status="不通过(warn仅告警)",
                                executed=True, ms=1500, warning=True, rc=1,
                                violations=["- v1"], raw_output="- v1")
        p = build(dispatcher_results=[row], counts={**COUNTS_OK, "warned": 1})
        checks = p["prs"][0]["checks"]
        self.assertEqual(len(checks), 1)            # 只有中央检查
        self.assertEqual(checks[0]["check_type"], "central")

    def test_declared_entry_mapped_to_pr(self):
        violations = [f"- 违规{i}" for i in range(30)]
        row = make_dispatch_row(name="repo:gate-config", status="不通过(warn仅告警)",
                                 executed=True, ms=1500, warning=True, rc=1, mode="warn",
                                 note="- 违规0",
                                 source=".gitcode/ci/prcheck.yaml",
                                 violations=violations, raw_output="\n".join(violations))
        p = build(dispatcher_results=[row], counts={**COUNTS_OK, "warned": 1})
        checks = p["prs"][0]["checks"]
        self.assertEqual(len(checks), 2)
        declared = checks[1]
        self.assertEqual(declared["check_type"], "repo_declared")
        self.assertEqual(declared["check_name"], "repo:gate-config")
        # 分列元数据（前端展示用）
        self.assertEqual(declared["repo_key"], "repo")
        self.assertEqual(declared["check_id"], "gate-config")
        self.assertEqual(declared["mode"], "warn")
        self.assertEqual(declared["decl_source"], ".gitcode/ci/prcheck.yaml")
        self.assertEqual(declared["status"], "warned")
        self.assertTrue(declared["warning"])
        self.assertEqual(declared["rc"], 1)
        # hits/files_checked 为 null（前端不展示），违规计数走 violations_total
        self.assertIsNone(declared["hits"])
        self.assertIsNone(declared["files_checked"])
        # ★违规全量不截断 20 条
        self.assertEqual(len(declared["violations"]), 30)
        self.assertEqual(declared["violations_total"], 30)
        self.assertFalse(declared["raw_output_truncated"])
        self.assertEqual(declared["result"], "- 违规0")     # result=note（违规摘要）
        self.assertEqual(len(declared["raw_output"]), len("\n".join(violations)))

    def test_declared_multi_level_repo_key_in_entry(self):
        """仓键多级路径在条目里原样保留（repo_key 不截断）"""
        pr9 = PRRef(url="https://gitcode.com/ns/appspawn/pull/9",
                    owner="ns", repo="appspawn", pr_id="9")
        row = make_dispatch_row(name="base/startup/appspawn:lint", status="通过")
        p = build(pr_list=pr9.url, dispatcher_results=[row],
                  loaded=make_loaded(make_outcome(pr9)))
        declared = next(c for c in p["prs"][0]["checks"]
                        if c["check_type"] == "repo_declared")
        self.assertEqual(declared["repo_key"], "base/startup/appspawn")
        self.assertEqual(declared["check_id"], "lint")

    def test_declared_broken_and_skipped(self):
        broken_row = make_dispatch_row(name="repo:slow", status="超时被杀", executed=False,
                                       rc="TIMEOUT", raw_output="部分输出")
        skip_row = make_dispatch_row(name="repo:docs", status="跳过(paths未命中)",
                                     executed=None, mode="strict",
                                     source=".gitcode/ci/docs.yaml")
        p = build(dispatcher_results=[broken_row, skip_row])
        checks = {c["check_name"]: c for c in p["prs"][0]["checks"]}
        self.assertEqual(checks["repo:slow"]["status"], "broken")
        self.assertFalse(checks["repo:slow"]["executed"])
        self.assertIsNone(checks["repo:slow"]["rc"])
        self.assertEqual(checks["repo:slow"]["error_kind"], "timeout")
        # 跳过的仓声明检查: skipped + executed=null + result 用状态文字
        self.assertEqual(checks["repo:docs"]["status"], "skipped")
        self.assertIsNone(checks["repo:docs"]["executed"])
        self.assertEqual(checks["repo:docs"]["result"], "跳过(paths未命中)")
        self.assertEqual(checks["repo:docs"]["mode"], "strict")
        # 通过的检查不带 error_kind
        self.assertIsNone(checks["repo:docs"].get("error_kind"))

    def test_multi_level_repo_key_mapping(self):
        """仓键多级路径（base/startup/appspawn）取末段映射 PR 仓库"""
        pr9 = PRRef(url="https://gitcode.com/ns/appspawn/pull/9",
                    owner="ns", repo="appspawn", pr_id="9")
        row = make_dispatch_row(name="base/startup/appspawn:lint", status="通过")
        p = build(pr_list=pr9.url, dispatcher_results=[row],
                  loaded=make_loaded(make_outcome(pr9)))
        declared = [c for c in p["prs"][0]["checks"] if c["check_type"] == "repo_declared"]
        self.assertEqual(len(declared), 1)

    def test_raw_output_truncated_flag_from_clip_point(self):
        """截断标志取裁剪点真值，不从长度反推——恰好 64KB 未截断不再误标"""
        from common import RAW_OUTPUT_LIMIT
        checks = {}
        for label, n, truncated in (("exact", RAW_OUTPUT_LIMIT, False),
                                     ("truncated", RAW_OUTPUT_LIMIT + 1, True)):
            row = make_dispatch_row(name=f"repo:{label}",
                                    raw_output="x" * n,
                                    raw_output_truncated=truncated)
            p = build(dispatcher_results=[row],
                      counts={**COUNTS_OK, "total": 1})
            checks[label] = next(c for c in p["prs"][0]["checks"]
                                 if c["check_type"] == "repo_declared")
        # 恰好等于上限: 数据完整（未裁剪）且标志为未截断
        self.assertEqual(len(checks["exact"]["raw_output"]), RAW_OUTPUT_LIMIT)
        self.assertFalse(checks["exact"]["raw_output_truncated"])
        # 真实截断: 裁到上限且标志为已截断
        self.assertTrue(checks["truncated"]["raw_output_truncated"])


class TestCommentPayload(unittest.TestCase):
    """PR 评论回传信息映射与 detail（评论原文）"""

    def test_posted(self):
        p = build(comment_map={PR1.url: {"posted": True, "note_id": "12345",
                                         "error": "", "body": "## 报告"}})
        self.assertEqual(p["prs"][0]["comment"],
                         {"posted": True, "note_id": "12345", "error": ""})
        # detail 携带已回传评论原文（服务端自由结构）
        self.assertEqual(p["prs"][0]["detail"], {"comment_body": "## 报告"})

    def test_failed(self):
        p = build(comment_map={PR1.url: {"posted": False, "note_id": "",
                                         "error": "403 无权限", "body": "## 报告"}})
        self.assertEqual(p["prs"][0]["comment"]["posted"], False)
        self.assertEqual(p["prs"][0]["comment"]["error"], "403 无权限")
        # 回传失败的评论不进 detail
        self.assertIsNone(p["prs"][0]["detail"])

    def test_not_attempted(self):
        p = build(comment_map={})
        self.assertEqual(p["prs"][0]["comment"], {"posted": False, "note_id": "", "error": ""})
        self.assertIsNone(p["prs"][0]["detail"])

    def test_detail_body_clipped(self):
        huge = "y" * (RAW_OUTPUT_LIMIT + 500)
        p = build(comment_map={PR1.url: {"posted": True, "note_id": "1",
                                         "error": "", "body": huge}})
        self.assertEqual(len(p["prs"][0]["detail"]["comment_body"]), RAW_OUTPUT_LIMIT)


class TestUpload(unittest.TestCase):
    """上传: 重试/失败分类/依赖缺失（stub requests，不发真实网络）"""

    def _stub_requests(self, responses):
        """注入伪造 requests 模块: responses 为每次 post 的返回（异常对象或 Resp）"""
        calls = []

        class _FakeRequests:
            @staticmethod
            def post(url, data=None, headers=None, timeout=None):
                calls.append((url, data, headers, timeout))
                item = responses[len(calls) - 1]
                if isinstance(item, Exception):
                    raise item
                return item

        fake = SimpleNamespace(post=_FakeRequests.post)
        return fake, calls

    class _Resp:
        def __init__(self, status_code, text=""):
            self.status_code = status_code
            self.text = text

    def test_success_no_retry(self):
        fake, calls = self._stub_requests([self._Resp(200, '{"ok":1}')])
        with mock.patch.dict(sys.modules, {"requests": fake}), \
                mock.patch("time.sleep") as sleep:
            ok, detail = upload_gate_run({"a": 1}, url="http://x", token="t")
        self.assertTrue(ok)
        self.assertIn("HTTP 200", detail)

    def test_single_param_override_not_dropped(self):
        """只传 url 或只传 token 之一时，传入值必须生效（独立回退，不静默打生产端点）"""
        from gate_stats import DEFAULT_GATE_STATS_URL
        # 场景1: 只传 url —— 请求必须打到传入 url（而非默认生产地址）
        fake, calls = self._stub_requests([self._Resp(200, '{"ok":1}')])
        with mock.patch.dict(sys.modules, {"requests": fake}):
            ok, _ = upload_gate_run({"a": 1}, url="http://staging-mock/x")
        self.assertTrue(ok)
        self.assertEqual(calls[0][0], "http://staging-mock/x")
        self.assertNotEqual(calls[0][0], DEFAULT_GATE_STATS_URL)
        # 场景2: 只传 token —— 请求地址走默认，鉴权用传入 token（而非内置值）
        fake, calls = self._stub_requests([self._Resp(200, '{"ok":1}')])
        with mock.patch.dict(sys.modules, {"requests": fake}), \
                mock.patch.dict(os.environ, {"PRCHECK_STATS_URL": "",
                                             "PRCHECK_STATS_TOKEN": ""}):
            ok, _ = upload_gate_run({"a": 1}, token="my-local-token")
        self.assertTrue(ok)
        self.assertEqual(calls[0][0], DEFAULT_GATE_STATS_URL)
        self.assertEqual(calls[0][2]["Authorization"], "Bearer my-local-token")
        self.assertEqual(len(calls), 1)

    def test_retry_on_500_then_success(self):
        fake, calls = self._stub_requests([self._Resp(500, "boom"), self._Resp(200, "")])
        with mock.patch.dict(sys.modules, {"requests": fake}), \
                mock.patch("time.sleep") as sleep:
            ok, detail = upload_gate_run({"a": 1}, url="http://x", token="t")
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        sleep.assert_called_once()

    def test_4xx_no_retry(self):
        fake, calls = self._stub_requests([self._Resp(401, "unauthorized")])
        with mock.patch.dict(sys.modules, {"requests": fake}), \
                mock.patch("time.sleep") as sleep:
            ok, detail = upload_gate_run({"a": 1}, url="http://x", token="t")
        self.assertFalse(ok)
        self.assertIn("HTTP 401", detail)
        self.assertEqual(len(calls), 1)
        sleep.assert_not_called()

    def test_retry_exhausted_on_network_error(self):
        fake, calls = self._stub_requests([RuntimeError("conn") for _ in range(5)])
        with mock.patch.dict(sys.modules, {"requests": fake}), \
                mock.patch("time.sleep") as sleep:
            ok, detail = upload_gate_run({"a": 1}, url="http://x", token="t")
        self.assertFalse(ok)
        self.assertIn("conn", detail)
        self.assertEqual(len(calls), gate_stats.UPLOAD_ATTEMPTS)

    def test_requests_missing(self):
        """sys.modules 里 requests 置 None → import 直接 ImportError（依赖缺失分支）"""
        with mock.patch.dict(sys.modules, {"requests": None}):
            ok, detail = upload_gate_run({}, url="http://x", token="t")
        self.assertFalse(ok)
        self.assertIn("requests", detail)

    def test_auth_and_content_type_headers(self):
        fake, calls = self._stub_requests([self._Resp(200, "")])
        with mock.patch.dict(sys.modules, {"requests": fake}):
            upload_gate_run({"a": 1}, url="http://x", token="secret-token")
        _url, _data, headers, _timeout = calls[0]
        self.assertEqual(headers["Authorization"], "Bearer secret-token")
        self.assertEqual(headers["Content-Type"], "application/json")


class TestRepoWhitelist(unittest.TestCase):
    """上传仓库白名单: 缺省全部上传（*）；环境变量可覆盖收紧；命中过滤 + 全不命中跳过"""

    def test_default_whitelist_is_star(self):
        """环境变量未设置 → 内置缺省 "*" 全部上传"""
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PRCHECK_STATS_REPO_WHITELIST", None)
            self.assertEqual(repo_whitelist(), ["*"])
            # ns/repo 缺省不被过滤，prs 正常进入 payload
            p = build(wl=None)
        self.assertEqual(len(p["prs"]), 1)
        self.assertEqual(p["config"]["stats_repo_whitelist"], ["*"])

    def test_default_whitelist_keeps_design_docs_pr(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PRCHECK_STATS_REPO_WHITELIST", None)
            dd = PRRef(url="https://gitcode.com/OpenHarmonyAI/design-docs/pull/7",
                       owner="OpenHarmonyAI", repo="design-docs", pr_id="7")
            p = build(wl=None, pr_list=dd.url, loaded=make_loaded(make_outcome(dd)))
        self.assertEqual([e["pr"]["repo"] for e in p["prs"]], ["design-docs"])

    def test_star_means_unrestricted(self):
        """置 "*" → 全部上传（放开限制的显式写法）"""
        p = build(wl="*")          # ns/repo 也上传
        self.assertEqual(len(p["prs"]), 1)

    def test_env_overrides_default(self):
        with mock.patch.dict(os.environ, {"PRCHECK_STATS_REPO_WHITELIST": "ns/repo"}):
            self.assertEqual(repo_whitelist(), ["ns/repo"])
            p = build(wl=None)     # ns/repo 命中环境变量白名单
        self.assertEqual(len(p["prs"]), 1)

    def test_repo_allowed_matching_forms(self):
        # owner/repo 全名（含多级命名空间）/ 裸仓库名 / 通配符三种写法
        self.assertTrue(repo_allowed("ns", "repo", ["ns/repo"]))
        self.assertTrue(repo_allowed("ns", "repo", ["repo"]))
        self.assertTrue(repo_allowed("ns", "repo", ["ns/*"]))
        self.assertTrue(repo_allowed("org/sub", "repo", ["org/sub/repo"]))
        self.assertTrue(repo_allowed("ns", "repo", ["other", "ns/repo"]))
        self.assertFalse(repo_allowed("ns", "repo", ["ns/other"]))
        self.assertFalse(repo_allowed("ns", "repo", ["*other"]))
        self.assertFalse(repo_allowed("ns", "repo", []))   # 空 = 不限制，由上层短路

    def test_full_name_match_filters_prs(self):
        with mock.patch.dict(os.environ,
                             {"PRCHECK_STATS_REPO_WHITELIST": "ns/other"}):
            p = build(wl=None, pr_list=f"{PR1.url},{PR2.url}",
                      loaded=make_loaded(make_outcome(PR1), make_outcome(PR2)))
        self.assertEqual([e["pr"]["repo"] for e in p["prs"]], ["other"])
        # 白名单进 config 快照
        self.assertEqual(p["config"]["stats_repo_whitelist"], ["ns/other"])

    def test_bare_repo_name_and_wildcard(self):
        with mock.patch.dict(os.environ, {"PRCHECK_STATS_REPO_WHITELIST": "repo"}):
            p = build(wl=None)             # PR1 的仓库名就是 repo → 命中
        self.assertEqual(len(p["prs"]), 1)
        with mock.patch.dict(os.environ, {"PRCHECK_STATS_REPO_WHITELIST": "ns/*"}):
            p = build(wl=None, pr_list=PR2.url, loaded=make_loaded(make_outcome(PR2)))
        self.assertEqual([e["pr"]["repo"] for e in p["prs"]], ["other"])

    def test_no_match_skips_whole_upload(self):
        """白名单已设置且无一命中 → report_gate_run 跳过整次回传（有意跳过，返回 True）"""
        from gate_stats import report_gate_run
        with mock.patch.dict(os.environ,
                             {"PRCHECK_STATS_REPO_WHITELIST": "someone/else"}):
            with mock.patch.object(gate_stats, "upload_gate_run") as up:
                ok = report_gate_run([("a.py", "")], {}, make_loaded(make_outcome()),
                                      [], {}, 0, COUNTS_OK, 1736812800.0, 100, 300)
        self.assertTrue(ok)
        up.assert_not_called()

    def test_default_whitelist_uploads_other_repos_end_to_end(self):
        """缺省白名单（*）下其他仓的运行 → 正常回传"""
        from gate_stats import report_gate_run
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PRCHECK_STATS_REPO_WHITELIST", None)
            with mock.patch.object(gate_stats, "upload_gate_run",
                                   return_value=(True, "201 Created")) as up:
                ok = report_gate_run([("a.py", "")], {}, make_loaded(make_outcome()),
                                      [], {}, 0, COUNTS_OK, 1736812800.0, 100, 300)
        self.assertTrue(ok)                        # ns/repo 缺省也上传
        up.assert_called_once()

    def test_no_pr_at_all_skips_when_whitelist_set(self):
        """白名单已设置但运行无法归因到任何 PR（如 pr_list 非法）→ 跳过（宁漏勿泄）"""
        from gate_stats import report_gate_run
        with mock.patch.dict(os.environ,
                             {"PRCHECK_STATS_REPO_WHITELIST": "ns/repo",
                              "pr_list": "not-a-valid-link"}):
            with mock.patch.object(gate_stats, "upload_gate_run") as up:
                ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 2, COUNTS_OK,
                                     1736812800.0, 100, 300)
        self.assertTrue(ok)
        up.assert_not_called()


class TestReportGateRun(unittest.TestCase):
    """report_gate_run 编排: 开关/非阻塞"""

    def test_disabled_switch(self):
        with mock.patch.dict(os.environ, {gate_stats.GATE_STATS_ENABLED_ENV: "0"}):
            from gate_stats import report_gate_run
            with mock.patch.object(gate_stats, "upload_gate_run") as up:
                ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 0,
                                     COUNTS_OK, 1736812800.0, 100, 300)
        self.assertTrue(ok)
        up.assert_not_called()

    def test_upload_failure_does_not_raise(self):
        from gate_stats import report_gate_run
        fake_payload = {"run_id": "test-run", "conclusion": "passed", "prs": [{}]}
        with mock.patch.object(gate_stats, "build_gate_run_payload",
                               return_value=fake_payload), \
                mock.patch.object(gate_stats, "upload_gate_run",
                                  return_value=(False, "HTTP 500")):
            ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 0,
                                 COUNTS_OK, 1736812800.0, 100, 300)
        self.assertFalse(ok)                      # 失败返回 False，但不抛异常（非阻塞）

    def test_build_exception_swallowed(self):
        """payload 组装抛异常 → 消化在 report_gate_run 内，绝不上抛（不影响门禁主流程）"""
        from gate_stats import report_gate_run
        with mock.patch.object(gate_stats, "build_gate_run_payload",
                              side_effect=RuntimeError("boom")):
            ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 0,
                                 COUNTS_OK, 1736812800.0, 100, 300)
        self.assertFalse(ok)

    def test_serialization_exception_swallowed(self):
        """payload 含不可序列化对象 → 序列化异常被兜底捕获，不上抛"""
        from gate_stats import report_gate_run
        fake_payload = {"run_id": "r", "conclusion": "passed", "prs": [{"x": 1}],
                        "bad": lambda: None}      # json.dumps 不可序列化
        with mock.patch.object(gate_stats, "build_gate_run_payload",
                               return_value=fake_payload):
            ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 0,
                                 COUNTS_OK, 1736812800.0, 100, 300)
        self.assertFalse(ok)

    def test_upload_exception_swallowed(self):
        """upload 抛未预期异常（非网络类）→ 兜底捕获，不上抛"""
        from gate_stats import report_gate_run
        fake_payload = {"run_id": "r", "conclusion": "passed", "prs": [{}]}
        with mock.patch.object(gate_stats, "build_gate_run_payload",
                               return_value=fake_payload), \
                mock.patch.object(gate_stats, "upload_gate_run",
                                  side_effect=RuntimeError("unexpected")):
            ok = report_gate_run([("a.py", "")], {}, {}, [], {}, 0,
                                 COUNTS_OK, 1736812800.0, 100, 300)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
