#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate_stats.py — 门禁运行数据回传（gate_run 事件 → hooks 接口服务）

职责: entry.py 汇总出门禁结论后，把本次运行的完整数据（结论/计数/输入原文/
配置快照/逐 PR 逐检查明细）组装成 JSON payload，POST 到中央接口服务:
    POST {PRCHECK_STATS_URL}   Authorization: Bearer {PRCHECK_STATS_TOKEN}
接口响应: {"accepted": true, "duplicate": bool, "run_id": "..."}
（duplicate=true 为同 run_id 重复上报，服务端按 run_id 幂等去重）

payload 结构（schema_version 1.0，event=gate_run；必填字段以接口服务端
jsonschema 校验为准，2026-12 实测探测确认）:
    {
      "schema_version": "1.0", "event": "gate_run", "run_id": "...",
      "started_at": "...", "finished_at": "...", "duration_ms": 1928,
      "entry_exit_code": 0,                    # 门禁退出码（0/1/2）
      "comment_post_failed": false,            # PR 评论回传是否失败
      "tool": { "name": "oh-cicd-prcheck",     # 固定标识（服务端枚举校验）
                "repo": "OpenHarmonyAI/oh-cicd", "commit": "..." },  # 规则变更归因必需
      "ci": { "system": "jenkins", "job": "...", "build_number": "...",
              "node": "...", "trigger": "...", "build_url": "..." },  # 回链 CI 日志
      "conclusion": "incomplete|failed|passed_with_warnings|passed",
      "counts":  { "total", "executed", "passed", "warned", "failed",
                   "broken", "skipped" },       # 与入口控制台汇总同源
      "inputs":  { "pr_list_raw": "...", "pr_file_paths_raw": "...",
                   "change_info_repos": [...], "workspace_root": "..." },
      "config":  { "timeout_default_s": 300, "timeout_overrides": {},
                   "pr_comment_enabled": true, "w3_check_enabled": true,
                   "w3_bare_digits_enabled": true },
      "prs": [{
        "pr": { "url", "owner", "repo", "pr_id" },
        "conclusion": "...",                    # 该 PR 的检查结论（优先级同顶层）
        "comment": { "posted", "note_id", "error" },
        "detail": { "comment_body": "..." } | null,   # 已回传评论的原文（服务端自由结构）
        "checks": [{
          "check_name": "账号信息检查",           # 中央用检查名 / 仓声明用 仓:检查id
          "check_type": "central|repo_declared",
          # 中央检查独有: script(文件名) / hit_kind(word|account)
          # 仓声明独有: repo_key / check_id / mode / decl_source / violations_total
          "status": "passed|failed|warned|broken|skipped",
          "executed": true|false|null,          # 三态: 真实执行/未能执行/有意跳过
          "warning": false,                     # 是否告警命中（不拦截）
          "rc": 1,                              # 原始退出码（2=输入/网络 vs 3=内部错误；
                                               # 超时/启动失败等无退出码时为 null，看 error_kind）
          "hits": 2, "files_checked": 3, "checked_at": "...",   # 仓声明检查为 null
          "error_kind": "timeout|crash|input_error|internal_error|...",
          "hit_details": [{ "rule", "category", "word", "matched_text",
                            "line_text", "line_no", "filename" }],
          "violations": ["- item1", ...],       # 仓声明违规全量（不截断 20 条）
          "raw_output": "...",                  # 命令完整 stdout（64KB 上限）
          "raw_output_truncated": false,
          "note": "...", "result": "...", "duration_ms": 123,
        }]
      }]
    }

口径约定（与入口控制台汇总一致，前端按 checks[].status 聚合计数）:
    - 中央检查对非开放 PR 的「➖ 跳过」按 **passed** 计（脚本真实执行、退出码 0，
      入口按通过计；跳过原因在 result/note 文本中），保证 prs 明细与 counts 同口径
    - "skipped" 仅用于仓声明 paths 未命中（检查与本次运行无关，executed=null）

数据映射:
    - 中央检查逐 PR 结果 ← 各检查脚本落盘的 PRCHECK_RESULT_FILE（PRCheckOutcome）；
      脚本崩溃/超时未落盘时合成 broken 条目（携带入口捕获的控制台输出）
    - 仓声明检查 ← dispatcher 结果 12 元组（含原始 rc、违规全量、完整输出、截断标志）
    - PR 集合 ← 环境变量 pr_list 解析，缺省回退结果文件中出现过的 PR
    - conclusion ← 入口退出码: 2→incomplete / 1→failed / 0+告警→passed_with_warnings / 0→passed
    - 无对应 PR 的仓声明检查（仓键与 PR 对不上）只计入 counts，不落 prs[]，
      与 PR 评论回传的既有约定一致（详见 entry.py post_combined_comments）

回传语义（重要）:
    - ⭐ 非阻塞: 回传是遥测通道，不是检查项——失败只打日志、不改门禁退出码，
      report_gate_run 兜底捕获一切异常（含 payload 组装/序列化），绝不上抛；
      entry.py 对本模块整体再套一层 try/except + 懒加载（模块缺失也不影响门禁）
      （PR 评论回传不同: 评论是开发者看到结果的唯一通道，失败算执行出错）
    - 429/5xx/网络失败自动重试 3 次（退避 1s/2s）; 4xx 立即失败不重试
    - requests 缺失时跳过并提示（与方法4~7 一致）

环境变量:
    PRCHECK_STATS_UPLOAD   置 0 关闭回传（默认开启）
    PRCHECK_STATS_URL      接口地址（默认 https://hooks.openharmonyhub.cn/openharmonyai-ci/v1/gate-runs）
    PRCHECK_STATS_TOKEN    Bearer Token（默认内置；仓库公开需评估泄露风险，同 GITCODE_TOKEN）
    PRCHECK_STATS_REPO_WHITELIST  上传仓库白名单（逗号分隔: owner/repo 全名、
                           裸仓库名或通配符如 OpenHarmonyAI/*；未设置=用内置缺省
                           白名单 DEFAULT_REPO_WHITELIST，当前仅 design-docs 灰度
                           试点；置 "*" 为全部上传）
    PRCHECK_RUN_ID         指定 run_id（缺省环境变量 BUILD_TAG 或 uuid4）
    PRCHECK_CI_*           覆盖 ci 元信息（SYSTEM/JOB/BUILD_URL/TRIGGER）
    PRCHECK_TOOL_REPO/COMMIT  覆盖 tool 元信息（缺省自动探测 git）

白名单语义（PRCHECK_STATS_REPO_WHITELIST / DEFAULT_REPO_WHITELIST）:
    - 环境变量未设置/为空 → 使用内置缺省白名单（当前仅 OpenHarmonyAI/design-docs，
      灰度试点：先只让 design-docs 上传，后续扩仓改 DEFAULT_REPO_WHITELIST 或在
      CI 注入环境变量即可，无需改代码；置 "*" 为全部上传）
    - 已设置 → 按环境变量，条目支持 owner/repo 全名、裸仓库名、fnmatch 通配符
    - payload 的 prs[] 只保留白名单仓库的 PR；一个都不命中、或本次运行无法
      归因到任何 PR 时跳过整次回传（宁漏勿泄）；counts/conclusion 仍为整次门禁
      的匿名计数，不含仓库身份；生效白名单（含缺省）记入 config.stats_repo_whitelist

用法（entry.py 内部调用，独立脚本仅作自检）:
    from gate_stats import report_gate_run
    report_gate_run(entries, script_runs, loaded, dispatcher_results,
                    comment_map, gate_rc, counts, started_at, duration_ms,
                    check_timeout, check_timeouts, comment_post_failed)
"""
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime
from fnmatch import fnmatch
from typing import Any, Dict, List, Optional, Tuple

from common import RAW_OUTPUT_LIMIT

# ---------------- 接口服务配置 ----------------
GATE_STATS_URL_ENV = "PRCHECK_STATS_URL"
GATE_STATS_TOKEN_ENV = "PRCHECK_STATS_TOKEN"
GATE_STATS_ENABLED_ENV = "PRCHECK_STATS_UPLOAD"
GATE_STATS_REPOS_ENV = "PRCHECK_STATS_REPO_WHITELIST"
RUN_ID_ENV = "PRCHECK_RUN_ID"
CI_BUILD_URL_ENV = "PRCHECK_CI_BUILD_URL"

DEFAULT_GATE_STATS_URL = "https://hooks.openharmonyhub.cn/openharmonyai-ci/v1/gate-runs"
DEFAULT_GATE_STATS_TOKEN = "0NGc7pYa9are1OGFW6be427Gj8wbAevw"

# 缺省上传白名单：环境变量 PRCHECK_STATS_REPO_WHITELIST 未设置时生效——
# 缺省 "*" 全部上传；需要收敛范围时在 CI 注入环境变量收紧
#（条目支持 owner/repo 全名、裸仓库名、通配符，见 repo_whitelist()）
DEFAULT_REPO_WHITELIST = ["*"]

UPLOAD_TIMEOUT = 30          # 单次请求超时（秒）
UPLOAD_ATTEMPTS = 3          # 429/5xx/网络失败重试次数
UPLOAD_BACKOFF = (1, 2)      # 重试退避（秒）
# 输入原文上限（pr_list/PR_FILE_PATHS 的 CI 注入原文，防极端超大）
INPUTS_RAW_LIMIT = 16 * 1024

SCHEMA_VERSION = "1.0"
GATE_EVENT = "gate_run"
TOOL_NAME = "oh-cicd-prcheck"                 # 服务端枚举校验的固定标识
DEFAULT_TOOL_REPO = "OpenHarmonyAI/oh-cicd"   # git remote 探测失败时的兜底


def stats_upload_enabled() -> bool:
    """门禁数据回传是否开启（环境变量 PRCHECK_STATS_UPLOAD=0 可关闭）"""
    return os.getenv(GATE_STATS_ENABLED_ENV, "1").strip() != "0"


def repo_whitelist() -> List[str]:
    """
    上传仓库白名单（生效值: 环境变量 PRCHECK_STATS_REPO_WHITELIST > 内置缺省白名单）

    条目支持三种写法（可混用）: owner/repo 全名（多级命名空间原样）、
    裸仓库名、fnmatch 通配符（如 OpenHarmonyAI/*、*）；置 "*" 为全部上传。
    环境变量未设置/为空 → DEFAULT_REPO_WHITELIST（缺省全部上传）。
    """
    raw = os.getenv(GATE_STATS_REPOS_ENV, "") or ""
    entries = [x.strip() for x in raw.split(",") if x.strip()]
    return entries or DEFAULT_REPO_WHITELIST


def repo_allowed(owner: str, repo: str, whitelist: List[str]) -> bool:
    """仓库是否命中白名单（owner/repo 全名、裸仓库名或通配符任一匹配）"""
    full = f"{owner}/{repo}"
    return any(fnmatch(full, entry) or fnmatch(repo, entry) for entry in whitelist)


def _clip(text: str, limit: int) -> str:
    """文本按上限裁剪（超限部分丢弃，payload 各字段共用）"""
    if text is None:
        return ""
    return text if len(text) <= limit else text[:limit]


def _env_text(name: str) -> str:
    """读环境变量原文并裁剪到输入上限"""
    return _clip(os.environ.get(name) or "", INPUTS_RAW_LIMIT)


def _git_head(repo_dir: str) -> str:
    """取 oh-cicd 自身的 HEAD commit（规则变更归因用）；无 git/非仓库时回退环境变量"""
    try:
        out = subprocess.run(
            ["git", "-C", repo_dir, "rev-parse", "HEAD"],
            capture_output=True, timeout=10,
        )
        if out.returncode == 0:
            return out.stdout.decode("utf-8", errors="replace").strip()
    except Exception:
        pass
    return (os.environ.get("PRCHECK_TOOL_COMMIT") or "").strip()


def _git_repo(repo_dir: str) -> str:
    """取 oh-cicd 的仓库全名（origin remote 解析 owner/name）；失败回退常量"""
    try:
        out = subprocess.run(
            ["git", "-C", repo_dir, "remote", "get-url", "origin"],
            capture_output=True, timeout=10,
        )
        if out.returncode == 0:
            url = out.stdout.decode("utf-8", errors="replace").strip()
            # ssh 形式 git@gitcode.com:owner/name.git 与 https 形式统一取 owner/name
            m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
            if m:
                return m.group(1)
    except Exception:
        pass
    return (os.environ.get("PRCHECK_TOOL_REPO") or DEFAULT_TOOL_REPO).strip()


def _run_id() -> str:
    """run_id: 环境变量 PRCHECK_RUN_ID > Jenkins BUILD_TAG > uuid4（服务端按其幂等去重）"""
    for name in (RUN_ID_ENV, "BUILD_TAG"):
        value = (os.getenv(name) or "").strip()
        if value:
            return value
    return uuid.uuid4().hex


def _detect_ci_system() -> str:
    """CI 系统识别（可被 PRCHECK_CI_SYSTEM 覆盖）"""
    for name in ("PRCHECK_CI_SYSTEM", "CI_SYSTEM"):
        value = (os.getenv(name) or "").strip()
        if value:
            return value
    if any(os.getenv(k) for k in ("JENKINS_HOME", "JENKINS_URL", "JOB_NAME")):
        return "jenkins"
    if os.getenv("GITLAB_CI"):
        return "gitlab"
    if os.getenv("GITHUB_ACTIONS"):
        return "github-actions"
    return "unknown"


def _ci_info() -> Dict[str, str]:
    """ci 元信息（回链日志与运行环境归因; Jenkins 标准变量自动识别）"""
    system = _detect_ci_system()
    build_url = next(
        (os.getenv(n, "").strip() for n in (CI_BUILD_URL_ENV, "BUILD_URL", "JENKINS_URL")
         if os.getenv(n, "").strip()),
        "")
    trigger = next(
        (os.getenv(n, "").strip() for n in ("PRCHECK_CI_TRIGGER", "BUILD_CAUSE") if os.getenv(n, "").strip()),
        "")
    if not trigger:
        trigger = "ci" if system != "unknown" else "manual"
    return {
        "system": system,
        "job": os.getenv("JOB_NAME", "").strip(),
        "build_number": os.getenv("BUILD_NUMBER", "").strip(),
        "node": os.getenv("NODE_NAME", "").strip(),
        "trigger": trigger,
        "build_url": build_url,
    }


def _workspace_root() -> str:
    """CI 工作区根目录（与 dispatcher 的解析约定一致）"""
    return os.path.abspath(os.environ.get("PRCHECK_WORKSPACE_ROOT", ".") or ".")


def _change_info_repos() -> List[str]:
    """CI 注入的仓库标识合集: PR_FILE_PATHS 键 + change_info.json 键（去重保序）"""
    repos: List[str] = []
    seen = set()

    raw_paths = os.environ.get("PR_FILE_PATHS", "")
    if raw_paths.strip():
        try:
            data = json.loads(raw_paths)
            if isinstance(data, dict):
                for key in data:
                    if key not in seen:
                        seen.add(key)
                        repos.append(str(key))
        except (ValueError, TypeError):
            pass

    try:
        with open("change_info.json", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key in data:
                if key not in seen:
                    seen.add(key)
                    repos.append(str(key))
    except Exception:
        pass
    return repos


# ---------------- 状态/错误归一映射 ----------------
def conclusion_of(gate_rc: int, warned: int) -> str:
    """
    门禁退出码 → 结论（优先级 incomplete > failed > passed_with_warnings > passed）
    2(门禁不完整) > 1(存在不通过) > 告警命中 > 0(全部通过)
    """
    if gate_rc == 2:
        return "incomplete"
    if gate_rc == 1:
        return "failed"
    if gate_rc == 4 or warned:
        return "passed_with_warnings"
    return "passed"


def _checks_conclusion(checks: List[Dict[str, Any]]) -> str:
    """单 PR 的检查集合 → 结论（优先级与顶层一致: incomplete > failed > warn > passed）"""
    states = {c["status"] for c in checks}
    if "broken" in states:
        return "incomplete"
    if "failed" in states:
        return "failed"
    if "warned" in states:
        return "passed_with_warnings"
    return "passed"


def _error_kind(rc, status: str = "") -> Optional[str]:
    """
    退出码/标记 → 错误归类（broken 检查的机器可读原因）
    :param rc: 原始退出码（int / "TIMEOUT"/"LAUNCH"/"MISSING" / None）
    :param status: 结果元组的状态文字（中央与仓声明共用兜底判别）
    """
    if rc == "TIMEOUT" or "超时" in status:
        return "timeout"
    if rc == "MISSING" or "脚本不存在" in status:
        return "missing_script"
    if rc == "LAUNCH" or "启动失败" in status:
        return "launch_error"
    if isinstance(rc, int) and rc < 0:
        return "crash"
    if rc == 2 or "跑不起来" in status:
        return "input_error"
    if rc == 3 or "内部错误" in status:
        return "internal_error"
    if "白名单" in status:
        return "command_rejected"
    if "声明" in status:
        return "invalid_declaration"
    return None


def _rc_payload(rc) -> Optional[int]:
    """退出码归一: int 原样（负数=被信号杀死也保留）；字符串标记无对应退出码 → null"""
    if isinstance(rc, int):
        return rc
    return None


def _row_status(status: str, executed, warning: bool) -> str:
    """入口结果行 → 语义状态（与 entry.py _bucket 同逻辑: skipped/broken 优先判）"""
    if executed is None:
        return "skipped"
    if executed is False:
        return "broken"
    if warning:
        return "warned"
    return "passed" if status == "通过" else "failed"


def _outcome_status(outcome) -> str:
    """
    检查脚本落盘的 PRCheckOutcome → 语义状态

    口径对齐入口汇总（前端按本字段聚合计数，必须与 counts 一致）:
    - "➖ 跳过"（如 PR 非开放、检查放行）且 rc==0 → "passed"——脚本真实执行、
      退出码 0，入口按「通过」计；跳过原因保留在 result/note 文本里
    - "skipped" 仅保留给仓声明 paths 未命中（检查与本次运行无关）
    """
    text = getattr(outcome, "status", "") or ""
    rc = getattr(outcome, "rc", 0)
    if "➖" in text or "跳过" in text:
        return "passed" if rc == 0 else "skipped"
    if rc == 4:
        return "warned"
    if rc == 1:
        return "failed"
    if rc in (2, 3):
        return "broken"
    return "passed"


def _hit_payloads(hits) -> List[Dict[str, Any]]:
    """CheckHit 列表 → 命中行原文（★排查修复的关键数据，不截断；含服务端必填全字段）"""
    out = []
    for h in hits or []:
        out.append({
            "rule": h.rule_name(),          # 限定名 wordstool-<category>（冗余便于检索）
            "category": h.category,
            "word": h.word,
            "matched_text": h.matched_text,
            "line_text": h.line_text,
            "line_no": h.line_no,
            "filename": h.filename,
        })
    return out


def _central_check_entry(check_name: str, script: str, hit_kind: str,
                          outcome, run_info: Optional[Dict],
                          fallback_at: str) -> Dict[str, Any]:
    """
    中央检查的单 PR 条目（字段面对齐前端展示: check_name/script/hit_kind 分列）

    :param check_name: 检查名（落盘结果的 check_name，如「账号信息检查」）
    :param script:    脚本文件名（如 account_info_check.py）
    :param hit_kind:  命中类型渲染（word / account）
    :param outcome:  PRCheckOutcome（脚本落盘还原）；None=脚本未产出该 PR 结果（崩溃/超时）
    :param run_info: 入口级运行信息 {"rc","ms","note","output"}（outcome 缺失时用其合成 broken 条目）
    :param fallback_at: 缺少真实检查时间时的兜底时间戳
    """
    if outcome is not None:
        state = _outcome_status(outcome)
        executed = None if state == "skipped" else (state != "broken")
        checked_at = (getattr(outcome, "checked_at", "") or "").strip() or fallback_at
        # 非开放 PR 的跳过（未拉取 diff）: 命中/文件数无意义 → null（前端不展示，
        # 与仓声明检查口径一致）；真实执行过的检查保留真实计数
        text = getattr(outcome, "status", "") or ""
        skipped_pr = ("➖" in text or "跳过" in text)
        return {
            "check_name": check_name,
            "check_type": "central",
            "script": script,
            "hit_kind": hit_kind,
            "status": state,
            "executed": executed,
            "warning": state == "warned",
            "rc": _rc_payload(getattr(outcome, "rc", None)),
            "hits": None if skipped_pr else int(getattr(outcome, "hits", 0) or 0),
            "files_checked": (None if skipped_pr
                             else int(getattr(outcome, "files", 0) or 0)),
            "checked_at": checked_at,
            "error_kind": _error_kind(getattr(outcome, "rc", None)) if state == "broken" else None,
            "hit_details": _hit_payloads(getattr(outcome, "hit_details", None)),
            "violations": [],
            "raw_output": "",
            "note": _clip(getattr(outcome, "note", "") or "", 2000),
            "result": _clip(getattr(outcome, "result", "") or "", 2000),
            "duration_ms": int((getattr(outcome, "duration", 0.0) or 0.0) * 1000),
        }
    # 脚本崩溃/超时未落盘 → 合成 broken 条目（入口捕获的控制台输出即崩溃现场）
    info = run_info or {}
    rc = info.get("rc")
    return {
        "check_name": check_name,
        "check_type": "central",
        "script": script,
        "hit_kind": hit_kind,
        "status": "broken",
        "executed": False,
        "warning": False,
        "rc": _rc_payload(rc),
        "hits": 0,
        "files_checked": 0,
        "checked_at": fallback_at,
        "error_kind": _error_kind(rc),
        "hit_details": [],
        "violations": [],
        "raw_output": _clip(info.get("output", ""), RAW_OUTPUT_LIMIT),
        "note": _clip(info.get("note", "") or "", 2000),
        "result": "脚本未产出检查报告（超时/崩溃，详见 CI 日志）",
        "duration_ms": int(info.get("ms", 0) or 0),
    }


def _declared_check_entry(row, fallback_at: str) -> Dict[str, Any]:
    """
    仓声明检查条目（dispatcher 结果 12 元组:
    name/status/executed/ms/note/warning/rc/violations/raw_output/mode/
    source/raw_output_truncated）

    仓声明检查无逐 PR 概念（按仓执行）: hits/files_checked 置 null（前端不展示），
    违规计数走 violations_total；result 用 note（违规摘要）或状态文字。
    """
    (name, status, executed, ms, note, warning, rc,
     violations, raw_output, mode, source, raw_output_truncated) = row
    state = _row_status(status, executed, warning)
    violations = list(violations or [])
    repo_key, _, check_id = name.partition(":")
    return {
        "check_name": name,
        "check_type": "repo_declared",
        "repo_key": repo_key,
        "check_id": check_id,
        "mode": mode,
        "decl_source": source,
        "status": state,
        "executed": executed,
        "warning": bool(warning),
        "rc": _rc_payload(rc),
        "hits": None,
        "files_checked": None,
        "checked_at": fallback_at,
        "error_kind": _error_kind(rc, status) if state == "broken" else None,
        "hit_details": [],
        "violations": [_clip(v, 4000) for v in violations],
        "violations_total": len(violations),
        "raw_output": _clip(raw_output or "", RAW_OUTPUT_LIMIT),
        # 截断标志取自裁剪点（dispatcher._clip_output）产生的真值，
        # 不从长度反推——「恰好等于上限（未截断）」与「截断后等于」无法区分
        "raw_output_truncated": bool(raw_output_truncated),
        "note": _clip(note or "", 2000),
        "result": _clip(note or status, 2000),
        "duration_ms": int(ms or 0),
    }


def _comment_payload(pr_url: str, comment_map: Dict[str, Dict]) -> Dict[str, Any]:
    """PR 评论回传信息: 已回传(带 note_id) / 回传失败(带错误) / 未回传(有意跳过或关闭)"""
    if pr_url in comment_map:
        info = comment_map[pr_url]
        return {
            "posted": bool(info.get("posted")),
            "note_id": str(info.get("note_id") or ""),
            "error": _clip(str(info.get("error") or ""), 2000),
        }
    return {"posted": False, "note_id": "", "error": ""}


def _detail_payload(pr_url: str, comment_map: Dict[str, Dict]) -> Optional[Dict[str, Any]]:
    """PR 详情对象（服务端自由结构）: 已回传评论时携带原文，便于服务端回放/审计"""
    info = comment_map.get(pr_url) or {}
    body = info.get("body") if info.get("posted") else None
    if body:
        return {"comment_body": _clip(body, RAW_OUTPUT_LIMIT)}
    return None


def _collect_pr_refs(loaded: Dict[str, Dict], whitelist: Optional[List[str]] = None) -> List:
    """
    PR 集合: pr_list 解析（权威顺序）∪ 结果文件中出现的 PR（缺省回退）；
    whitelist 非空时只保留命中白名单的 PR（未命中即被过滤，不进 payload）
    """
    prs = []
    seen = set()

    raw = os.environ.get("pr_list", "")
    if raw.strip():
        try:
            from common import parse_pr_refs
            for pr in parse_pr_refs(raw):
                if pr.url not in seen:
                    seen.add(pr.url)
                    prs.append(pr)
        except Exception:
            pass                                # pr_list 非法 → pr_list_raw 已留原文排查

    for data in loaded.values():
        for outcome in data.get("outcomes", []):
            pr = getattr(outcome, "pr", None)
            if pr is not None and pr.url not in seen:
                seen.add(pr.url)
                prs.append(pr)

    if whitelist:
        prs = [p for p in prs if repo_allowed(p.owner, p.repo, whitelist)]
    return prs


def _config_snapshot(check_timeout: int, check_timeouts: Dict[str, int]) -> Dict[str, Any]:
    """超时/开关快照（复现本次门禁运行的关键配置）"""
    return {
        "timeout_default_s": check_timeout,
        "timeout_overrides": dict(check_timeouts or {}),
        "pr_comment_enabled": os.getenv("WORDSTOOL_PR_COMMENT", "1").strip() != "0",
        "w3_check_enabled": os.getenv("WORDSTOOL_W3_CHECK", "1").strip() != "0",
        "w3_bare_digits_enabled": os.getenv("WORDSTOOL_W3_BARE_DIGITS", "1").strip() != "0",
        "stats_upload_enabled": stats_upload_enabled(),
        "stats_repo_whitelist": repo_whitelist(),
        "gitcode_api_base": os.getenv("GITCODE_API_BASE") or "https://api.gitcode.com/api/v5",
        "gitcode_verify_ssl": os.getenv("GITCODE_VERIFY_SSL", "1").strip() != "0",
    }


# ---------------- payload 组装 ----------------
def build_gate_run_payload(entries: List[Tuple[str, str]],
                           script_runs: Dict[str, Dict],
                           loaded: Dict[str, Dict],
                           dispatcher_results: List[tuple],
                           comment_map: Dict[str, Dict],
                           gate_rc: int,
                           counts: Dict[str, int],
                           started_at: float,
                           duration_ms: int,
                           check_timeout: int,
                           check_timeouts: Optional[Dict[str, int]] = None,
                           comment_post_failed: bool = False,
                           tool_commit: str = "") -> Dict[str, Any]:
    """
    组装 gate_run payload（结构见模块头，必填字段对齐服务端 jsonschema 校验）

    :param entries: CHECK_SCRIPTS 登记项 [(文件名, 功能说明)]
    :param script_runs: {文件名: {"rc","ms","note","output"}} 入口级中央检查运行信息
    :param loaded: {文件名: load_result_file 结果} 各脚本落盘的逐 PR 检查结果
    :param dispatcher_results: dispatcher 结果 12 元组列表
    :param comment_map: {PR链接: {"posted","note_id","error","body"}} PR 评论回传信息
    :param gate_rc: 门禁退出码（0/1/2）
    :param counts: 与入口控制台汇总同源的计数 {total/executed/passed/warned/failed/broken/skipped}
    :param started_at: 本次运行开始时刻（time.time()）
    :param duration_ms: 本次运行总耗时（毫秒）
    :param check_timeout: 生效的单脚本超时秒数
    :param check_timeouts: 个别脚本的超时覆盖表
    :param comment_post_failed: PR 评论回传是否存在失败
    :param tool_commit: oh-cicd 自身 commit（空串时内部自取）
    """
    tool_dir = os.path.dirname(os.path.abspath(__file__))
    finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # PR 集合（pr_list 优先，结果文件兜底；白名单过滤: 只保留命中仓库的 PR）
    whitelist = repo_whitelist()
    prs = _collect_pr_refs(loaded, whitelist)
    pr_entries = []
    for pr in prs:
        checks: List[Dict[str, Any]] = []
        # 1. 中央检查（登记顺序）: 有落盘结果用结果，无则合成 broken 条目
        for name, desc in entries:
            data = loaded.get(name)
            check_name = (data or {}).get("check_name") or desc or name
            outcome = None
            if data:
                outcome = next(
                    (o for o in data.get("outcomes", []) if o.pr.url == pr.url), None)
            checks.append(_central_check_entry(
                check_name, name, (data or {}).get("hit_kind", "word"),
                outcome, script_runs.get(name), finished_at))
        # 2. 仓声明检查: 仓键末段 == PR 仓库名（与评论回传同一映射约定）
        repo_name = pr.repo
        for row in dispatcher_results or []:
            row_repo = row[0].split(":", 1)[0].rsplit("/", 1)[-1]
            if row_repo == repo_name:
                checks.append(_declared_check_entry(row, finished_at))
        pr_entries.append({
            "pr": {"url": pr.url, "owner": pr.owner, "repo": pr.repo, "pr_id": pr.pr_id},
            "conclusion": _checks_conclusion(checks),
            "comment": _comment_payload(pr.url, comment_map),
            "detail": _detail_payload(pr.url, comment_map),
            "checks": checks,
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "event": GATE_EVENT,
        "run_id": _run_id(),
        "started_at": datetime.fromtimestamp(started_at).strftime("%Y-%m-%d %H:%M:%S"),
        "finished_at": finished_at,
        "duration_ms": int(duration_ms or 0),
        "entry_exit_code": int(gate_rc),
        "comment_post_failed": bool(comment_post_failed),
        "tool": {
            "name": TOOL_NAME,
            "repo": _git_repo(tool_dir),
            "commit": tool_commit or _git_head(tool_dir),
        },
        "ci": _ci_info(),
        "conclusion": conclusion_of(gate_rc, counts.get("warned", 0)),
        "counts": {
            "total": counts.get("total", 0),
            "executed": counts.get("executed", 0),
            "passed": counts.get("passed", 0),
            "warned": counts.get("warned", 0),
            "failed": counts.get("failed", 0),
            "broken": counts.get("broken", 0),
            "skipped": counts.get("skipped", 0),
        },
        "inputs": {
            "pr_list_raw": _env_text("pr_list"),
            "pr_file_paths_raw": _env_text("PR_FILE_PATHS"),
            "change_info_repos": _change_info_repos(),
            "workspace_root": _workspace_root(),
        },
        "config": _config_snapshot(check_timeout, check_timeouts or {}),
        "prs": pr_entries,
    }


# ---------------- 上传 ----------------
def _resolve_settings(url: Optional[str] = None,
                      token: Optional[str] = None) -> Tuple[str, str]:
    """
    接口地址 / Token，各自独立回退: 显式参数 > 环境变量 > 内置默认

    （不做成「都传才生效」——只传其一时丢弃另一个传入值会静默打到
    生产端点，曾是实际缺陷；参数逐个 `or` 回退保证独立覆盖语义）
    """
    url = (url or os.getenv(GATE_STATS_URL_ENV) or DEFAULT_GATE_STATS_URL).strip()
    token = (token or os.getenv(GATE_STATS_TOKEN_ENV) or DEFAULT_GATE_STATS_TOKEN).strip()
    return url, token


def upload_gate_run(payload: Dict[str, Any],
                    url: Optional[str] = None,
                    token: Optional[str] = None) -> Tuple[bool, str]:
    """
    POST payload 到接口服务（429/5xx/网络失败退避重试，4xx 立即失败）

    :return: (是否成功, 摘要信息——失败时含原因，供控制台提示)
    """
    url, token = _resolve_settings(url, token)
    try:
        import requests
    except ImportError as e:
        return False, f"requests 库未安装，跳过回传: {e}"

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    last_detail = ""
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        try:
            resp = requests.post(url, data=body, headers=headers, timeout=UPLOAD_TIMEOUT)
        except Exception as e:                      # 网络失败（连接/超时等）
            last_detail = f"网络失败: {e}"
            retryable = True
        else:
            if 200 <= resp.status_code < 300:
                detail = (resp.text or "").strip()[:200]
                return True, f"HTTP {resp.status_code}" + (f" {detail}" if detail else "")
            last_detail = f"HTTP {resp.status_code}: {(resp.text or '')[:200]}".rstrip()
            retryable = resp.status_code == 429 or resp.status_code >= 500
        if not retryable or attempt == UPLOAD_ATTEMPTS:
            break
        time.sleep(UPLOAD_BACKOFF[min(attempt - 1, len(UPLOAD_BACKOFF) - 1)])
    return False, last_detail


def report_gate_run(entries: List[Tuple[str, str]],
                     script_runs: Dict[str, Dict],
                     loaded: Dict[str, Dict],
                     dispatcher_results: List[tuple],
                     comment_map: Dict[str, Dict],
                     gate_rc: int,
                     counts: Dict[str, int],
                     started_at: float,
                     duration_ms: int,
                     check_timeout: int,
                     check_timeouts: Optional[Dict[str, int]] = None,
                     comment_post_failed: bool = False) -> bool:
    """
    组装并回传本次门禁运行数据（entry.py 汇总出口调用；⭐ 非阻塞）

    兜底语义: 除 KeyboardInterrupt/SystemExit 外的一切异常都在本函数内消化，
    绝不上抛影响门禁主流程——回传失败只打 ⚠️ 日志，不改门禁退出码。

    白名单（PRCHECK_STATS_REPO_WHITELIST）已设置且没有 PR 命中（含无法归因
    到任何 PR 的运行）时跳过整次回传，视为有意跳过（返回 True，不算失败）。

    :return: True=回传成功（或已关闭/白名单未命中跳过）；False=回传失败（仅日志告警）
    """
    if not stats_upload_enabled():
        print("  [gate_stats] 门禁数据回传: 已关闭（PRCHECK_STATS_UPLOAD=0）")
        return True

    payload = None
    try:
        payload = build_gate_run_payload(
            entries, script_runs, loaded, dispatcher_results, comment_map,
            gate_rc, counts, started_at, duration_ms, check_timeout,
            check_timeouts, comment_post_failed)
    except Exception as e:
        print(f"  [gate_stats] ⚠️ payload 组装异常（不影响门禁结论）: {e}")
        return False

    # 白名单已设置且无 PR 命中 → 跳过整次回传（宁漏勿泄；counts 不含仓库身份仍可上，
    # 但无法归因的运行倾向不上——见模块头「白名单语义」）
    if repo_whitelist() and not payload.get("prs"):
        print(f"  [gate_stats] 门禁数据回传: 未命中上传白名单仓库，跳过"
              f"（生效白名单: {', '.join(repo_whitelist())}；"
              f"可用 {GATE_STATS_REPOS_ENV} 调整，置 * 为全部上传）")
        return True

    try:
        url, _token = _resolve_settings()
        print(f"  [gate_stats] 回传门禁运行数据: run_id={payload['run_id']} "
              f"conclusion={payload['conclusion']} → {url}")
        ok, detail = upload_gate_run(payload)
        if ok:
            print(f"  [gate_stats] 回传成功: {detail}")
        else:
            print(f"  [gate_stats] ⚠️ 回传失败（不影响门禁结论）: {detail}")
        return ok
    except Exception as e:                       # 兜底: 序列化/网络等一切意外
        print(f"  [gate_stats] ⚠️ 回传异常（不影响门禁结论）: {e}")
        return False


if __name__ == "__main__":
    # 独立自检: 组装示例 payload 并可选实发（PRCHECK_STATS_DRYRUN=1 仅打印不发）
    print("=" * 62)
    print(" gate_stats 自检（正式回传由 entry.py 汇总出口触发）")
    print("=" * 62)
    _payload = {
        "schema_version": SCHEMA_VERSION, "event": GATE_EVENT, "run_id": _run_id(),
        "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "finished_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration_ms": 1234, "entry_exit_code": 0, "comment_post_failed": False,
        "tool": {"name": TOOL_NAME, "repo": _git_repo(os.path.dirname(os.path.abspath(__file__))),
                 "commit": _git_head(os.path.dirname(os.path.abspath(__file__)))},
        "ci": _ci_info(),
        "conclusion": "passed",
        "counts": {"total": 1, "executed": 1, "passed": 1, "warned": 0,
                   "failed": 0, "broken": 0, "skipped": 0},
        "inputs": {"pr_list_raw": _env_text("pr_list"),
                   "pr_file_paths_raw": _env_text("PR_FILE_PATHS"),
                   "change_info_repos": _change_info_repos(),
                   "workspace_root": _workspace_root()},
        "config": _config_snapshot(300, {}),
        "prs": [{"pr": {"url": "https://gitcode.com/demo/repo/pull/1", "owner": "demo",
                        "repo": "repo", "pr_id": "1"},
                 "conclusion": "passed",
                 "comment": {"posted": False, "note_id": "", "error": ""},
                 "detail": None,
                 "checks": [{"check_name": "示例检查", "check_type": "central",
                             "status": "passed", "executed": True, "warning": False,
                             "rc": 0, "hits": 0, "files_checked": 2,
                             "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                             "error_kind": None, "hit_details": [], "violations": [],
                             "raw_output": "", "note": "", "result": "ok",
                             "duration_ms": 12}]}],
    }
    print(json.dumps(_payload, ensure_ascii=False, indent=2))
    if os.getenv("PRCHECK_STATS_DRYRUN", "1").strip() == "0":
        ok, detail = upload_gate_run(_payload)
        print(f"  [gate_stats] 实发结果: {'成功' if ok else '失败'} {detail}")
    else:
        print("  [gate_stats] 干跑模式（PRCHECK_STATS_DRYRUN=0 实发）")
