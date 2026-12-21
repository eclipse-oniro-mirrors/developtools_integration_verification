#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dispatcher.py — 仓内声明式检查的中央分发器（pipeline-as-code）

配合 entry.py 使用：中央 CHECK_SCRIPTS（组织级全局检查，登记制）跑完后，
本模块对本次 PR 涉及的每个仓库探测其仓内声明 <仓>/.gitcode/ci/*.yaml|*.json，
按声明执行仓专属检查命令并汇总结果。对齐 GitHub Actions 自动发现
.github/workflows/ 的模式：.gitcode ≈ .github，仓内声明 ≈ workflow。

目录约定（业务仓侧，全部放在业务仓自己家里）:
    <仓>/.gitcode/
    ├── CODEOWNERS              # 强制审批人（声明变更的安全闸）
    ├── scripts/xxx.py          # 检查逻辑（≈ action 本体）
    └── ci/                     # ≈ .github/workflows/
        └── prcheck.yaml        # 声明: checks[].id/paths/command/timeout/mode

发现逻辑（运行时探测，无需在 oh-cicd 登记）:
    1. 仓标识来源 = 环境变量 PR_FILE_PATHS 的键 ∪ ./change_info.json 的键
       （两者都是 CI 注入、且以工作区相对路径组织，与工作区目录直接对应）
    2. 每个键视为 CI 工作区内的相对目录，探测 <键>/.gitcode/ci/
    3. 探测不到 → 静默跳过（无声明仓行为与现状完全一致）
    4. 声明文件按文件隔离：某个文件解析失败只影响该文件，不牵连同仓其他声明

声明 schema（.gitcode/ci/*.yaml，也支持 *.json 规避 PyYAML 依赖）:
    version: 1
    checks:
      - id: gate-config         # 检查标识，同仓内必须唯一
        paths: [".gitcode/**"]  # 触发范围 glob（fnmatch 语义，* 可跨 /）
        command: python3 .gitcode/scripts/validate.py ${CHANGED_PATHS}
        timeout: 120            # 秒，只能调小（实际上限=入口全局超时）
        mode: warn              # warn=命中仅告警 / strict=退出码计入门禁（缺省 warn）

执行语义:
    - 命令经 shlex 切分为 argv 列表执行（禁止 shell=True，从根上杜绝注入）
    - cwd = 该仓工作区目录（PR 合入态，"合入后会怎样"）
    - ${CHANGED_PATHS} 支持两种注入: argv 占位符展开为多个路径参数；
      环境变量 CHANGED_PATHS（换行分隔）始终注入
    - 超时 = min(声明值, 入口全局上限)，超时杀整个进程组（SIGTERM→SIGKILL）
    - 退出码: 0=通过 1=不通过 2=跑不起来 3=内部错误（与入口约定一致）
      mode=warn 时 exit 1 降级为告警；超时/崩溃/exit 2/3 一律算门禁不完整
    - 结果元组: (名称, 状态, executed, ms, note, warning, rc, violations,
                raw_output, mode, source, raw_output_truncated)
      executed: True=真实执行 / False=未能执行(broken) / None=有意跳过(paths未命中)
      rc: 原始退出码（int；TIMEOUT/LAUNCH 等标记除外）
      violations: 违规明细全量（"- " 条目不截断，供 gate_stats 回传中央服务）
      raw_output: 命令完整 stdout（64KB 上限，超时被杀时保留已产出部分）
      mode/source: 声明的 mode（warn/strict）与声明文件路径（回传展示用）
      raw_output_truncated: 输出是否被 64KB 裁剪（裁剪点产生，非长度反推）
    - 工作区根目录: 环境变量 PRCHECK_WORKSPACE_ROOT 可覆盖（缺省当前目录，
      与 change_info.json 的读取位置一致；仓键以工作区相对路径解析）

安全模型（声明可被执行的前提是能过以下全部校验）:
    - 解释器白名单: python3/python/bash/sh（裸名，不允许绝对路径或 /usr/bin/env）
    - 首参必须是 .gitcode/ 前缀的仓内相对路径（拒绝绝对路径与 .. 逃逸，
      resolve 后不得越出仓库目录）——网络型命令（curl/wget/ssh...）因此无法直接调用
    - 其余参数出现 shell 元字符(;|&`<>()$\\)即拒绝（${CHANGED_PATHS} 占位符除外）
    - secrets 隔离: GITCODE_TOKEN 及 *_TOKEN/_SECRET/_PASSWORD/_PASSWD/_KEY/
      _CREDENTIAL 后缀的环境变量不透传给仓声明命令（只记变量名，不回显值）
    - 声明文件本身的变更由各仓 .gitcode/CODEOWNERS 强制审批兜底
"""
import fnmatch
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from common import get_change_info, get_pr_file_paths, RAW_OUTPUT_LIMIT, PRInputError

# ---------------- 常量 ----------------
GITCODE_CI_DIR = ".gitcode/ci"
CHANGED_PATHS_PLACEHOLDER = "${CHANGED_PATHS}"
CHANGED_PATHS_ENV = "CHANGED_PATHS"
CHANGED_PATHS_FILE_ENV = "CHANGED_PATHS_FILE"
CHANGED_PATHS_MAX_ENV = 32768  # 超过 32KB 写临时文件，避免环境变量超 ARG_MAX


def _cleanup_changed_paths_tmp(env: dict) -> None:
    """清理 CHANGED_PATHS 临时文件"""
    path = env.get(CHANGED_PATHS_FILE_ENV, "")
    if path:
        try:
            os.unlink(path)
        except OSError:
            pass

ALLOWED_INTERPRETERS = {"python3", "python", "bash", "sh"}
ALLOWED_SCRIPT_PREFIXES = (".gitcode/",)
DEFAULT_MODE = "warn"
DEFAULT_TIMEOUT = 300
SCHEMA_VERSION = 1
FORBIDDEN_CHARS = ";|&`<>()$\n\\"
DECL_FILE_SUFFIXES = (".yaml", ".yml", ".json")
WORKSPACE_ROOT_ENV = "PRCHECK_WORKSPACE_ROOT"

# secrets 隔离（issue #3 §3.4: 「GITCODE_TOKEN 等由 CI 环境注入，不进仓、不回显」，
# 同样不透传给仓声明命令）：以下精确名与后缀命中的环境变量在执行前剔除
SENSITIVE_ENV_KEYS = {"GITCODE_TOKEN"}
SENSITIVE_ENV_SUFFIXES = ("_TOKEN", "_SECRET", "_PASSWORD", "_PASSWD", "_KEY", "_CREDENTIAL")


def _workspace_root() -> Path:
    """CI 工作区根目录: 环境变量 PRCHECK_WORKSPACE_ROOT > 当前目录（缺省，与
    change_info.json 的读取位置一致；仓键以工作区相对路径解析）"""
    return Path(os.environ.get(WORKSPACE_ROOT_ENV, ".") or ".").resolve()


def scrub_secrets(env: dict) -> List[str]:
    """
    就地剔除敏感环境变量，返回被剔除的变量名列表（仅名字，不回显值）

    - 精确名单: GITCODE_TOKEN
    - 后缀名单: *_TOKEN / *_SECRET / *_PASSWORD / *_PASSWD / *_KEY / *_CREDENTIAL
    """
    removed = [k for k in env
               if k in SENSITIVE_ENV_KEYS or k.endswith(SENSITIVE_ENV_SUFFIXES)]
    for k in removed:
        del env[k]
    return removed


@dataclass
class CheckDecl:
    """单条仓内声明检查（prcheck.yaml 的一个 checks[] 条目）"""
    repo_key: str            # 仓库标识（PR_FILE_PATHS / change_info.json 的键）
    repo_dir: Path           # 该仓在 CI 工作区的目录（命令的 cwd）
    source: str              # 声明文件相对路径（报告定位用）
    id: str                  # 检查标识
    paths: List[str]         # 触发范围 glob
    command: str             # 原始命令串
    timeout: int             # 声明超时秒数（实际执行取 min(声明值, 全局上限)）
    mode: str                # warn=命中仅告警 / strict=退出码计入门禁

    @property
    def name(self) -> str:
        return f"{self.repo_key}:{self.id}"


# ============================================================
# 1. 发现：收集仓标识 → 变更文件
# ============================================================
def gather_repo_inputs() -> Tuple[Dict[str, List[str]], List[str]]:
    """
    合并两个 CI 注入源的仓标识 → {repo_key: 该仓变更文件列表(去重保序)}

    - PR_FILE_PATHS: {类别: [文件...]}，类别即仓标识（如 design-docs）
    - change_info.json: {仓库路径: {...}}，键即仓标识（如 base/startup/appspawn）
    - 两个源都缺 → 返回空 dict（不视为 broken：dispatcher 是增强分支，缺输入只提示）
    - 某个源设置了但解析失败 → 记入 notes 提示（不中断探测另一个源）
    """
    repo_files: Dict[str, List[str]] = {}
    notes: List[str] = []

    try:
        for key, paths in get_pr_file_paths().items():
            bucket = repo_files.setdefault(key, [])
            for p in paths:
                if p not in bucket:
                    bucket.append(p)
    except PRInputError as e:
        if os.getenv("PR_FILE_PATHS") is not None:
            notes.append(f"PR_FILE_PATHS 已设置但解析失败，该源跳过: {e}")

    try:
        for key, rc in get_change_info().items():
            bucket = repo_files.setdefault(key, [])
            for p in rc.all_files():
                if p not in bucket:
                    bucket.append(p)
    except PRInputError as e:
        if Path("change_info.json").is_file() or os.getenv("CHANGE_INFO_PATH"):
            notes.append(f"change_info 解析失败，该源跳过: {e}")

    if not repo_files and not notes:
        notes.append("未检测到 PR_FILE_PATHS / change_info.json，无仓可探测，跳过仓声明检查")
    return repo_files, notes


# ============================================================
# 2. 声明加载与校验（按文件隔离，文件内错误一次报齐）
# ============================================================
def _load_decl_file(path: Path, repo_key: str,
                    repo_dir: Path) -> Tuple[List[CheckDecl], List[str]]:
    """
    解析单个声明文件 → (声明列表, 错误列表)

    - .json 用 json.load；.yaml/.yml 用 PyYAML（未安装则该文件 broken 并提示替代方案）
    - schema 校验: version=1 / checks 非空列表 / id 非空 / paths 非空字符串列表 /
      command 非空字符串 / timeout 正整数 / mode ∈ {warn, strict}
    - 错误聚合到一起返回（沿用本仓「一次报齐」约定），有错则该文件整体不执行
    """
    try:
        if path.suffix == ".json":
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        else:
            try:
                import yaml
            except ImportError:
                return [], [f"{path.name}: YAML 声明需要 PyYAML（pip install pyyaml），"
                            f"或改用 .json 声明文件"]
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
    except Exception as e:                                  # 解析失败（语法错误/编码等）
        return [], [f"{path.name}: 解析失败: {e}"]

    if not isinstance(data, dict):
        return [], [f"{path.name}: 顶层应为映射，实际 {type(data).__name__}"]

    version = data.get("version")
    if version != SCHEMA_VERSION:
        return [], [f"{path.name}: version 必须为 {SCHEMA_VERSION}，实际 {version!r}"]

    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        return [], [f"{path.name}: checks 必须为非空列表"]

    try:
        source = str(path.relative_to(repo_dir))
    except ValueError:
        source = str(path)

    decls: List[CheckDecl] = []
    errors: List[str] = []
    for i, item in enumerate(checks, 1):
        where = f"{path.name} checks[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: 应为映射，实际 {type(item).__name__}")
            continue

        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            errors.append(f"{where}: id 缺失或为空")
            continue
        cid = cid.strip()
        where = f"{where}[{cid}]"

        # 各字段校验错误一次报齐（本仓约定），全部合法才生成声明
        bad: List[str] = []

        paths = item.get("paths")
        if (not isinstance(paths, list) or not paths
                or not all(isinstance(p, str) and p.strip() for p in paths)):
            bad.append("paths 必须为非空字符串列表")

        command = item.get("command")
        if not isinstance(command, str) or not command.strip():
            bad.append("command 缺失或为空")

        timeout = item.get("timeout", DEFAULT_TIMEOUT)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
            bad.append(f"timeout 应为正整数秒数，实际 {timeout!r}")

        mode = item.get("mode", DEFAULT_MODE)
        if mode not in ("warn", "strict"):
            bad.append(f"mode 只能是 warn/strict，实际 {mode!r}")

        if bad:
            errors.extend(f"{where}: {msg}" for msg in bad)
            continue

        decls.append(CheckDecl(
            repo_key=repo_key, repo_dir=repo_dir, source=source, id=cid,
            paths=[p.strip() for p in paths], command=command.strip(),
            timeout=timeout, mode=mode,
        ))
    return decls, errors


def paths_match(patterns: List[str], changed: List[str]) -> bool:
    """任一 glob 命中任一变更文件即 True（fnmatch 语义，* 可跨 /）"""
    for f in changed:
        for pat in patterns:
            if fnmatch.fnmatch(f, pat):
                return True
    return False


# ============================================================
# 3. 命令白名单校验（安全模型）
# ============================================================
def validate_command(command: str, repo_dir: Path) -> Tuple[Optional[List[str]], str]:
    """
    校验声明命令，返回 (argv 模板, 错误信息)；校验通过时错误信息为空串。

    argv 模板中 ${CHANGED_PATHS} 占位符原样保留，执行时再展开。
    规则（见模块头「安全模型」）:
      - tokens[0] ∈ 解释器白名单（裸名）
      - tokens[1] 必须是 .gitcode/ 前缀的仓内相对路径，无 ..，resolve 后不越出仓库
      - tokens[1:] 出现 shell 元字符即拒绝（占位符除外）
    """
    try:
        tokens = shlex.split(command)
    except ValueError as e:
        return None, f"命令无法解析: {e}"

    if len(tokens) < 2:
        return None, "command 至少需要「解释器 + 脚本路径」，如: python3 .gitcode/scripts/x.py"

    interp = tokens[0]
    if interp not in ALLOWED_INTERPRETERS:
        return None, f"解释器「{interp}」不在白名单 {sorted(ALLOWED_INTERPRETERS)}"

    script = tokens[1]
    sp = Path(script)
    if sp.is_absolute():
        return None, f"脚本路径必须是仓内相对路径: {script}"
    if ".." in sp.parts:
        return None, f"脚本路径不允许包含 ..: {script}"
    if not script.startswith(ALLOWED_SCRIPT_PREFIXES):
        return None, (f"脚本路径必须位于 {' 或 '.join(ALLOWED_SCRIPT_PREFIXES)} 下: "
                      f"{script}（安全白名单，防止任意命令执行）")
    resolved = (repo_dir / sp).resolve()
    root = repo_dir.resolve()
    if resolved != root and root not in resolved.parents:
        return None, f"脚本路径越界（resolve 后不在仓库目录内）: {script}"

    for tok in tokens[1:]:
        if tok == CHANGED_PATHS_PLACEHOLDER:
            continue
        bad = set(FORBIDDEN_CHARS) & set(tok)
        if bad:
            return None, f"参数含禁止字符 {''.join(sorted(bad))}: {tok!r}"
    return tokens, ""


# ============================================================
# 4. 执行（复用 entry.py 的超时/进程组击杀语义）
# ============================================================
def _ms(t0: float) -> int:
    return int((time.monotonic() - t0) * 1000)


def kill_group(proc, grace: float = 3.0):
    """杀整个进程组（与 entry.py 同语义；检查脚本可能派生子进程）"""
    if proc.poll() is not None:
        return
    if os.name == "posix":
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(os.getpgid(proc.pid), sig)
            except OSError:
                break
            try:
                proc.wait(timeout=grace)
                return
            except subprocess.TimeoutExpired:
                continue
    else:
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=grace + 5)
        except Exception:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _echo_declared_output(text: str) -> None:
    """仓声明命令输出**全量**透出到控制台——CI 日志即完整信息，不做截断
    （PR 评论折叠块的「…(其余 N 条，见 CI 日志)」指引的就是这里）"""
    for ln in text.splitlines():
        print(f"    {ln}")


def _fail_detail(text: str, limit: int = 60000, max_items: int = 20) -> str:
    """
    从仓声明命令输出提取违规明细（失败/warn 时作为 note → PR 评论结果列）

    - PR 评论折叠块只呈现前 20 条（防止评论过长）；超出部分以
      「…(其余 N 条，见 CI 日志)」收尾指引——完整输出已由
      _echo_declared_output 全量透出 CI 日志
    - 单条长度兜底 60000 字符（防极端超长输出撑爆 PR 评论长度限制）
    - 无 "- " 条目时回退取 [FAIL] 行或末行
    - note 由渲染端（common.clip_result_cell）在超限时折叠为单元格内「详情」
    """
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    items = [ln.strip() for ln in lines if ln.lstrip().startswith("- ")]
    if not items:
        fails = [ln.strip() for ln in lines if "[FAIL" in ln]
        items = fails or [lines[-1].strip()]
    out: List[str] = []
    total = 0
    for i, item in enumerate(items):
        if len(out) >= max_items or total + len(item) + 1 > limit:
            out.append(f"…(其余 {len(items) - i} 条，见 CI 日志)")
            break
        out.append(item)
        total += len(item) + 1
    return "\n".join(out)


def _all_violation_items(text: str) -> List[str]:
    """
    提取全部违规条目（"- " 开头，不截断 20 条/长度，供 gate_stats 回传中央服务）

    与 _fail_detail 的差异: 无条数/长度上限、不做 [FAIL]/末行回退——
    违规（violations）语义严格: 只收"- "条目；其余诊断信息走 raw_output。
    """
    return [ln.strip() for ln in (text or "").splitlines()
            if ln.strip() and ln.lstrip().startswith("- ")]


def _clip_output(text: str) -> Tuple[str, bool]:
    """
    命令输出裁剪到 raw_output 上限，返回 (裁剪后文本, 是否截断)

    截断标志必须在裁剪点产生并随数据传递——消费端从长度反推无法区分
    「恰好等于上限（未截断）」与「截断后等于上限」两种情形。
    """
    if len(text) <= RAW_OUTPUT_LIMIT:
        return text, False
    return text[:RAW_OUTPUT_LIMIT], True


def run_declared(decl: CheckDecl, tokens: List[str], changed: List[str],
                 timeout_cap: int) -> Tuple[object, int, str, str, bool]:
    """
    执行单条声明检查，返回 (退出码或标记, 耗时ms, 备注, 命令输出原文, 输出是否截断)

    - cwd = 该仓工作区目录；${CHANGED_PATHS} 展开为多个 argv 参数
    - 环境变量 CHANGED_PATHS（换行分隔）与声明元信息同时注入，供脚本自取
    - 超时 = min(声明值, 全局上限)，超时杀整个进程组
    - 输出捕获后透出控制台（CI 日志可追溯——超时被杀的部分输出同样透出，
      兑现「CI 日志即完整信息」承诺）；失败/warn 时提取违规明细
      作为备注（随 entry 合并评论呈现到 PR，超长部分折叠为「详情」）
    - 第 4/5 个返回值为命令 stdout 原文（含 stderr 合流，64KB 上限）与其
      截断标志——超时被杀时保留已产出部分，gate_stats 回传中央服务的数据源
    """
    script = tokens[1]
    if not (decl.repo_dir / script).is_file():
        return "LAUNCH", 0, f"声明脚本不存在: {script}", "", False

    argv: List[str] = []
    for t in tokens:
        if t == CHANGED_PATHS_PLACEHOLDER:
            argv.extend(changed)
        else:
            argv.append(t)

    timeout = min(decl.timeout, timeout_cap)
    env = dict(os.environ)
    removed = scrub_secrets(env)
    if removed:
        print("  [dispatcher] 已隔离敏感环境变量(不透传给仓声明命令): "
              + ", ".join(sorted(removed)))
    changed_text = "\n".join(changed)
    env[CHANGED_PATHS_FILE_ENV] = ""
    if len(changed_text) > CHANGED_PATHS_MAX_ENV:
        fd, tmp_path = tempfile.mkstemp(suffix=".txt", prefix="prcheck_paths_")
        with os.fdopen(fd, "w") as fh:
            fh.write(changed_text)
        env[CHANGED_PATHS_FILE_ENV] = tmp_path
    else:
        env[CHANGED_PATHS_ENV] = changed_text
    env["PRCHECK_DECL_REPO"] = decl.repo_key

    env["PRCHECK_DECL_ID"] = decl.id
    env["PRCHECK_DECL_MODE"] = decl.mode
    env["PRCHECK_DECL_SOURCE"] = decl.source
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # 子进程输出不缓冲: 超时被杀时已产出输出不因块缓冲丢失（raw_output 留存现场）
    env.setdefault("PYTHONUNBUFFERED", "1")

    kw = {"cwd": str(decl.repo_dir), "env": env,
          "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    if os.name == "posix":
        kw["start_new_session"] = True               # 新进程组，超时才能整组杀

    sys.stdout.flush()
    sys.stderr.flush()
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(argv, **kw)
    except OSError as e:
        _cleanup_changed_paths_tmp(env)
        return "LAUNCH", _ms(t0), f"启动失败: {e}", "", False
    out = b""
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        try:
            out, _ = proc.communicate(timeout=5)     # 被杀前已产出部分一并保留
        except Exception:
            pass
        _cleanup_changed_paths_tmp(env)
        text = (out or b"").decode("utf-8", errors="replace")
        _echo_declared_output(text)                    # 超时被杀前的部分输出同样全量透出 CI 日志
        return ("TIMEOUT", _ms(t0), f"超过 {timeout}s 被杀") + _clip_output(text)
    except KeyboardInterrupt:
        kill_group(proc)
        _cleanup_changed_paths_tmp(env)
        raise
    _cleanup_changed_paths_tmp(env)
    # 输出透出到控制台（CI 日志可追溯）+ 失败时提取违规明细进 note（→ PR 评论）
    text = (out or b"").decode("utf-8", errors="replace")
    _echo_declared_output(text)
    note = "" if proc.returncode == 0 else _fail_detail(text)
    return (proc.returncode, _ms(t0), note) + _clip_output(text)


def _result(decl: CheckDecl, rc, ms: int, note: str = "",
            raw_output: str = "", raw_output_truncated: bool = False) -> tuple:
    """
    把子进程退出码映射为 entry.py 结果元组（12 元组，末 6 项供 gate_stats 回传）

    (名称, 状态, executed, ms, note, warning, rc, violations, raw_output,
     mode, source, raw_output_truncated)
    - rc: 原始退出码（int 或 TIMEOUT/LAUNCH 标记；规则变更归因与错误分类用）
    - violations: 失败/warn 时输出中的全部"- "违规条目（不截断；通过时为空）
    - raw_output: 命令 stdout 原文（调用方已按 64KB 裁剪）
    - raw_output_truncated: 输出是否被裁剪（裁剪点产生，非长度反推）
    - mode/source: 声明的 mode（warn/strict）与声明文件相对路径（前端展示用）
    """
    name = decl.name
    violations = _all_violation_items(raw_output) if rc not in (0,) else []
    tail = (rc, violations, raw_output, decl.mode, decl.source, raw_output_truncated)
    if rc == 0:
        return (name, "通过", True, ms, note, False) + tail
    if rc == 1:
        warning = (decl.mode == "warn")
        status = "不通过(warn仅告警)" if warning else "不通过"
        return (name, status, True, ms, note, warning) + tail
    if rc == 2:
        return (name, "跑不起来(输入/网络/依赖)", False, ms, note, False) + tail
    if rc == 3:
        return (name, "脚本内部错误", False, ms, note, False) + tail
    if rc == "TIMEOUT":
        return (name, "超时被杀", False, ms, note, False) + tail
    if rc == "LAUNCH":
        return (name, "启动失败", False, ms, note, False) + tail
    if isinstance(rc, int) and rc < 0:
        return (name, f"崩溃(被信号{-rc}杀死)", False, ms, note, False) + tail
    return (name, f"异常(退出码{rc})", False, ms, note, False) + tail


# ============================================================
# 5. 主流程
# ============================================================
def dispatch(timeout_cap: int = DEFAULT_TIMEOUT) -> List[tuple]:
    """
    探测并执行所有仓声明检查，返回 entry.py 格式的结果元组列表（12 元组，
    末 6 项 rc/violations/raw_output/mode/source/raw_output_truncated
    供 gate_stats 回传中央服务）。

    顺序: 收集仓标识 → 逐仓探测 .gitcode/ci/ → 逐文件加载校验（文件隔离）
          → paths 过滤 → 白名单校验 → 执行 → 退出码映射
    某个仓/文件/检查出问题不影响其他（与 entry.py「失败不中断」一致）。
    """
    results: List[tuple] = []
    repo_files, notes = gather_repo_inputs()
    for note in notes:
        print(f"  [dispatcher] {note}")

    for repo_key, changed in repo_files.items():
        repo_dir = _workspace_root() / repo_key
        if not repo_dir.is_dir():
            print(f"  [dispatcher] 提示: 工作区未找到仓库目录「{repo_key}」，跳过探测")
            continue

        ci_dir = repo_dir / GITCODE_CI_DIR
        if not ci_dir.is_dir():
            continue                                # 无声明 → 静默跳过（现状行为）

        decl_files = sorted(
            p for p in ci_dir.iterdir()
            if p.is_file() and p.suffix in DECL_FILE_SUFFIXES and not p.name.startswith(".")
        )
        if not decl_files:
            print(f"  [dispatcher] 提示: {repo_key} 有 {GITCODE_CI_DIR}/ 但无声明文件(.yaml/.json)")
            continue

        print(f"  [dispatcher] 发现仓声明: {repo_key} "
              f"({', '.join(p.name for p in decl_files)})")

        seen_ids = set()
        for f in decl_files:
            decls, errors = _load_decl_file(f, repo_key, repo_dir)
            if errors:
                for e in errors:
                    print(f"  [dispatcher] 声明错误: {e}")
                results.append((f"{repo_key}:{f.name}", "声明文件解析失败",
                                False, 0, "; ".join(errors)[:100], False, None, [], "",
                                None, f.name, False))
                continue                            # 文件隔离：坏文件不牵连其他文件

            for d in decls:
                if d.id in seen_ids:
                    msg = f"id「{d.id}」在同仓声明中重复"
                    print(f"  [dispatcher] 声明错误: {d.source} {msg}")
                    results.append((d.name, "声明id重复", False, 0, msg, False,
                                    None, [], "", d.mode, d.source, False))
                    continue
                seen_ids.add(d.id)

                if not paths_match(d.paths, changed):
                    print(f"  [dispatcher] {d.name} paths 未命中变更文件，跳过")
                    results.append((d.name, "跳过(paths未命中)", None, 0, "", False,
                                    None, [], "", d.mode, d.source, False))
                    continue

                tokens, err = validate_command(d.command, repo_dir)
                if err:
                    print(f"  [dispatcher] 拒绝执行 {d.name}: {err}")
                    results.append((d.name, "命令被白名单拒绝", False, 0, err[:100],
                                    False, None, [], "", d.mode, d.source, False))
                    continue

                print(f"  [dispatcher] 执行 {d.name} "
                      f"(mode={d.mode}, 超时 {min(d.timeout, timeout_cap)}s, cwd={repo_key})")
                rc, ms, note, raw_output, raw_truncated = run_declared(
                    d, tokens, changed, timeout_cap)
                results.append(_result(d, rc, ms, note, raw_output, raw_truncated))
                status = results[-1][1]
                # note 可能多行（完整违规明细），控制台只显示首行——
                # 完整输出已在上方透出，多行明细进 PR 评论折叠块
                brief = (note.splitlines() or [""])[0] if note else ""
                if note and "\n" in note:
                    brief += " …(其余明细见上方输出)"
                print(f"  [dispatcher] {d.name} → {status}  [{ms}ms]"
                      + (f"  {brief}" if brief else ""))

    return results


if __name__ == "__main__":
    # 独立自检: 在 CI 工作区根目录直接运行，观察仓声明检查的探测与执行
    logging_note = "（独立运行模式；正式门禁请走 entry.py）"
    print("=" * 62)
    print(f" dispatcher 自检 {logging_note}")
    print(f" 声明目录约定: <仓>/{GITCODE_CI_DIR}/*.{{{','.join(DECL_FILE_SUFFIXES[::2])}}}")
    print("=" * 62)
    _t0 = time.monotonic()
    _results = dispatch(timeout_cap=DEFAULT_TIMEOUT)
    _broken = [r for r in _results if r[2] is False]
    _failed = [r for r in _results if r[2] is True and r[1] != "通过" and not r[5]]
    _warned = [r for r in _results if r[2] is True and r[1] != "通过" and r[5]]
    print(f"\n dispatcher 结果: {len(_results)} 项 | 不通过 {len(_failed)} | "
          f"告警 {len(_warned)} | 未能执行 {len(_broken)} | 耗时 {_ms(_t0)}ms")
    sys.exit(2 if _broken else (1 if _failed else 0))
