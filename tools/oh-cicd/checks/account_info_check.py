#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
account_info_check.py — GitCode PR 源码修改账号信息检查（仅账号）

功能:
W3 账号检查规则（本脚本内置；命中规则名 wordstool-w3account，须为独立单词：
账号前后不能是字母/数字/下划线，避免误匹配普通标识符片段）：

  带前缀账号（仅小写），以下五种格式之一：
    1) 小写字母 + 00 + 6位数字：l00952412、l00658057、c00655500
    2) 小写字母 + 60 + 6位数字：m60102603、z60142456、f60044021
    3) 小写字母 + 300 + 5位数字：y30001879、x30045917、l30055739
    4) wx + 6~7位数字：wx1135370、wx1377085、wx1140008、wx1018149、
       wx1004608、wx200206（规则表述为 7 位，示例 wx200206 为 6 位，按 6~7 位兼容）
    5) 小写字母 + wx + 6~7位数字：xwx1135370、wwx1377085、cwx1140008
  带前缀账号（仅大写）：
    1) WX + 6~7位数字：WX1135370、WX1377085、WX1140008（与小写 wx 对称）
  纯数字账号（8 位独立数字；不存在 60 开头的 7 位形态）：
    1) 60 + 6位数字：60142474
    2) 00 + 6位数字：00554215、00655500
    3) 300 + 5位数字：30045917、30055739

  其他约束：
  - 只检查 diff 新增行（删除行/上下文行不检查，避免对"正在删除账号"的变更误报）
  - 行级豁免: 新增行中包含 "wordstool:ignore" 的行被跳过（标记复用 common.IGNORE_MARKER）
  - 纯 8 位数字可能命中常量等，可通过 WORDSTOOL_W3_BARE_DIGITS=0
    关闭纯数字匹配

W3 组件（本脚本内置）。其余公共能力（退出码 / 多 PR 编排 / API 客户端 / 报告渲染 /
脚本主流程）复用 common.py（main 的公共实现见 common.run_pr_check_script，
本脚本仅提供领域检查函数与 W3 开关闸门）。

用法：
  python3 account_info_check.py <PR链接(支持逗号分隔的多个)> [用户名] [--repo-root <本地仓库路径>]

  <PR链接>      GitCode PR 完整链接，支持 /pull/ 与 /merge_requests/ 两种形式，
                如 https://gitcode.com/namespace/project/pull/123
                多个链接用英文逗号分隔（各 PR 独立检查、独立回传报告）
                缺省时自动读取环境变量 pr_list（oh-cicd entry.py 无参调用场景）
  [用户名]      可选，内置默认用户 liangliang（传入其他用户名将告警并回退内置 Token）
  --repo-root   可选，被检查仓库的本地检出路径（账号检查不读词表，该参数仅做兼容）

W3 检查开关（环境变量）：
  WORDSTOOL_W3_CHECK=0        关闭账号信息检查(默认开启；关闭时直接通过)
  WORDSTOOL_W3_BARE_DIGITS=0  关闭纯数字账号匹配(默认开启)

退出码（统一约定，唯一定义处 common.py，与 entry.py 含义一致）：
  0 - 检查通过（未发现账号信息）
  1 - 不通过：任一 PR 检测到账号信息
  2 - 执行出错 / 输入问题（网络/配置/权限、PR 评论回传失败；
      以及输入违规，如 pr_list 未设置或同一仓库出现多个 PR）
  3 - 脚本内部错误（参数不合法等用法错误；未捕获异常兜底返回 3）

环境变量：
  WORDSTOOL_PR_COMMENT  置 0 时关闭 PR 评论回传（默认开启）
  GITCODE_TOKEN         GitCode Token（缺省使用内置默认用户 liangliang 的 Token）
  GITCODE_API_BASE      GitCode API 地址（默认 https://api.gitcode.com/api/v5）

适配: Jenkins 2.541.1 + GitCode API v5
"""
import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

# 支持脚本单独运行：把上级目录（common.py 所在处）加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import (
    PRRef, PRRequestError,
    EXIT_OK, EXIT_FAIL, EXIT_ERROR,
    GitCodePRClient, pr_comment_enabled, result_file_path,
    CheckHit, PRCheckOutcome, IGNORE_MARKER,
    print_report, render_pr_report, run_pr_check_script,
)

# ---------------- 日志配置 ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

SCRIPT_NAME = Path(__file__).name
CHECK_NAME = "账号信息检查"


# ---------------- W3 账号（华为工号）检查组件 ----------------
# 带前缀账号（须为独立单词）：小写 5 种 + 大写 WX；完整规则与示例见文件头「W3 账号检查规则」
W3_PREFIXED_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:[a-z](?:00\d{6}|60\d{6}|300\d{5}|wx\d{6,7})"
    r"|wx\d{6,7}"
    r"|WX\d{6,7})"
    r"(?![A-Za-z0-9_])",
)
# 纯数字账号（8 位独立数字；无 60 开头 7 位形态）：60/00/300 前缀限定可减少日期等误报
W3_BARE_DIGIT_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])(?:60\d{6}|00\d{6}|300\d{5})(?![A-Za-z0-9_])"
)

W3_CATEGORY = "w3account"  # 命中规则名：wordstool-w3account

W3_CHECK_ENABLED = os.getenv("WORDSTOOL_W3_CHECK", "1").strip() != "0"
W3_BARE_DIGITS_ENABLED = os.getenv("WORDSTOOL_W3_BARE_DIGITS", "1").strip() != "0"


def scan_w3_accounts(line: str) -> List[str]:
    """
    扫描单行文本中的 W3 账号（华为工号）
    :param line: 待检查的单行文本
    :return: 命中的账号列表（按出现位置排序，同行同账号去重）
    """
    matches = list(W3_PREFIXED_PATTERN.finditer(line))
    if W3_BARE_DIGITS_ENABLED:
        matches.extend(W3_BARE_DIGIT_PATTERN.finditer(line))
    # 按出现位置排序，保证输出顺序与行内出现顺序一致
    matches.sort(key=lambda m: m.start())

    accounts: List[str] = []
    seen = set()
    for m in matches:
        token = m.group(0)
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        accounts.append(token)
    return accounts


# ---------------- 检查编排（领域函数） ----------------
def scan_account_hits(changes) -> Tuple[List[CheckHit], int]:
    """
    逐文件检查 PR 源码修改新增行中的 W3 账号信息
    :param changes: PR 文件修改列表（PRFileDiff）
    :return: (账号命中列表, 实际检查的文件数)
    """
    hits: List[CheckHit] = []
    files_checked = 0

    for change in changes:
        # diff 超大未返回的文件无法检查，给出告警
        if change.too_large or not change.diff:
            logger.warning(f"文件「{change.filename}」无 diff 内容（二进制/超大文件），跳过检查")
            continue
        files_checked += 1

        logger.info(f"检查文件: {change.filename}（状态={change.status}, 新增 {len(change.added_lines)} 行）")
        for line_no, line_text in change.added_lines:
            # 行级豁免：包含 wordstool:ignore 的行跳过账号检查
            if IGNORE_MARKER in line_text:
                continue
            for account in scan_w3_accounts(line_text):
                hits.append(CheckHit(
                    category=W3_CATEGORY,
                    word=account,
                    matched_text=account,
                    line_text=line_text.strip(),
                    line_no=line_no,
                    filename=change.filename,
                ))

    return hits, files_checked


def check_one_pr(client: GitCodePRClient, pr: PRRef) -> PRCheckOutcome:
    """
    检查单个 PR：拉取 diff → 账号扫描 → 渲染报告 → 控制台输出 + 回传 PR 评论
    :return: 该 PR 的检查结果（rc: 0=通过 1=发现账号信息 2=执行出错；含合并评论所需明细）
    """
    start_ts = time.time()
    try:
        # 1. PR 详情与状态闸门（只检查 open 状态的 PR）
        detail = client.get_pr_detail(pr)
        state = detail.get("state", "unknown")
        if state != "open":
            logger.warning(f"PR {pr} 状态为「{state}」，非开放状态，跳过检查")
            return PRCheckOutcome(
                pr=pr, rc=EXIT_OK, note=f"状态 {state} 非开放，跳过检查",
                status="➖ 跳过", result=f"PR 状态 {state}（非开放），跳过账号检查",
                duration=time.time() - start_ts,
                checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                comment_worthy=False)

        # 2. 获取 PR 源码修改并逐文件检查新增行
        changes = client.get_pr_files(pr)
    except PRRequestError as e:
        logger.error(f"PR {pr} 数据拉取失败: {e}")
        return PRCheckOutcome(
            pr=pr, rc=EXIT_ERROR, note=str(e)[:100],
            status="🚫 执行出错", result=f"数据拉取失败: {str(e)[:60]}",
            duration=time.time() - start_ts,
            checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            comment_worthy=False)

    if not changes:
        logger.warning(f"PR {pr} 未包含任何文件修改, 检查通过")
    hits, files_checked = scan_account_hits(changes)
    duration = time.time() - start_ts
    checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 3. 渲染报告（总表格；命中明细渲染进结果列单元格内折叠块，控制台与 PR 评论共用同一份文本）
    if hits:
        status = "❌ 不通过"
        result = f"检测到账号信息 {len(hits)} 处，请整改后重新提交"
        rc = EXIT_FAIL
    else:
        status = "✅ 通过"
        result = "未发现账号信息"
        rc = EXIT_OK

    report = render_pr_report(
        CHECK_NAME, pr.url, status, result,
        files_checked=files_checked, hit_count=len(hits), duration=duration,
        hits=hits, hit_kind="account",
    )
    print_report(report, level="error" if hits else "info")

    # 4. 报告回传：entry 聚合模式下不单独回传（入口合并成一条评论）；
    #    独立运行时回传本检查的评论（检查结果评论化）
    note = ""
    if result_file_path() is None and pr_comment_enabled():
        try:
            note_id = client.post_pr_comment(pr, report)
            note = f"报告已回传 PR 评论(note_id={note_id})"
            logger.info(f"PR {pr} {note}")
        except PRRequestError as e:
            # 评论回传失败 → 结果送不到开发者眼前（失败构建日志不归档），视为执行出错
            logger.error(f"PR {pr} 报告回传失败: {e}")
            return PRCheckOutcome(
                pr=pr, rc=EXIT_ERROR, hits=len(hits), files=files_checked,
                note=f"报告回传失败: {str(e)[:80]}",
                status="🚫 执行出错", result=f"报告回传失败: {str(e)[:60]}",
                duration=duration, checked_at=checked_at, hit_details=hits)

    return PRCheckOutcome(
        pr=pr, rc=rc, hits=len(hits), files=files_checked, note=note,
        status=status, result=result, duration=duration, checked_at=checked_at,
        hit_details=hits)


def main() -> int:
    """主函数：逐 PR 独立执行账号信息检查并汇总退出码（公共主流程见 common.run_pr_check_script）"""
    # 账号检查总开关（便于 CI 灰度）
    if not W3_CHECK_ENABLED:
        logger.info("账号信息检查已关闭(WORDSTOOL_W3_CHECK=0)，直接通过")
        return EXIT_OK
    logger.info(
        "W3账号检查已开启(纯数字账号匹配=%s)",
        "开启" if W3_BARE_DIGITS_ENABLED else "关闭",
    )

    return run_pr_check_script(
        SCRIPT_NAME, CHECK_NAME,
        "（仅账号信息）",
        lambda client, repo_root: lambda pr: check_one_pr(client, pr),
        hit_kind="account")


if __name__ == "__main__":
    sys.exit(main())
