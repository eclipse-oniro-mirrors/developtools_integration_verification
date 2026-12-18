#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_checks.py — 账号信息检查单元测试（stdlib unittest，零第三方依赖）

运行:
    python3 tests/test_checks.py            # 精简输出
    python3 tests/test_checks.py -v         # 逐用例输出

覆盖面:
    - 多 PR 解析与清洗（parse_pr_refs：单链接/多链接/反引号/非法格式/空输入）
    - 同仓库多 PR 输入问题（find_same_repo_prs + 脚本 main 级退出码 2）
    - worst_rc 退出码聚合优先级（2 > 1 > 3 > 4 > 0，退出码唯一定义于 common.py）
    - W3 账号规则（5 种小写前缀 + WX 大写 + 60/00/300 纯数字，含负例）
    - 账号扫描编排（W3 命中 → 不通过语义 rc=1/豁免/普通标识符不误报）
    - 单 PR 检查编排（open 状态闸门/拉取失败/评论回传与回传失败）
    - 报告渲染（render_pr_report 表格与命中明细单元格内折叠块/render_script_summary 汇总）
    - 合并评论（entry 聚合模式：render_combined_pr_report 表格+总结/结果落盘还原/
      聚合模式下脚本不单独回传评论）
    - parse_cli_args 公共入参解析（缺省/用户名/--repo-root/用法错误）
    - entry.py 退出码与 common.py 统一约定一致（常量同源 + STATUS 覆盖全集 + 未捕获异常兜底 3）
    - 检查脚本未捕获异常兜底返回 3（脚本内部错误，与 entry.py STATUS[3] 对齐）
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "checks"))

from common import (  # noqa: E402
    PRRef, PRFileDiff, PRInputError,
    EXIT_OK, EXIT_FAIL, EXIT_ERROR, EXIT_INTERNAL, EXIT_WARN, worst_rc,
    parse_pr_refs, find_same_repo_prs, parse_cli_args,
    CheckHit, PRCheckOutcome,
    render_pr_report, render_script_summary, render_combined_pr_report,
    clip_result_cell, DETAILS_MARKER, render_hit_details_cell,
)
from account_info_check import scan_w3_accounts  # noqa: E402
import account_info_check as aic     # noqa: E402
import common                        # noqa: E402


# ---------------- 测试辅助 ----------------
def make_ref(url="https://gitcode.com/ns/repo/pull/1"):
    return PRRef(url=url, owner="ns", repo="repo", pr_id="1")


def make_diff(filename, added, removed=None, too_large=False, diff_text="@@"):
    """构造 PRFileDiff（added: [(行号, 行内容)] 或 [行内容]）"""
    if added and isinstance(added[0], str):
        added = [(i + 1, line) for i, line in enumerate(added)]
    return PRFileDiff(
        filename=filename, status="modified", diff=diff_text,
        too_large=too_large, added_lines=list(added),
        removed_lines=list(removed or []),
    )


class FakeClient:
    """GitCodePRClient 的测试替身：详情/文件/评论可控（与归一后的 PRRef 签名一致）"""

    def __init__(self, detail=None, files=None, comment_error=None):
        self.detail = detail if detail is not None else {"state": "open"}
        self.files = files if files is not None else []
        self.comment_error = comment_error
        self.comments = []          # [(PRRef, 评论正文)]

    def get_pr_detail(self, pr):
        if isinstance(self.detail, Exception):
            raise self.detail
        return self.detail

    def get_pr_files(self, pr):
        if isinstance(self.files, Exception):
            raise self.files
        return self.files

    def post_pr_comment(self, pr, body):
        if self.comment_error:
            raise self.comment_error
        self.comments.append((pr, body))
        return "999001"

    def close_session(self):
        pass


# ---------------- 多 PR 解析 ----------------
class TestParsePrRefs(unittest.TestCase):

    def test_single_link(self):
        prs = parse_pr_refs("https://gitcode.com/ns/repo/pull/123")
        self.assertEqual(len(prs), 1)
        self.assertEqual((prs[0].owner, prs[0].repo, prs[0].pr_id),
                         ("ns", "repo", "123"))

    def test_multi_links_different_repos(self):
        raw = ("https://gitcode.com/ns/repo/pull/1, "
               "https://gitcode.com/huawei/cloud/demo/merge_requests/2")
        prs = parse_pr_refs(raw)
        self.assertEqual(len(prs), 2)
        self.assertEqual(prs[1].owner, "huawei/cloud")

    def test_clean_backticks_and_spaces(self):
        prs = parse_pr_refs("` https://gitcode.com/ns/repo/pull/7 `")
        self.assertEqual(len(prs), 1)
        self.assertEqual(prs[0].pr_id, "7")

    def test_empty_raises(self):
        for raw in ("", "   ", "``"):
            with self.assertRaises(PRInputError):
                parse_pr_refs(raw)

    def test_bad_format_raises(self):
        with self.assertRaises(PRInputError):
            parse_pr_refs("https://github.com/ns/repo/pull/1")

    def test_mixed_good_and_bad_raises(self):
        with self.assertRaises(PRInputError):
            parse_pr_refs("https://gitcode.com/ns/repo/pull/1,https://x.com/bad")


# ---------------- 同仓库多 PR 校验 ----------------
class TestSameRepoValidation(unittest.TestCase):

    def test_same_repo_detected(self):
        prs = parse_pr_refs("https://gitcode.com/ns/repo/pull/1,"
                            "https://gitcode.com/ns/repo/pull/2")
        dups = find_same_repo_prs(prs)
        self.assertIn("ns/repo", dups)
        self.assertEqual(len(dups["ns/repo"]), 2)

    def test_different_repos_not_flagged(self):
        prs = parse_pr_refs("https://gitcode.com/ns/repoA/pull/1,"
                            "https://gitcode.com/ns/repoB/pull/2")
        self.assertEqual(find_same_repo_prs(prs), {})

    def test_same_owner_different_repo_not_flagged(self):
        prs = parse_pr_refs("https://gitcode.com/huawei/cloud/demoA/pull/1,"
                            "https://gitcode.com/huawei/cloud/demoB/pull/2")
        self.assertEqual(find_same_repo_prs(prs), {})

    def test_exact_duplicate_link_flagged(self):
        prs = parse_pr_refs("https://gitcode.com/ns/repo/pull/1,"
                            "https://gitcode.com/ns/repo/pull/1")
        self.assertIn("ns/repo", find_same_repo_prs(prs))


# ---------------- 退出码聚合 ----------------
class TestWorstRc(unittest.TestCase):

    def test_priority(self):
        self.assertEqual(worst_rc(EXIT_OK, EXIT_WARN), EXIT_WARN)
        self.assertEqual(worst_rc(EXIT_WARN, EXIT_OK), EXIT_WARN)
        self.assertEqual(worst_rc(EXIT_WARN, EXIT_FAIL), EXIT_FAIL)
        self.assertEqual(worst_rc(EXIT_FAIL, EXIT_WARN), EXIT_FAIL)
        self.assertEqual(worst_rc(EXIT_FAIL, EXIT_ERROR), EXIT_ERROR)
        self.assertEqual(worst_rc(EXIT_ERROR, EXIT_FAIL), EXIT_ERROR)
        self.assertEqual(worst_rc(EXIT_OK, EXIT_INTERNAL), EXIT_INTERNAL)
        self.assertEqual(worst_rc(EXIT_WARN, EXIT_INTERNAL), EXIT_INTERNAL)
        self.assertEqual(worst_rc(EXIT_OK, EXIT_OK), EXIT_OK)

    def test_multi_pr_aggregate(self):
        rc = EXIT_OK
        for one in (EXIT_OK, EXIT_WARN, EXIT_OK, EXIT_WARN):
            rc = worst_rc(rc, one)
        self.assertEqual(rc, EXIT_WARN)

    def test_input_problem_outranks_warn(self):
        # 同仓库多 PR（退出码 2=输入问题）应压过告警（4）
        self.assertEqual(worst_rc(EXIT_WARN, EXIT_ERROR), EXIT_ERROR)


# ---------------- CLI 入参解析 ----------------
class TestParseCliArgs(unittest.TestCase):

    def test_no_args(self):
        raw, user, root = parse_cli_args([], "x.py")
        self.assertEqual(raw, "")
        self.assertIsNone(user)

    def test_link_only(self):
        raw, user, root = parse_cli_args(["https://gitcode.com/ns/repo/pull/1"], "x.py")
        self.assertEqual(raw, "https://gitcode.com/ns/repo/pull/1")
        self.assertIsNone(user)

    def test_link_and_username(self):
        raw, user, root = parse_cli_args(
            ["https://gitcode.com/ns/repo/pull/1", "klooer"], "x.py")
        self.assertEqual(user, "klooer")

    def test_repo_root_option(self):
        raw, user, root = parse_cli_args(
            ["https://gitcode.com/ns/repo/pull/1", "--repo-root", "/tmp/r"], "x.py")
        self.assertEqual(root, "/tmp/r")

    def test_too_many_args_usage_error(self):
        with self.assertRaises(SystemExit) as ctx:
            parse_cli_args(["a", "b", "c"], "x.py")
        self.assertEqual(ctx.exception.code, EXIT_INTERNAL)

    def test_repo_root_missing_value_usage_error(self):
        with self.assertRaises(SystemExit) as ctx:
            parse_cli_args(["https://gitcode.com/ns/repo/pull/1", "--repo-root"], "x.py")
        self.assertEqual(ctx.exception.code, EXIT_INTERNAL)


# ---------------- W3 账号规则（第 10 点新格式） ----------------
class TestW3Patterns(unittest.TestCase):
    """W3 账号规则：5 种小写前缀 + WX 大写前缀 + 60/00/300 纯数字"""

    def assert_accounts(self, line, expected):
        self.assertEqual(scan_w3_accounts(line), expected, msg=f"line={line!r}")

    def test_prefixed_lowercase_00(self):
        self.assert_accounts("account: l00952412", ["l00952412"])
        self.assert_accounts("id=c00655500", ["c00655500"])
        self.assert_accounts("l00658057", ["l00658057"])

    def test_prefixed_lowercase_60(self):
        self.assert_accounts("m60102603", ["m60102603"])
        self.assert_accounts("z60142456", ["z60142456"])
        self.assert_accounts("f60044021", ["f60044021"])

    def test_prefixed_lowercase_300(self):
        self.assert_accounts("y30001879", ["y30001879"])
        self.assert_accounts("x30045917", ["x30045917"])
        self.assert_accounts("l30055739", ["l30055739"])

    def test_prefixed_wx(self):
        self.assert_accounts("wx1135370", ["wx1135370"])
        self.assert_accounts("wx1377085", ["wx1377085"])
        self.assert_accounts("wx1004608", ["wx1004608"])
        # 规则表述为 7 位，示例 wx200206 为 6 位 → 按 6~7 位兼容
        self.assert_accounts("wx200206", ["wx200206"])

    def test_prefixed_letter_wx(self):
        self.assert_accounts("xwx1135370", ["xwx1135370"])
        self.assert_accounts("wwx1377085", ["wwx1377085"])
        self.assert_accounts("cwx1140008", ["cwx1140008"])
        # 字母+wx 同样兼容 6 位
        self.assert_accounts("xwx200206", ["xwx200206"])

    def test_prefixed_uppercase_wx(self):
        self.assert_accounts("WX1135370", ["WX1135370"])
        self.assert_accounts("WX1377085", ["WX1377085"])
        self.assert_accounts("WX1140008", ["WX1140008"])

    def test_bare_digits_60(self):
        self.assert_accounts("id = 60142474", ["60142474"])
        # 纯数字 60 开头不存在 7 位形态：6004021 不命中
        self.assert_accounts("6004021", [])

    def test_bare_digits_00(self):
        self.assert_accounts("00554215", ["00554215"])
        self.assert_accounts("00655500", ["00655500"])

    def test_bare_digits_300(self):
        self.assert_accounts("30045917", ["30045917"])
        self.assert_accounts("30055739", ["30055739"])

    def test_bare_digit_account_in_old_format(self):
        # 旧用例兼容：8 位 60 前缀
        self.assert_accounts("id = 60042511", ["60042511"])

    def test_negatives(self):
        # 小写字母 + 非 00/60/300/wx 前缀不命中（旧规则会命中，新规则收窄）
        self.assert_accounts("l01234567", [])
        self.assert_accounts("z0555421", [])
        # 大写字母前缀 / 大小写混合不命中
        self.assert_accounts("L00952412", [])
        self.assert_accounts("Wx1135370", [])
        # 非 60/00/300 开头的独立数字不命中（日期/时间戳等）
        self.assert_accounts("20261204", [])
        self.assert_accounts("17331234567", [])
        self.assert_accounts("61234567", [])
        # wx + 8 位数字不命中
        self.assert_accounts("wx12345678", [])
        # 前后是字母/数字/下划线 → 不算独立账号
        self.assert_accounts("x60044133y", [])
        self.assert_accounts("v_l00954215_z", [])
        # 负号/加号包裹仍视为独立（与旧行为一致）
        self.assert_accounts("+60044133-", ["60044133"])


# ---------------- 账号扫描（仅账号） ----------------
class TestScanAccountHits(unittest.TestCase):

    def test_prefixed_account_hit(self):
        changes = [make_diff("a.py", ["owner: l00952412"])]
        hits, files = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].word, "l00952412")
        self.assertEqual(hits[0].category, "w3account")
        self.assertEqual(hits[0].filename, "a.py")

    def test_wx_account_hit(self):
        changes = [make_diff("a.py", ["user wx1135370 login"])]
        hits, _ = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 1)

    def test_bare_digit_account_hit(self):
        changes = [make_diff("a.py", ["id = 60042511"])]
        hits, _ = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 1)

    def test_normal_identifier_not_hit(self):
        # 前后是字母/数字/下划线 → 不算独立账号
        changes = [make_diff("a.py", ["x60044133y", "v_l00954215_z"])]
        hits, _ = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 0)

    def test_ignore_marker_line_skipped(self):
        changes = [make_diff("a.py", ["l00954215 wordstool:ignore"])]
        hits, _ = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 0)

    def test_removed_lines_not_scanned(self):
        changes = [make_diff("a.py", added=[("1", "ok")],
                             removed=[("2", "l00954215")])]
        hits, _ = aic.scan_account_hits(changes)
        self.assertEqual(len(hits), 0)


# ---------------- 单 PR 检查编排（账号脚本） ----------------
@mock.patch.dict(os.environ, {"WORDSTOOL_PR_COMMENT": "1"})
class TestAccountCheckOnePR(unittest.TestCase):

    def setUp(self):
        self.pr = make_ref()

    def test_account_hit_fails(self):
        client = FakeClient(files=[make_diff("a.py", ["account: l00954215"])])
        outcome = aic.check_one_pr(client, self.pr)
        self.assertEqual(outcome.rc, EXIT_FAIL)          # 账号 → 不通过
        self.assertEqual(outcome.hits, 1)
        self.assertEqual(len(client.comments), 1)
        body = client.comments[0][1]
        self.assertIn("不通过", body)
        self.assertIn("l00954215", body)

    def test_clean_pass(self):
        client = FakeClient(files=[make_diff("a.py", ["clean line"])])
        outcome = aic.check_one_pr(client, self.pr)
        self.assertEqual(outcome.rc, EXIT_OK)
        self.assertEqual(len(client.comments), 1)

    def test_closed_pr_skipped(self):
        client = FakeClient(detail={"state": "closed"})
        outcome = aic.check_one_pr(client, self.pr)
        self.assertEqual(outcome.rc, EXIT_OK)
        self.assertEqual(len(client.comments), 0)


# ---------------- 同仓库多 PR：脚本 main 级输入问题（退出码 2） ----------------
class TestSameRepoMain(unittest.TestCase):

    SAME_REPO = ("https://gitcode.com/ns/repo/pull/1,"
                 "https://gitcode.com/ns/repo/pull/2")

    def test_account_script_same_repo_is_input_problem(self):
        with mock.patch.dict(os.environ,
                             {"pr_list": self.SAME_REPO,
                              "WORDSTOOL_W3_CHECK": "1"}), \
                mock.patch.object(sys, "argv", ["account_info_check.py"]):
            rc = aic.main()
        self.assertEqual(rc, EXIT_ERROR)

    def test_missing_pr_list_is_error_not_fail(self):
        env = {k: v for k, v in os.environ.items() if k != "pr_list"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(sys, "argv", ["account_info_check.py"]):
            rc = aic.main()
        self.assertEqual(rc, EXIT_ERROR)


# ---------------- 未捕获异常兜底：脚本内部错误（退出码 3） ----------------
class TestUncaughtExceptionFallback(unittest.TestCase):
    """与 entry.py STATUS[3]「脚本内部错误」对齐：
    未捕获异常兜底返回 3，而非 Python 默认退出码 1 被入口误判为「不通过」"""

    def test_account_script_internal_error(self):
        env = {"pr_list": "https://gitcode.com/ns/repo/pull/1"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(sys, "argv", ["account_info_check.py"]), \
                mock.patch.object(common, "parse_pr_refs",
                                  side_effect=RuntimeError("boom")), \
                mock.patch.object(common, "GitCodePRClient") as client_cls:
            rc = aic.main()
        self.assertEqual(rc, EXIT_INTERNAL)
        client_cls.assert_not_called()


# ---------------- run_pr_check_script 公共主流程（两脚本 main 的共用实现） ----------------
class TestRunPrCheckScript(unittest.TestCase):

    def test_multi_pr_warn_outweighs_pass(self):
        # 两个不同仓库的 PR：一个通过(0)一个告警(4) → 聚合退出码 4
        env = {"pr_list": "https://gitcode.com/ns/r1/pull/1,https://gitcode.com/ns2/r2/pull/2",
               "WORDSTOOL_PR_COMMENT": "0"}
        outcomes = {
            "https://gitcode.com/ns/r1/pull/1": PRCheckOutcome(pr=make_ref(), rc=EXIT_OK),
            "https://gitcode.com/ns2/r2/pull/2": PRCheckOutcome(
                pr=make_ref("https://gitcode.com/ns2/r2/pull/2"), rc=EXIT_WARN, hits=1),
        }

        def fake_check(client, pr):
            return outcomes[pr.url]

        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(sys, "argv", ["account_info_check.py"]), \
                mock.patch.object(common, "GitCodePRClient") as client_cls, \
                mock.patch.object(aic, "check_one_pr", side_effect=fake_check):
            rc = aic.main()
        self.assertEqual(rc, EXIT_WARN)
        client_cls.assert_called_once()


# ---------------- 报告渲染 ----------------
class TestRender(unittest.TestCase):

    def test_render_pr_report_with_hits(self):
        hit = CheckHit(category="w3account", word="l00954215",
                           matched_text="l00954215", line_text="account: l00954215",
                           line_no=3, filename="a.py")
        report = render_pr_report("账号信息检查", "https://x/pull/1",
                                  "❌ 不通过", "检测到账号信息 1 处",
                                  files_checked=5, hit_count=1, duration=3.2,
                                  hits=[hit], hit_kind="account")
        self.assertIn("## prcheck 检查报告 — 账号信息检查", report)
        self.assertIn("PR: https://x/pull/1", report)
        # 总表格：检查项/状态/结果/命中数/检查文件数/耗时/检查时间（列序与 PR 评论一致）
        for col in ("检查项", "状态", "结果", "命中数", "检查文件数", "耗时", "检查时间"):
            self.assertIn(col, report)
        self.assertIn("| 账号信息检查 | ❌ 不通过 |", report)
        # 命中明细渲染进结果列单元格内折叠块：summary=结果摘要、展开为编号命中列表
        self.assertIn(
            "<details><summary>检测到账号信息 1 处</summary>"
            "1. [wordstool-w3account] 发现账号「l00954215」（a.py，第 3 行）",
            report)
        self.assertIn("| 1 | 5 | 3.2 秒 |", report)
        # 不再渲染独立的命中明细节与原文引用行
        self.assertNotIn("### 命中明细", report)
        self.assertNotIn("> account: l00954215", report)

    def test_render_pr_report_clean(self):
        report = render_pr_report("账号信息检查", "https://x/pull/1",
                                  "✅ 通过", "未发现账号信息",
                                  files_checked=3, hit_count=0, duration=1.5)
        self.assertIn("通过", report)
        self.assertIn("| 0 | 3 | 1.5 秒 |", report)
        self.assertNotIn("命中明细", report)

    def test_render_script_summary(self):
        outcomes = [
            PRCheckOutcome(pr=make_ref(), rc=EXIT_OK),
            PRCheckOutcome(pr=make_ref("https://gitcode.com/ns2/repo2/pull/9"),
                           rc=EXIT_WARN, hits=2),
            PRCheckOutcome(pr=make_ref("https://gitcode.com/ns3/repo3/pull/3"),
                           rc=EXIT_FAIL, hits=1),
        ]
        text = render_script_summary("账号信息检查", outcomes)
        self.assertIn("PR 数: 3", text)
        self.assertIn("⚠️ 告警", text)
        self.assertIn("❌ 不通过", text)
        self.assertIn("1 个 PR 检查不通过", text)

    def test_format_hit_item_account(self):
        from common import format_hit_item
        hit = CheckHit(category="w3account", word="l00954215",
                           matched_text="l00954215", line_text="x",
                           line_no=1, filename="a.py")
        item = format_hit_item(hit, "account")
        self.assertIn("发现账号", item)
        self.assertIn("l00954215", item)


# ---------------- GitCode API 分页终止守卫（历史问题回归） ----------------
class _JsonResp:
    """requests.Response 替身（分页测试用）"""

    def __init__(self, data, status_code=200):
        self.status_code = status_code
        self._data = data
        self.text = str(data)

    def json(self):
        return self._data


class _PageSession:
    """
    GitCode API 分页接口替身：
    - pages=[第1页, 第2页, ...]：按 page 参数取对应页（末页数据用最后一项填充）
    - ignore_page=True：无视 page 参数，恒返回第 1 页（复现「API 忽略分页参数」的
      历史无限循环场景）
    - fresh_factory=(start, end) → list：每次请求生成全新条目（复现「恒返回满页
      新数据」场景，验证 max_pages 硬上限）
    """

    def __init__(self, pages=None, ignore_page=False, fresh_factory=None):
        self.pages = pages or []
        self.ignore_page = ignore_page
        self.fresh_factory = fresh_factory
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        page_no = (params or {}).get("page", 1)
        if self.fresh_factory is not None:
            data = self.fresh_factory((page_no - 1) * 100, page_no * 100)
        elif self.ignore_page:
            data = self.pages[0]
        else:
            data = self.pages[min(page_no - 1, len(self.pages) - 1)]
        return _JsonResp(data)


class TestPaginationTermination(unittest.TestCase):
    """GitCode API 分页无限循环导致超时问题（回归验证，问题已不存在）：
    两个分页拉取循环 (_fetch_commits_for_pr / _fetch_files_for_pr) 各有三重终止守卫：
      1) len(data) < per_page —— 末页不足一页（正常终止）
      2) new_count == 0     —— 本页去重后零新增（API 无视 page 参数重复返回同一页）
      3) page >= max_pages  —— 100 页硬上限（100×100=1 万条封顶）
    且每个请求带独立 timeout，单次请求不可能挂死。"""

    PER = 100

    @staticmethod
    def _commit(i):
        return {"sha": f"sha{i}",
                "commit": {"message": f"m{i}", "author": {"name": "a", "date": "d"}}}

    @staticmethod
    def _file(i):
        return {"filename": f"f{i}.py", "patch": "@@ -1 +1 @@\n+x"}

    def _pr(self):
        return make_ref()

    def test_commits_last_page_short(self):
        session = _PageSession(pages=[[self._commit(i) for i in range(self.PER)],
                                      [self._commit(i) for i in range(self.PER, self.PER + 30)]])
        commits = common._fetch_commits_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(len(commits), self.PER + 30)
        self.assertEqual(session.calls, 2)

    def test_commits_page_ignored_still_terminates(self):
        # API 无视 page 参数恒返回同一整页：第 1 页 100 条新增，第 2 页零新增 → 终止
        session = _PageSession(pages=[[self._commit(i) for i in range(self.PER)]],
                               ignore_page=True)
        commits = common._fetch_commits_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(len(commits), self.PER)
        self.assertEqual(session.calls, 2)  # 恰好多拉一页验证无新增，随后退出

    def test_commits_hard_cap_100_pages(self):
        session = _PageSession(
            fresh_factory=lambda s, e: [self._commit(i) for i in range(s, e)])
        commits = common._fetch_commits_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(session.calls, 100)  # max_pages 硬上限
        self.assertEqual(len(commits), 100 * self.PER)

    def test_files_last_page_short(self):
        session = _PageSession(pages=[[self._file(i) for i in range(self.PER)],
                                      [self._file(i) for i in range(self.PER, self.PER + 5)]])
        files = common._fetch_files_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(len(files), self.PER + 5)
        self.assertEqual(session.calls, 2)

    def test_files_page_ignored_still_terminates(self):
        session = _PageSession(pages=[[self._file(i) for i in range(self.PER)]],
                               ignore_page=True)
        files = common._fetch_files_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(len(files), self.PER)
        self.assertEqual(session.calls, 2)

    def test_files_hard_cap_100_pages(self):
        session = _PageSession(
            fresh_factory=lambda s, e: [self._file(i) for i in range(s, e)])
        files = common._fetch_files_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        self.assertEqual(session.calls, 100)  # max_pages 硬上限
        self.assertEqual(len(files), 100 * self.PER)

    def test_all_pages_data_deduped(self):
        # 同名文件跨页重复出现时只保留一次（seen_filenames 去重）
        session = _PageSession(pages=[[self._file(i) for i in range(self.PER)],
                                      [self._file(i) for i in range(self.PER - 50, self.PER)]])
        files = common._fetch_files_for_pr(
            session, self._pr(), "https://x", "t", timeout=5, per_page=self.PER)
        names = [f.filename for f in files]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(files), self.PER)


# ---------------- 结果列裁剪（超限折叠为单元格内「详情」，未超限原样显示） ----------------
class TestResultCell(unittest.TestCase):

    LONG_NOTE = ("- gate_config: sdd-gate.yaml 严格解析失败: 重复键 ['strategy']\n"
                 "- gate_config: CODEOWNERS 规则 /codespec/changes/arkui_ui_appearance/"
                 "（L59）在 sdd-gate.yaml 无对应域登记")

    def test_under_limit_kept(self):
        # 未超限：原样显示（换行压平、竖线转义，单元格保持单行）
        over, cell = clip_result_cell("未发现账号信息")
        self.assertFalse(over)
        self.assertEqual(cell, "未发现账号信息")
        over2, cell2 = clip_result_cell("a|b\nc")
        self.assertFalse(over2)
        self.assertEqual(cell2, "a\\|b c")

    def test_overflow_inline_details(self):
        over, cell = clip_result_cell(self.LONG_NOTE)
        self.assertTrue(over)
        # 超限：单元格内折叠块（单行 HTML，明细 <br> 分行，点击展开）
        self.assertTrue(cell.startswith(f"<details><summary>{DETAILS_MARKER}</summary>"))
        self.assertTrue(cell.endswith("</details>"))
        self.assertNotIn("\n", cell)
        self.assertIn("重复键 ['strategy']<br>", cell)

    def test_overflow_escapes_html(self):
        long_html = "- a <b>bold</b> & <tag>\n- b " + "x" * 60
        cell = clip_result_cell(long_html)[1]
        # 明细中的 HTML 字符被转义，注入的 <br> 不受影响
        self.assertIn("&lt;b&gt;bold&lt;/b&gt; &amp; &lt;tag&gt;", cell)
        self.assertNotIn("<b>", cell)

    def test_hit_details_cell(self):
        # 账号命中 → 单元格内折叠块：summary=结果摘要、内容=编号命中列表
        hit = CheckHit(category="w3account", word="s00517623",
                       matched_text="s00517623", line_text=" - s00517623",
                       line_no=2947, filename=".gitcode/sdd-gate.yaml")
        cell = render_hit_details_cell(
            "检测到账号信息 1 处，请整改后重新提交", [hit], "account")
        self.assertTrue(cell.startswith(
            "<details><summary>检测到账号信息 1 处，请整改后重新提交</summary>"))
        self.assertTrue(cell.endswith("</details>"))
        self.assertIn("1. [wordstool-w3account] 发现账号「s00517623」"
                      "（.gitcode/sdd-gate.yaml，第 2947 行）", cell)
        self.assertNotIn("\n", cell)
        # 转义：命中位置/账号文本中的 HTML 字符与竖线不破坏表格
        hit2 = CheckHit(category="w3account", word="x|y",
                        matched_text="x|y", line_text="- x|y",
                        line_no=1, filename="a<b>.py")
        cell2 = render_hit_details_cell("r", [hit2, hit2], "account")
        self.assertIn("x\\|y", cell2)
        self.assertIn("a&lt;b&gt;.py", cell2)
        self.assertIn("1. ", cell2)
        self.assertIn("2. ", cell2)

    def test_combined_overflow_inline_details(self):
        rows = [{
            "check_name": "demo-repo:gate-config", "status": "⚠️ 告警",
            "result": self.LONG_NOTE, "hit_count": "—", "files": "—",
            "duration": "0.6 秒", "duration_ms": 600,
            "checked_at": "2026-12-11 14:30:00", "hit_kind": "word", "hits": [],
        }, {
            "check_name": "账号信息检查", "status": "✅ 通过",
            "result": "未发现账号信息", "hit_count": "0", "files": "3",
            "duration": "1.2 秒", "duration_ms": 1200,
            "checked_at": "2026-12-11 14:30:01", "hit_kind": "account",
            "hits": [],
        }]
        report = render_combined_pr_report("https://x/pull/1", rows)
        # 超限行：折叠块在表格单元格内（同一行），携带完整明细
        gate_line = next(ln for ln in report.splitlines()
                         if ln.startswith("| demo-repo:gate-config |"))
        self.assertIn(f"<details><summary>{DETAILS_MARKER}</summary>", gate_line)
        self.assertIn("重复键 ['strategy']", gate_line)
        self.assertIn("无对应域登记", gate_line)
        # 未超限行：原样显示，不折叠
        acc_line = next(ln for ln in report.splitlines()
                        if ln.startswith("| 账号信息检查 |"))
        self.assertIn("| ✅ 通过 | 未发现账号信息 | 0 |", acc_line)
        self.assertNotIn("<details>", acc_line)
        # 表格下方无游离的折叠块
        self.assertFalse(
            [ln for ln in report.splitlines() if ln.lstrip().startswith("<details>")])

    def test_render_pr_report_overflow(self):
        report = render_pr_report("账号信息检查", "https://x/pull/1",
                                  "❌ 不通过", self.LONG_NOTE, 3, 2, 1.5)
        # 折叠块在表格单元格内（同一行），携带完整明细
        table_line = next(ln for ln in report.splitlines()
                          if ln.startswith("| 账号信息检查 |"))
        self.assertIn(f"<details><summary>{DETAILS_MARKER}</summary>", table_line)
        self.assertIn("无对应域登记", table_line)
        self.assertFalse(
            [ln for ln in report.splitlines() if ln.lstrip().startswith("<details>")])


# ---------------- 合并评论（entry 聚合模式：所有检查项 → 每个 PR 一条评论） ----------------
class TestCombinedReport(unittest.TestCase):

    def _rows(self, account_status="✅ 通过"):
        hit = CheckHit(category="w3account", word="l00954215",
                           matched_text="l00954215", line_text="account: l00954215",
                           line_no=3, filename="a.py")
        return [
            {"check_name": "demo-repo:gate-config", "status": "⚠️ 告警",
             "result": "- gate_config: sdd-gate.yaml 严格解析失败: 重复键 ['strategy']",
             "hit_count": "—", "files": "—", "duration": "0.6 秒",
             "duration_ms": 600,
             "checked_at": "2026-12-04 15:39:20", "hit_kind": "word",
             "hits": []},
            {"check_name": "账号信息检查", "status": account_status,
             "result": "未发现账号信息" if account_status == "✅ 通过"
                       else "检测到账号信息 1 处，请整改后重新提交",
             "hit_count": "0" if account_status == "✅ 通过" else "1",
             "files": "11", "duration": "1.2 秒", "duration_ms": 1200,
             "checked_at": "2026-12-04 15:39:22",
             "hit_kind": "account",
             "hits": [] if account_status == "✅ 通过" else [hit]},
        ]

    def test_combined_table_and_sections(self):
        report = render_combined_pr_report("https://x/pull/1", self._rows())
        self.assertIn("## prcheck 检查报告", report)
        self.assertIn("PR: https://x/pull/1", report)
        # 总表格：每个检查项一行，列序与单检查报告一致
        self.assertIn("| demo-repo:gate-config | ⚠️ 告警 |", report)
        self.assertIn("| 账号信息检查 | ✅ 通过 | 未发现账号信息 | 0 | 11 | 1.2 秒 |", report)
        # 无命中的检查项不渲染明细节
        self.assertNotIn("命中明细", report)
        # 检查总结：计数行（含总耗时汇总）+ 结论行
        self.assertIn("### 检查总结", report)
        self.assertIn("检查项 2 | 真实执行 2（通过 1 / 告警 1 / 不通过 0）"
                      " | 未能执行 0 | 跳过 0 | 总耗时 1800ms", report)
        self.assertIn("结论: ✅ 全部通过（2 个检查，另有 1 个 warn 告警未拦截）", report)
        self.assertIn("由 oh-cicd prcheck 工具自动生成", report)

    def test_combined_conclusion_fail(self):
        report = render_combined_pr_report(
            "https://x/pull/1", self._rows(account_status="❌ 不通过"))
        self.assertIn("结论: ❌ 1/2 个检查不通过", report)
        self.assertIn("检查项 2 | 真实执行 2（通过 0 / 告警 1 / 不通过 1）"
                      " | 未能执行 0 | 跳过 0 | 总耗时 1800ms", report)
        # 命中明细渲染进结果列单元格内折叠块（summary=结果摘要、展开为编号命中列表），
        # 不再单独成节
        self.assertIn(
            "<details><summary>检测到账号信息 1 处，请整改后重新提交</summary>"
            "1. [wordstool-w3account] 发现账号「l00954215」", report)
        self.assertNotIn("### 账号信息检查命中明细", report)
        self.assertNotIn("### demo-repo:gate-config命中明细", report)

    def test_combined_conclusion_broken(self):
        rows = [
            {"check_name": "demo-repo:gate-config", "status": "🚫 未能执行",
             "result": "脚本未产出检查报告（超时/崩溃，详见 CI 日志）",
             "hit_count": "—", "files": "—", "duration": "—",
             "duration_ms": 0, "checked_at": "—", "hit_kind": "word",
             "hits": []},
            {"check_name": "账号信息检查", "status": "✅ 通过",
             "result": "未发现账号信息", "hit_count": "0", "files": "11",
             "duration": "1.2 秒", "duration_ms": 1200,
             "checked_at": "2026-12-04 15:39:22", "hit_kind": "account",
             "hits": []},
        ]
        report = render_combined_pr_report("https://x/pull/1", rows)
        self.assertIn("检查项 2 | 真实执行 1（通过 1 / 告警 0 / 不通过 0）"
                      " | 未能执行 1 | 跳过 0 | 总耗时 1200ms", report)
        self.assertIn("结论: 🚫 门禁不完整 —— 1/2 个检查未能执行", report)

    def test_result_file_round_trip(self):
        # 落盘 → 读取：PRCheckOutcome（含命中明细与合并评论字段）完整还原
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "r.json")
            with mock.patch.dict(os.environ, {common.RESULT_FILE_ENV: path}):
                hit = CheckHit(category="w3account", word="l00954215",
                                   matched_text="l00954215", line_text="acc l00954215",
                                   line_no=7, filename="b.py")
                outcome = PRCheckOutcome(
                    pr=make_ref(), rc=EXIT_FAIL, hits=1, files=3, note="n",
                    status="❌ 不通过", result="检测到账号信息 1 处", duration=1.9,
                    checked_at="2026-12-04 15:39:20", hit_details=[hit],
                    comment_worthy=True)
                dumped = common.dump_result_file(
                    [outcome], "account_info_check.py", "账号信息检查", "account")
                self.assertEqual(dumped, path)
                data = common.load_result_file(path)
            self.assertEqual(data["check_name"], "账号信息检查")
            self.assertEqual(data["hit_kind"], "account")
            o = data["outcomes"][0]
            self.assertEqual(o.pr.url, make_ref().url)
            self.assertEqual(o.rc, EXIT_FAIL)
            self.assertEqual(o.status, "❌ 不通过")
            self.assertEqual(o.result, "检测到账号信息 1 处")
            self.assertEqual(o.checked_at, "2026-12-04 15:39:20")
            self.assertTrue(o.comment_worthy)
            self.assertEqual(len(o.hit_details), 1)
            self.assertEqual(o.hit_details[0].word, "l00954215")
            self.assertEqual(o.hit_details[0].line_no, 7)

    @mock.patch.dict(os.environ, {"WORDSTOOL_PR_COMMENT": "1"})
    def test_aggregate_mode_suppresses_script_comment(self):
        # entry 聚合模式（PRCHECK_RESULT_FILE 注入）：脚本不单独回传评论，结果落盘待入口合并
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "r.json")
            holder = {}

            def make_client(*args, **kwargs):
                holder["client"] = FakeClient(
                    files=[make_diff("a.py", ["account: l00954215"])])
                return holder["client"]

            env = {"pr_list": "https://gitcode.com/ns/repo/pull/1",
                   "WORDSTOOL_W3_CHECK": "1",
                   "WORDSTOOL_PR_COMMENT": "1",
                   common.RESULT_FILE_ENV: path}
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(sys, "argv", ["account_info_check.py"]), \
                    mock.patch.object(common, "GitCodePRClient",
                                      side_effect=make_client):
                rc = aic.main()
            self.assertEqual(rc, EXIT_FAIL)
            self.assertEqual(len(holder["client"].comments), 0)  # 不单独回传
            self.assertTrue(os.path.exists(path))               # 结果已落盘
            data = common.load_result_file(path)
            self.assertEqual(data["check_name"], "账号信息检查")
            o = data["outcomes"][0]
            self.assertEqual(o.rc, EXIT_FAIL)
            self.assertEqual(o.status, "❌ 不通过")
            self.assertEqual(len(o.hit_details), 1)
            self.assertTrue(o.comment_worthy)


# ---------------- entry.py 与 common.py 统一退出码一致性 ----------------
class TestEntryExitCodeConsistency(unittest.TestCase):

    def test_status_of_warn(self):
        import entry
        self.assertEqual(entry.STATUS[4], ("告警(仅提示不拦截)", True))
        self.assertEqual(entry.status_of(4), ("告警(仅提示不拦截)", True))

    def test_entry_constants_share_common_source(self):
        # entry.py 的退出码常量必须与 common.py 同源（归一约定）
        import entry
        import common
        self.assertIs(entry.EXIT_OK, common.EXIT_OK)
        self.assertIs(entry.EXIT_FAIL, common.EXIT_FAIL)
        self.assertIs(entry.EXIT_ERROR, common.EXIT_ERROR)
        self.assertIs(entry.EXIT_WARN, common.EXIT_WARN)

    def test_status_covers_all_unified_codes(self):
        import entry
        import common
        self.assertEqual(
            set(entry.STATUS),
            {common.EXIT_OK, common.EXIT_FAIL, common.EXIT_ERROR,
             common.EXIT_INTERNAL, common.EXIT_WARN})

    def test_registered_scripts(self):
        import entry
        names = [name for name, _ in entry.registered_scripts()]
        self.assertIn("account_info_check.py", names)

    def test_parse_registration_mixed_styles(self):
        # 登记写法两种可混用：纯字符串 / (文件名, 功能说明)
        import entry
        self.assertEqual(entry.parse_registration("x.py"), ("x.py", ""))
        self.assertEqual(entry.parse_registration(("x.py", "说明")), ("x.py", "说明"))
        self.assertEqual(entry.parse_registration(["x.py", "说明"]), ("x.py", "说明"))
        # 功能说明缺省（None/空串）按无说明处理
        self.assertEqual(entry.parse_registration(("x.py", None)), ("x.py", ""))
        self.assertEqual(entry.parse_registration(("x.py", "")), ("x.py", ""))
        # 非法登记项：启动即报错，绝不静默跳过
        for bad in ("", "  ", 42, None, ("only",), ("a.py", "b", "c"),
                    ("", "说明"), (42, "说明")):
            with self.assertRaises(ValueError):
                entry.parse_registration(bad)

    def test_display_name(self):
        # 汇总展示：有功能说明 → 「功能说明 文件名」；无 → 仅文件名
        import entry
        self.assertEqual(entry.display_name("a.py", "功能"), "功能 a.py")
        self.assertEqual(entry.display_name("a.py", ""), "a.py")


# ---------------- entry.run_one 输出捕获（tee：边透出控制台边留存） ----------------
class TestRunOneOutputCapture(unittest.TestCase):
    """run_one 捕获脚本控制台输出（崩溃/超时未落盘时 gate_stats 回传崩溃现场）"""

    def setUp(self):
        import entry
        self._entry = entry
        self._td = tempfile.TemporaryDirectory()
        self._saved_dir = entry.SCRIPTS_DIR
        entry.SCRIPTS_DIR = Path(self._td.name)

    def tearDown(self):
        self._entry.SCRIPTS_DIR = self._saved_dir
        self._td.cleanup()

    def _write_script(self, name: str, body: str) -> None:
        (self._entry.SCRIPTS_DIR / name).write_text(body, encoding="utf-8")

    def test_output_captured_and_passed_through(self):
        self._write_script("ok.py", "print('hello from child')\nprint('line2')\n")
        rc, ms, note, output = self._entry.run_one("ok.py", timeout=30)
        self.assertEqual(rc, 0)
        self.assertEqual(note, "")
        self.assertIn("hello from child", output)
        self.assertIn("line2", output)

    def test_stderr_merged_into_output(self):
        self._write_script("err.py", "import sys\nprint('to stderr', file=sys.stderr)\n")
        rc, ms, note, output = self._entry.run_one("err.py", timeout=30)
        self.assertEqual(rc, 0)
        self.assertIn("to stderr", output)

    def test_timeout_captures_partial_output(self):
        self._write_script("slow.py",
                           "print('before hang')\nimport time\ntime.sleep(30)\n")
        rc, ms, note, output = self._entry.run_one("slow.py", timeout=1)
        self.assertEqual(rc, "TIMEOUT")
        self.assertIn("超过 1s", note)
        self.assertIn("before hang", output)      # 被杀前的输出保留

    def test_missing_script(self):
        rc, ms, note, output = self._entry.run_one("ghost.py", timeout=30)
        self.assertEqual(rc, "MISSING")
        self.assertEqual(output, "")

    def test_output_clipped_to_limit(self):
        from gate_stats import RAW_OUTPUT_LIMIT
        self._write_script("loud.py", f"print('{'x' * 5000}')\nimport time\ntime.sleep(30)\n")
        rc, ms, note, output = self._entry.run_one("loud.py", timeout=1)
        self.assertEqual(rc, "TIMEOUT")
        self.assertLessEqual(len(output), RAW_OUTPUT_LIMIT)


if __name__ == "__main__":
    unittest.main(verbosity=1)
