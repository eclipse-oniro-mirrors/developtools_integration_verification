#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
entry.py — 入口脚本：统一调用各检查脚本并汇总结果

用法（无任何参数）:
    python3 entry.py

检查脚本接入约定:
  1. 脚本放在 checks/ 目录下，并在下方 CHECK_SCRIPTS 列表中登记，两种写法可混用：
        "文件名.py"                不标注功能说明，汇总中只显示文件名
        ("文件名.py", "功能说明")   汇总展示为「功能说明 文件名」，一眼可读
     （dispatcher 的仓内检查无登记处，只显示原名，不受影响）
  2. 调用时【不带任何参数】——所有输入一律从环境变量 / change_info.json 获取
     （用 common.py 的方法1~7 获取，见 README.md）
  3. 退出码（统一约定，唯一定义处 common.py，与各检查脚本含义一致）:
        0 = 通过
        1 = 不通过（检查命中拦截项，如账号信息）
        2 = 执行出错 / 输入问题（网络/配置/权限等执行失败；输入缺失/输入违规，
             如 pr_list 未设置或同一仓库出现多个 PR）
        3 = 脚本内部错误（含用法错误/参数不合法）
        4 = 告警（命中但不拦截，如仓声明 mode=warn 命中；门禁仍算通过，汇总中呈现为 ⚠️）
     **只用 0/1 完全兼容**，老脚本不用改。但建议区分出 2：否则
     「CI 没把 pr_list 传对」和「代码真有问题」在门禁上长得一模一样，
     开发者会去查一个根本不存在的代码问题。
     ⚠️ 未捕获异常时 Python 的退出码也是 1，会被当成「不通过」。
        所以请自己 try/except 兜住，异常时 return 3。
  4. 报告直接打印到控制台即可，入口脚本会原样透出；
     入口运行时各脚本把结果落盘，由入口把**中央检查 + dispatcher 仓声明检查**
     全部合并成每个 PR 一条评论回传（总表格每检查一行——命中明细渲染进结果列
     单元格内折叠块——+ 检查总结，检查结果评论化）；检查脚本独立运行时则各自
     回传单检查评论

入口脚本行为:
  - 按登记顺序逐个执行，某脚本失败/异常**不影响**后续脚本
  - ⭐ 每个脚本有超时上限，超时杀掉**整个进程组**（含它派生的子进程）；
    运行中捕获各脚本的控制台输出（边透出边留存，64KB 上限）
  - 自动把上级目录加进 PYTHONPATH，检查脚本内可直接 import common
  - 中央检查跑完后，dispatcher 自动探测本次 PR 涉及仓库的 .gitcode/ci/
    声明并执行仓专属检查（发现逻辑与声明 schema 见 README「仓内声明检查」）
  - 结果聚合完成后，把本次门禁运行数据（结论/计数/逐 PR 逐检查明细/输入原文/
    配置快照）经 gate_stats.py 回传中央接口服务（⭐ 非阻塞：回传失败只打日志，
    不改门禁退出码；PRCHECK_STATS_UPLOAD=0 可关闭）
  - 退出码:
        0 = 全部通过
        1 = 存在不通过
        2 = 存在未能执行的脚本（超时/崩溃/不存在/exit 2/exit 3）
    2 的优先级高于 1：「门禁没跑完整」比「门禁跑出了失败」更紧急。
    两者都是非 0，CI 一样会红。
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

# 退出码常量统一从 common.py 导入（唯一定义处，与各检查脚本共用，保证含义一致）
from common import (
    EXIT_OK, EXIT_FAIL, EXIT_ERROR, EXIT_WARN,
    RESULT_FILE_ENV, RAW_OUTPUT_LIMIT, GitCodePRClient, PRRequestError,
    load_result_file, pr_comment_enabled, render_combined_pr_report,
)

ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = ROOT / "checks"

# ============ 检查脚本登记处 ============
# 新接入的检查脚本在这里加一行，按列表顺序执行（脚本放在 checks/ 目录下）
# 登记写法，两种（可混用）:
#   "文件名.py"                不标注功能说明，汇总中只显示文件名
#   ("文件名.py", "功能说明")   汇总展示为「功能说明 文件名」，一眼可读
#   （dispatcher 的仓内检查无登记处，只显示原名，不受影响）
CHECK_SCRIPTS = [
    # "example_check.py",
    ("account_info_check.py", "账号信息检查"),
]
# =======================================


def parse_registration(entry):
    """
    登记项归一化：兼容两种写法（CHECK_SCRIPTS 登记处约定）
    :param entry: "文件名.py" 或 ("文件名.py", "功能说明")
    :return: (文件名, 功能说明)——纯字符串登记的功能说明为空串
    :raises ValueError: 登记项格式不合法（启动时即报错，绝不静默跳过）
    """
    if isinstance(entry, str) and entry.strip():
        return entry.strip(), ""
    if (isinstance(entry, (tuple, list)) and len(entry) == 2
            and isinstance(entry[0], str) and entry[0].strip()):
        return entry[0].strip(), str(entry[1] or "").strip()
    raise ValueError(
        f'CHECK_SCRIPTS 登记项不合法: {entry!r}'
        f'（应为 "文件名.py" 或 ("文件名.py", "功能说明")）')


def registered_scripts():
    """全部登记项归一为 (文件名, 功能说明) 列表（格式校验，坏登记抛 ValueError）"""
    return [parse_registration(entry) for entry in CHECK_SCRIPTS]


def display_name(name, desc):
    """汇总展示名：有功能说明时展示为「功能说明 文件名」，否则只显示文件名"""
    return f"{desc} {name}" if desc else name

# ============ 超时（秒）============
# ⭐ 这是本脚本最重要的一条保障：没有它，一个死循环的检查脚本
#   （或一次卡住的网络请求）会**永久挂住整条门禁**。
def _load_default_timeout(default: int = 300) -> int:
    """读取环境变量 PRCHECK_TIMEOUT，非法值（非数字/非正数）回退默认值，避免入口自身崩溃"""
    raw = os.environ.get("PRCHECK_TIMEOUT", "")
    if raw:
        try:
            value = int(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        print(f"  [入口] 警告: PRCHECK_TIMEOUT={raw!r} 非法（应为正整数秒数），使用默认 {default}s")
    return default


CHECK_TIMEOUT = _load_default_timeout()
CHECK_TIMEOUTS = {                      # 个别脚本单独覆盖
    # "slow_scan.py": 1800,
}
# ===================================

# 退出码 → (状态文字, 是否算「真的执行了」)
# ⭐ 第二项是关键：只有真的执行了，结论才可信。
#    超时/崩溃/跑不起来的脚本给出的「无问题」**不能当作通过**。
# 4 = 告警：真实执行且命中问题，但仅提示不拦截（如仓声明 mode=warn 命中），
#    汇总中呈现为 ⚠️，门禁仍算通过。
STATUS = {
    0: ("通过", True),
    1: ("不通过", True),
    2: ("执行出错/输入问题(输入缺失或违规/网络/依赖)", False),
    3: ("脚本内部错误", False),
    4: ("告警(仅提示不拦截)", True),
}


def kill_group(proc, grace=3.0):
    """
    ⭐ 杀**整个进程组**，不是只杀直接子进程。
    检查脚本常会派生子进程（git、扫描器、编译器）；只杀直接子进程
    会留下孤儿继续跑，CI 机器上越积越多。
    """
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
        # Windows: taskkill /T 杀整棵进程树（含检查脚本派生的子进程）
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, timeout=grace + 5,
            )
        except Exception:
            pass
    try:
        proc.kill()                     # Windows / 兜底：只能杀直接子进程
    except OSError:
        pass


def _join_output(chunks: list) -> str:
    """拼接捕获的输出分片并解码（超过 raw_output 上限丢弃尾部）"""
    data = b"".join(chunks)
    if len(data) > RAW_OUTPUT_LIMIT:
        data = data[:RAW_OUTPUT_LIMIT]
    return data.decode("utf-8", errors="replace")


def run_one(name, timeout, result_dir=None):
    """
    执行单个检查脚本，返回 (退出码或标记, 耗时ms, 备注, 控制台输出原文)

    ⭐ 输出边透出边捕获（tee）：子进程 stdout+stderr 合流进管道，读线程逐行
    透出到本进程控制台（CI 日志仍实时可见），同时留存副本（64KB 上限）——
    脚本崩溃/超时未落盘结果时，gate_stats 回传的 broken 条目携带崩溃现场。
    """
    path = SCRIPTS_DIR / name
    if not path.is_file():
        print(f"  [入口] 检查脚本不存在: {path}")
        return "MISSING", 0, "", ""

    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    # 子进程输出不缓冲: 1) CI 日志实时流式可见 2) 超时被杀时已产出输出不因块缓冲丢失
    env.setdefault("PYTHONUNBUFFERED", "1")
    # 聚合模式：注入结果落盘路径——脚本不单独回传 PR 评论，
    # 由入口把全部检查项合并成每个 PR 一条评论统一回传
    if result_dir:
        env[RESULT_FILE_ENV] = str(Path(result_dir) / (name + ".json"))

    # ⚠️ 刻意不设 cwd：common.py 的方法3 从「当前路径」读 change_info.json
    kw = {"env": env, "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    if os.name == "posix":
        kw["start_new_session"] = True          # 新进程组，超时才能整组杀

    sys.stdout.flush()
    sys.stderr.flush()
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen([sys.executable, str(path)], **kw)
    except OSError as e:
        return "LAUNCH", _ms(t0), f"启动失败: {e}", ""

    # 读线程: 逐行透出到控制台 + 留存副本（daemon，防极端场景卡住主流程）
    chunks: list = []

    def _drain():
        stored = 0
        try:
            for raw in proc.stdout:
                sys.stdout.buffer.write(raw)
                sys.stdout.buffer.flush()
                if stored < RAW_OUTPUT_LIMIT:        # 留存副本封顶（透出不受限）
                    chunks.append(raw)
                    stored += len(raw)
        except Exception:
            pass

    reader = threading.Thread(target=_drain, daemon=True)
    reader.start()

    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        reader.join(5)
        _close_pipe(proc)
        return "TIMEOUT", _ms(t0), f"超过 {timeout}s 被杀", _join_output(chunks)
    except KeyboardInterrupt:
        kill_group(proc)
        _close_pipe(proc)
        raise

    reader.join(5)
    _close_pipe(proc)
    sys.stdout.flush()
    sys.stderr.flush()
    return proc.returncode, _ms(t0), "", _join_output(chunks)


def _close_pipe(proc):
    """安全关闭子进程输出管道（读线程结束后调用，防 ResourceWarning）"""
    try:
        if proc.stdout:
            proc.stdout.close()
    except Exception:
        pass


def _ms(t0):
    return int((time.monotonic() - t0) * 1000)


def status_of(rc):
    if rc in STATUS:
        return STATUS[rc]
    if isinstance(rc, int) and rc < 0:
        return f"崩溃(被信号{-rc}杀死)", False
    return f"异常(退出码{rc})", False


def warn_unregistered():
    """提示 checks/ 目录下存在但未登记的脚本（只提醒，不改变执行集合）"""
    registered = {name for name, _ in registered_scripts()}
    found = [
        p.name for p in sorted(SCRIPTS_DIR.glob("*.py"))
        if not p.name.startswith("_") and p.name != "__init__.py"
    ]
    unregistered = [n for n in found if n not in registered]
    if unregistered:
        print("  [入口] 提示: checks/ 下有未登记的脚本(本次不执行): "
              + ", ".join(unregistered))


# dispatcher 结果状态 → 合并评论行状态符号（其余状态一律「未能执行」）
DISPATCH_STATUS_SYMBOL = {
    "通过": "✅ 通过",
    "不通过": "❌ 不通过",
    "不通过(warn仅告警)": "⚠️ 告警",
    "跳过(paths未命中)": "➖ 跳过",
}


def load_check_results(entries, result_dir) -> dict:
    """读取各检查脚本落盘的聚合结果文件（PRCHECK_RESULT_FILE，坏文件只提示不中断）"""
    loaded = {}
    for name, _desc in entries:
        path = Path(result_dir) / (name + ".json")
        if path.is_file():
            try:
                loaded[name] = load_result_file(str(path))
            except Exception as e:
                print(f"  [入口] 结果文件读取失败: {path.name}: {e}")
    return loaded


def post_combined_comments(entries, loaded, dispatcher_results=None):
    """
    合并回传 PR 评论：汇总各检查脚本落盘的结果 + dispatcher 仓声明结果，
    按 PR 合并为一条评论（检查结果评论化——所有检查项同一条评论，
    命中明细渲染进结果列单元格内折叠块）

    :param entries: CHECK_SCRIPTS 登记项（(文件名, 功能说明)）
    :param loaded: load_check_results 的结果（各脚本落盘还原）
    :param dispatcher_results: dispatcher.dispatch() 的结果元组列表（可为 None）
    :return: (是否存在回传失败, 评论回传信息 {PR链接: {posted, note_id, error}}——
             供 gate_stats 回传中央服务；未回传的 PR 无条目)
    """
    if not pr_comment_enabled():
        print("  [入口] PR 评论合并回传: 已关闭（WORDSTOOL_PR_COMMENT=0）")
        return False, {}

    # 1. PR 集合（按登记脚本顺序中首次出现的顺序）
    pr_order = []
    pr_refs = {}
    for name, _desc in entries:
        data = loaded.get(name)
        if not data:
            continue
        for o in data["outcomes"]:
            if o.pr.url not in pr_refs:
                pr_refs[o.pr.url] = o.pr
                pr_order.append(o.pr.url)
    if not pr_order:
        return False, {}

    # 2. dispatcher 仓声明结果 → 按仓映射到 PR（仓键末段 == PR 仓库名；
    #    pr_list 拒绝同仓多 PR，仓→PR 至多一对一；无对应 PR 的仓结果仅留在控制台汇总）
    dispatch_rows = {}
    if dispatcher_results:
        checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for name, status, executed, ms, note, warning, *_detail in dispatcher_results:
            repo_name = name.split(":", 1)[0].rsplit("/", 1)[-1]
            target = next((u for u in pr_order if pr_refs[u].repo == repo_name), None)
            if target is None:
                continue
            dispatch_rows.setdefault(target, []).append({
                "check_name": name,
                "status": DISPATCH_STATUS_SYMBOL.get(status, "🚫 未能执行"),
                "result": note or status,
                "hit_count": "—", "files": "—",
                "duration": f"{ms / 1000:.1f} 秒" if ms else "—",
                "duration_ms": ms,
                "checked_at": checked_at,
                "hit_kind": "word", "hits": [],
            })

    # 3. 逐 PR 组装全部检查项的表格行并回传
    failed = False
    comment_map = {}
    client = GitCodePRClient()
    try:
        for pr_url in pr_order:
            rows = []
            worthy = False
            for name, desc in entries:
                data = loaded.get(name)
                outcome = None
                if data:
                    outcome = next(
                        (o for o in data["outcomes"] if o.pr.url == pr_url), None)
                if outcome is not None:
                    rows.append({
                        "check_name": data["check_name"] or desc or name,
                        "status": outcome.status or "—",
                        "result": outcome.result or outcome.note or "—",
                        "hit_count": str(outcome.hits),
                        "files": str(outcome.files),
                        "duration": f"{outcome.duration:.1f} 秒"
                                    if outcome.duration else "—",
                        "duration_ms": int(outcome.duration * 1000),
                        "checked_at": outcome.checked_at or "—",
                        "hit_kind": data["hit_kind"],
                        "hits": outcome.hit_details,
                    })
                    if outcome.comment_worthy:
                        worthy = True
                else:
                    # 脚本超时/崩溃未产出结果 → 合成「未能执行」行，宁可暴露也不留空白
                    rows.append({
                        "check_name": desc or name,
                        "status": "🚫 未能执行",
                        "result": "脚本未产出检查报告（超时/崩溃，详见 CI 日志）",
                        "hit_count": "—", "files": "—", "duration": "—",
                        "duration_ms": 0,
                        "checked_at": "—", "hit_kind": "word", "hits": [],
                    })
                    worthy = True
            # 仓声明检查结果行（dispatcher）：仓键映射到本 PR 的全部声明检查
            rows.extend(dispatch_rows.get(pr_url, []))
            if not worthy:
                continue    # 全部检查均为「非开放跳过/拉取失败」→ 不回传
            body = render_combined_pr_report(pr_url, rows)
            try:
                note_id = client.post_pr_comment(pr_refs[pr_url], body)
                print(f"  [入口] PR 评论合并回传成功: {pr_refs[pr_url]}"
                      f" note_id={note_id}")
                comment_map[pr_url] = {"posted": True, "note_id": note_id,
                                       "error": "", "body": body}
            except PRRequestError as e:
                print(f"  [入口] PR 评论合并回传失败: {pr_refs[pr_url]}: {e}")
                failed = True
                comment_map[pr_url] = {"posted": False, "note_id": "",
                                       "error": str(e)[:200], "body": body}
    finally:
        client.close_session()
    return failed, comment_map


def _main(result_dir) -> int:
    # 登记项归一（格式校验：坏登记直接判门禁不完整，绝不静默跳过）
    try:
        entries = registered_scripts()
    except ValueError as e:
        print(f"[入口] 错误: {e}")
        return EXIT_ERROR

    # gate_stats 懒加载: 回传是遥测旁路，模块缺失/损坏只降级不阻门禁
    # （与 dispatcher 的懒加载同思路；正式调用处再套 try/except 双保险）
    gate_stats_mod = None
    try:
        import gate_stats as gate_stats_mod
    except Exception as e:
        print(f"[入口] 警告: gate_stats 模块不可用，跳过运行数据回传: {e}")

    print("=" * 62)
    print(" 入口脚本: GitCode PR 检查")
    print(f" 检查脚本目录: {SCRIPTS_DIR}")
    print(f" 已登记检查脚本: {len(entries)} 个")
    print(f" 单脚本超时: {CHECK_TIMEOUT}s（环境变量 PRCHECK_TIMEOUT 可覆盖）")
    print(" 仓内声明探测: <仓>/.gitcode/ci/（dispatcher）已启用")
    if gate_stats_mod is not None:
        print(f" 运行数据回传: {gate_stats_mod.DEFAULT_GATE_STATS_URL}"
              "（PRCHECK_STATS_UPLOAD=0 可关闭）")
    print("=" * 62)
    warn_unregistered()

    if not entries:
        print("[入口] 错误: 未登记任何检查脚本，请在 CHECK_SCRIPTS 中登记")
        return EXIT_ERROR

    t_all = time.monotonic()
    started_at = time.time()
    results = []            # (展示名, status, executed, ms, note, warning,
    #   rc, violations, raw_output, mode, source, raw_output_truncated)
    #   — 末 6 项为回传元数据（中央行为空/占位）
    #   展示名: 「功能说明 文件名」（纯字符串登记则只有文件名）
    #   executed: True=真实执行 / False=未能执行(broken) / None=有意跳过(paths未命中)
    #   warning: True=告警命中（脚本退出码 4 / 仓声明 mode=warn，仅提示不拦截）
    #   rc/violations/raw_output/raw_output_truncated: 原始退出码/违规全量/
    #     输出原文/输出是否截断（gate_stats 回传用）
    script_runs = {}        # {文件名: {"rc","ms","note","output"}}（gate_stats 合成 broken 条目用）
    for i, (name, desc) in enumerate(entries, 1):
        timeout = CHECK_TIMEOUTS.get(name, CHECK_TIMEOUT)
        display = display_name(name, desc)
        print(f"\n{'-' * 62}\n[{i}/{len(entries)}] 执行: {display}"
              f"  (超时 {timeout}s)\n{'-' * 62}")
        rc, ms, note, output = run_one(name, timeout, result_dir)
        status, executed = status_of(rc) if not isinstance(rc, str) else (
            {"MISSING": ("脚本不存在", False),
             "TIMEOUT": ("超时被杀", False),
             "LAUNCH": ("启动失败", False)}[rc])
        # 退出码 4 = 告警：真实执行且命中，但仅提示不拦截（仓声明 mode=warn 等）
        warning = (not isinstance(rc, str)) and rc == EXIT_WARN
        results.append((display, status, executed, ms, note, warning,
                        rc, [], output, None, None, False))
        script_runs[name] = {"rc": rc, "ms": ms, "note": note, "output": output}
        print(f"[{i}/{len(entries)}] {display} → {status}  [{ms}ms]"
              + (f"  {note}" if note else ""))

    # ---------- 仓内声明检查（dispatcher 并联分支，零登记接入） ----------
    # 中央检查无论成败都探测执行（对齐 GitHub Actions：信息宁多勿少）；
    # 探测不到 .gitcode/ci/ 的仓静默跳过，无声明时行为与旧版完全一致。
    # 先于评论回传执行——仓声明结果会并入每个 PR 的合并评论。
    print(f"\n{'-' * 62}\n[{len(entries) + 1}] 探测仓内声明检查 "
          f"<仓>/.gitcode/ci/（dispatcher）\n{'-' * 62}")
    dispatcher_results = []
    try:
        import dispatcher
        dispatcher_results = dispatcher.dispatch(timeout_cap=CHECK_TIMEOUT)
        results.extend(dispatcher_results)
    except KeyboardInterrupt:
        raise
    except Exception as e:
        print(f"  [dispatcher] 自身异常: {e}")
        results.append(("dispatcher", "dispatcher 自身异常", False, 0, str(e)[:100],
                        False, None, [], "", None, None, False))

    # ---------- PR 评论合并回传（中央检查 + 仓声明检查 → 每个 PR 一条评论） ----------
    print(f"\n{'-' * 62}\n[{len(entries) + 2}] 合并回传 PR 评论（全部检查项）"
          f"\n{'-' * 62}")
    loaded = load_check_results(entries, result_dir)
    comment_failed, comment_map = post_combined_comments(
        entries, loaded, dispatcher_results)
    if comment_failed:
        # 评论回传失败 → 结果送不到开发者眼前（失败构建日志不归档），视为执行出错
        results.append(("PR 评论合并回传", "评论回传失败", False, 0,
                        "结果无法送达开发者", False, None, [], "", None, None, False))

    # ---------- 结果聚合 ----------
    def _bucket(r):
        status, executed, warning = r[1], r[2], r[5]
        if executed is None:
            return "skipped"
        if not executed:
            return "broken"
        if status == "通过":
            return "passed"
        return "warned" if warning else "failed"

    passed = [r for r in results if _bucket(r) == "passed"]
    warned = [r for r in results if _bucket(r) == "warned"]
    failed = [r for r in results if _bucket(r) == "failed"]
    broken = [r for r in results if _bucket(r) == "broken"]
    skipped = [r for r in results if _bucket(r) == "skipped"]

    counts = {
        "total": len(results),
        "executed": len(passed) + len(warned) + len(failed),
        "passed": len(passed),
        "warned": len(warned),
        "failed": len(failed),
        "broken": len(broken),
        "skipped": len(skipped),
    }

    # 汇总名称列宽按最长展示名自适应（展示名 = 「功能说明 文件名」）
    name_pad = max([len(r[0]) for r in results] + [32])

    print(f"\n{'=' * 62}\n 检查结果汇总")
    for r in results:
        name, status, executed, warning = r[0], r[1], r[2], r[5]
        if executed is None:
            mark = "➖"
        elif executed:
            mark = "✅" if status == "通过" else ("⚠️" if warning else "❌")
        else:
            mark = "🚫"
        print(f"   {mark} {name:<{name_pad}} {status}")
    print("-" * 62)
    print(f" 检查项 {counts['total']} | 真实执行 {counts['executed']}"
          f"（通过 {counts['passed']} / 告警 {counts['warned']} / 不通过 {counts['failed']}）"
          f" | 未能执行 {counts['broken']} | 跳过 {counts['skipped']} | 总耗时 {_ms(t_all)}ms")

    # ⭐ 必须显式说出来：哪些检查根本没跑。沉默 = 事故。
    if broken:
        print("\n 🚫 以下检查**未能执行**，它们的「无问题」不可信:")
        for r in broken:
            print(f"    - {r[0]:<{name_pad}} {r[1]}" + (f"  ← {r[4]}" if r[4] else ""))
    if failed:
        print("\n ❌ 以下检查判定**不通过**:")
        for r in failed:
            print(f"    - {r[0]}")
    if warned:
        print("\n ⚠️  以下检查命中问题，但**仅告警不拦截**"
              "（如仓声明 mode=warn 命中，建议整改）:")
        for r in warned:
            print(f"    - {r[0]}")

    if broken:
        gate_rc = EXIT_ERROR
    elif failed:
        gate_rc = EXIT_FAIL
    else:
        gate_rc = EXIT_OK

    print()
    if broken:
        print(f" 结论: 🚫 门禁不完整 —— {counts['broken']}/{counts['total']} 个检查未能执行")
    elif failed:
        print(f" 结论: ❌ {counts['failed']}/{counts['total']} 个检查不通过")
    else:
        print(f" 结论: ✅ 全部通过（{counts['total']} 个检查"
              + (f"，另有 {counts['warned']} 个 warn 告警未拦截" if warned else "")
              + "）")

    # ---------- 门禁运行数据回传（gate_stats，⭐ 非阻塞旁路：任何失败不影响 gate_rc） ----------
    print(f"\n{'-' * 62}\n[{len(entries) + 3}] 回传门禁运行数据（gate_stats）"
          f"\n{'-' * 62}")
    if gate_stats_mod is None:
        print("  [gate_stats] 模块不可用，跳过（见上方警告，不影响门禁结论）")
    else:
        try:
            gate_stats_mod.report_gate_run(
                entries, script_runs, loaded, dispatcher_results, comment_map,
                gate_rc, counts, started_at, _ms(t_all), CHECK_TIMEOUT, CHECK_TIMEOUTS,
                comment_post_failed=comment_failed)
        except Exception as e:                   # 双保险: report_gate_run 已兜底，这里再拦一层
            print(f"  [gate_stats] ⚠️ 回传异常（不影响门禁结论）: {e}")

    print("=" * 62)
    return gate_rc


def main() -> int:
    """入口主函数：执行各检查脚本 → dispatcher 仓内检查 → 合并回传 PR 评论 → 汇总门禁结论 → 回传运行数据"""
    result_dir = tempfile.mkdtemp(prefix="prcheck_results_")
    try:
        return _main(result_dir)
    finally:
        shutil.rmtree(result_dir, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[入口] 被用户中断")
        sys.exit(130)
