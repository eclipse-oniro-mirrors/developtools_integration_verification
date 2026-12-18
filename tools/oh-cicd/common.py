#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
common.py — 通用能力脚本（CI 注入信息的统一获取入口 + GitCode API 拉取 + 检查编排公共件）

方法1  get_pr_list()        环境变量 pr_list        → PR 链接列表（逗号分隔多个）
方法2  get_pr_file_paths()  环境变量 PR_FILE_PATHS  → PR 修改文件信息（JSON 对象）
方法3  get_change_info()    当前路径 change_info.json → 各仓库的增/删/改文件信息
方法4  get_pr_commits()     GitCode API v5          → 按 pr_list 拉取各 PR 的全部 commit（分页）
方法5  get_pr_files()       GitCode API v5          → 按 pr_list 拉取各 PR 的文件修改 diff（分页）
方法6  get_pr_detail()      GitCode API v5          → 按 pr_list 拉取各 PR 的详情（state/title/body 等）
方法7  get_raw_file()       GitCode API v5          → 按 owner/repo + path + ref 拉取文件原始内容(raw)
工具   parse_pr_refs()      多链接文本              → PRRef 列表（清洗 + 逐链接校验，get_pr_list 的内核）
工具   find_same_repo_prs() PRRef 列表              → 同仓库多 PR 分组（输入违规检测）
工具   parse_cli_args()     检查脚本公共入参        → (PR链接文本, 用户名, repo_root)
工具   pr_comment_enabled() 环境变量开关            → PR 评论回传是否开启（WORDSTOOL_PR_COMMENT）
工具   worst_rc()           退出码聚合              → 取更严重者（2 > 1 > 3 > 4 > 0）
客户端 GitCodePRClient      会话级 API 客户端       → PR 详情/文件 diff/PR 评论回传（方法4/5/6 的会话封装）
退出码 EXIT_*               统一退出码约定          → entry.py 与各检查脚本共用的唯一定义处
工具   IGNORE_MARKER        行级豁免标记            → 新增行含 "wordstool:ignore" 时跳过检查（各检查共用）
数据类 CheckHit         检查命中记录            → 类别/命中词/原文/行号/文件（账号检查等共用）
数据类 PRCheckOutcome       单 PR 检查结果          → rc/命中数/文件数/备注（逐 PR 独立检查的结果载体）
渲染   print_report() 等报告渲染                   → 控制台与 PR 评论共用的 markdown 报告
                              （format_hit_item/render_pr_report/render_script_summary）
编排   _batch_fetch_pr_data()  方法4/5/6 共用批拉取  → 同一会话逐 PR 拉取，失败聚合一起报错
编排   run_pr_check_script()   检查脚本公共主流程    → 账号等逐 PR 检查脚本 main() 的共用实现
渲染   render_combined_pr_report() 合并评论渲染    → 全部检查项合并为每个 PR 一条评论（entry 聚合用）
落盘   dump_result_file()/load_result_file()       → entry 聚合模式的脚本结果序列化（PRCHECK_RESULT_FILE）
工具   print_err()             标准错误输出         → 检查脚本错误提示（pr_list 缺失/输入违规等）

用法（其他脚本 import 本模块）:
    from common import (
        get_pr_list, get_pr_file_paths, get_change_info,
        get_pr_commits, get_pr_files, get_pr_detail, GitCodePRClient,
        PRRef, RepoChange, PRCommit, PRFileDiff, PRInputError, PRRequestError,
        parse_pr_refs, find_same_repo_prs, parse_cli_args, worst_rc,
        CheckHit, PRCheckOutcome, IGNORE_MARKER,
        print_report, render_pr_report, render_script_summary,
        render_combined_pr_report, dump_result_file, load_result_file,
        run_pr_check_script, print_err,
        EXIT_OK, EXIT_FAIL, EXIT_ERROR, EXIT_INTERNAL, EXIT_WARN,
    )

    try:
        prs = get_pr_list()
        files = get_pr_file_paths()
        changes = get_change_info()
    except PRInputError as e:          # 输入不合法（未设置/为空/格式错误/同仓库多 PR）
        ...

    try:
        commit_map = get_pr_commits()   # PR 列表来自方法1，Token 内置
        diff_map = get_pr_files()
        detail_map = get_pr_detail()
    except PRRequestError as e:         # 网络/配置/权限失败
        ...

统一退出码约定（entry.py 与 checks/ 下各检查脚本共用，唯一定义处，含义保持一致）:
    0 - 检查通过
    1 - 不通过（检查命中拦截项，如账号信息）
    2 - 执行出错 / 输入问题（网络/配置/权限等执行失败；
         以及输入违规，如 pr_list 未设置或同一仓库出现多个 PR）
    3 - 脚本内部错误（含用法错误/参数不合法；未捕获异常应 try/except 兜底返回 3，
        与 entry.py STATUS[3]「脚本内部错误」一致）
    4 - 告警（命中但仅提示不拦截，如仓声明 mode=warn 命中；门禁仍算通过）

环境变量 pr_list 格式:
    单个:  https://gitcode.com/ns/repo/pull/123
    多个:  链接之间用英文逗号分隔（仅支持不同仓库；同仓库多个 PR 属输入违规，
           由 find_same_repo_prs() 检出，调用方应返回退出码 2）
    允许反引号包裹与首尾空白（CI 注入杂质），自动清洗

环境变量 PR_FILE_PATHS 格式（JSON 对象）:
    {"design-docs": ["codespec/changes/xxx/proposal.md", ...], "源码仓": ["a.py", ...]}
    类别 → 修改文件路径列表；类别名不固定，原样返回

change_info.json 格式（JSON 对象）:
    {
      "design-docs": {
        "name": "design-docs",
        "changed_file_list": {
          "modified": ["a.md", "b.yaml"],
          "added":     ["c.py"],
          "deleted":   ["d.py"]
        }
      }
    }
    外层 key 为仓库标识（仓库路径），name 缺省时用外层 key；
    变更类型名不固定（modified/added/deleted/...），原样返回；
    文件路径解析优先级: 参数 json_path > 环境变量 CHANGE_INFO_PATH > ./change_info.json

方法4（GitCode API 拉取）相关:
    Token 已内置（固定账号 liangliang），开箱即用，无需配置
    Token 优先级: 参数 token > 环境变量 GITCODE_TOKEN > 内置 Token
    API 地址: 环境变量 GITCODE_API_BASE（默认 https://api.gitcode.com/api/v5）
    SSL 校验: 环境变量 GITCODE_VERIFY_SSL=0 可关闭（内网自签场景）

输入类校验失败抛 PRInputError（错误信息可直接给 CI 看）；
远端请求失败抛 PRRequestError（网络/配置/权限），调用方自行决定退出码。
"""
import json
import logging
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("prcheck.common")

PR_LINK_PATTERN = re.compile(
    r"^https://gitcode\.com/(.+)/([^/]+)/(?:pull|merge_requests)/(\d+)/?$"
)

PR_LIST_ENV = "pr_list"
PR_FILE_PATHS_ENV = "PR_FILE_PATHS"
CHANGE_INFO_FILE = "change_info.json"
CHANGE_INFO_PATH_ENV = "CHANGE_INFO_PATH"

GITCODE_API_BASE_ENV = "GITCODE_API_BASE"
GITCODE_TOKEN_ENV = "GITCODE_TOKEN"
GITCODE_VERIFY_SSL_ENV = "GITCODE_VERIFY_SSL"
GITCODE_DEFAULT_USER = "liangliang"
GITCODE_DEFAULT_TOKEN = "Yf-yiwB9PHfWpU9oiiTh5pGy"
DEFAULT_API_BASE = "https://api.gitcode.com/api/v5"
COMMITS_PER_PAGE = 100
FILES_PER_PAGE = 100
REQUEST_TIMEOUT = 30

# PR 评论回传开关：WORDSTOOL_PR_COMMENT=0 关闭（本地调试用），默认开启
PR_COMMENT_ENV = "WORDSTOOL_PR_COMMENT"

# 检查输出原文上限：entry/dispatcher 捕获子进程控制台输出时即按此裁剪，
# gate_stats 回传 payload 的 raw_output/comment_body 同限（内存与上报双重兜底）
RAW_OUTPUT_LIMIT = 64 * 1024

# 行级豁免标记：新增行中包含该标记时跳过检查（各检查共用）
IGNORE_MARKER = "wordstool:ignore"


# ---------------- 统一退出码（entry.py 与各检查脚本共用，唯一定义处） ----------------
EXIT_OK = 0        # 检查通过
EXIT_FAIL = 1      # 不通过（检查命中拦截项，如账号信息）
EXIT_ERROR = 2     # 执行出错 / 输入问题（网络/配置/权限；pr_list 缺失或同仓库多 PR 等输入违规）
EXIT_INTERNAL = 3  # 脚本内部错误（含用法错误/参数不合法；未捕获异常应 try/except 兜底返回 3）
EXIT_WARN = 4      # 告警（命中但仅提示不拦截，如仓声明 mode=warn 命中；门禁仍算通过）


def worst_rc(current: int, rc: int) -> int:
    """合并两个退出码，取更严重者: 2(执行出错/输入问题) > 1(不通过) > 3(脚本内部错误) > 4(告警) > 0(通过)"""
    if current == EXIT_ERROR or rc == EXIT_ERROR:
        return EXIT_ERROR
    if current == EXIT_FAIL or rc == EXIT_FAIL:
        return EXIT_FAIL
    if current == EXIT_INTERNAL or rc == EXIT_INTERNAL:
        return EXIT_INTERNAL
    if current == EXIT_WARN or rc == EXIT_WARN:
        return EXIT_WARN
    return EXIT_OK


def pr_comment_enabled() -> bool:
    """PR 评论回传是否开启（环境变量 WORDSTOOL_PR_COMMENT=0 可关闭）"""
    return os.getenv(PR_COMMENT_ENV, "1").strip() != "0"


class PRInputError(Exception):
    """PR 输入不合法：环境变量未设置/为空/存在非法链接"""


class PRRequestError(Exception):
    """PR 远端请求失败：网络 / Token 配置 / 权限等"""


@dataclass
class PRRef:
    """单个 PR 的定位信息"""
    url: str
    owner: str
    repo: str
    pr_id: str

    def __str__(self) -> str:
        return f"{self.owner}/{self.repo}#{self.pr_id}"


def parse_pr_link(link: str) -> PRRef:
    """
    解析单个 PR 链接 → PRRef
    支持 /pull/ 与 /merge_requests/ 两种形式；owner 支持多级命名空间
    """
    m = PR_LINK_PATTERN.match(link)
    if not m:
        raise PRInputError(
            f"PR 链接格式错误: {link}\n"
            f"正确格式: https://gitcode.com/namespace/project/pull/123\n"
            f"          或 https://gitcode.com/namespace/project/merge_requests/123"
        )
    owner, repo, pr_id = m.groups()
    return PRRef(url=link, owner=owner, repo=repo, pr_id=pr_id)


def parse_pr_refs(raw: str, source_desc: str = "PR 链接") -> List[PRRef]:
    """
    解析逗号分隔的多个 PR 链接文本 → PRRef 列表（get_pr_list 的内核，归一实现）

    - 自动去除反引号包裹与首尾空白（CI 注入杂质）
    - 空片段（连续逗号/尾逗号）忽略
    - 全部链接逐个校验，非法的一起报错，方便 CI 一次看清
    :param raw: 原始链接文本（来自环境变量或命令行参数）
    :param source_desc: 出错提示中的来源描述（如「环境变量 pr_list」）
    :raises PRInputError: 文本为空/无有效内容/存在非法链接
    """
    text = (raw or "").replace("`", "").strip()
    if not text:
        raise PRInputError(f"{source_desc}为空（清洗后无有效内容）")

    links = [x.strip() for x in text.split(",") if x.strip()]
    if not links:
        raise PRInputError(f"{source_desc}中没有有效链接")

    prs: List[PRRef] = []
    bad_links: List[str] = []
    for link in links:
        try:
            prs.append(parse_pr_link(link))
        except PRInputError:
            bad_links.append(link)
    if bad_links:
        raise PRInputError(
            f"{source_desc}中有 {len(bad_links)} 个非法链接:\n"
            + "\n".join(f"  - {x}" for x in bad_links)
        )
    return prs


def find_same_repo_prs(prs: List[PRRef]) -> Dict[str, List[PRRef]]:
    """
    找出同仓库出现多个 PR 的分组（输入违规检测）

    pr_list 中同一仓库出现多个 PR 属输入问题：CI 无法界定该把检查结果回传到哪个
    评论/该按哪个 PR 判定，调用方应报错并返回退出码 2（见统一退出码约定）。
    同仓库的 PR 请逐个触发检查，多个 PR 仅支持来自不同仓库。

    :param prs: PRRef 列表
    :return: {仓库全名(owner/repo): [PRRef, ...]}，仅包含数量 > 1 的仓库
    """
    groups: Dict[str, List[PRRef]] = {}
    for pr in prs:
        groups.setdefault(f"{pr.owner}/{pr.repo}", []).append(pr)
    return {key: group for key, group in groups.items() if len(group) > 1}


def parse_cli_args(argv: List[str], script_name: str) -> Tuple[str, Optional[str], Optional[str]]:
    """
    解析检查脚本的公共命令行入参（checks/ 下各检查脚本共用）

    用法: python3 <script> <PR链接(逗号分隔多个)> [用户名] [--repo-root <本地仓库路径>]

    - 命令行未传 PR 链接时返回空串，由调用方回退读取环境变量 pr_list
    - --repo-root 优先级高于环境变量 WORDSTOOL_REPO_ROOT
    :param argv: sys.argv[1:]
    :param script_name: 脚本名（用法提示用）
    :return: (raw_links, username, repo_root)
    :raises SystemExit: 用法错误属脚本内部错误（退出码 EXIT_INTERNAL=3）
    """
    usage = (
        f"用法: python3 {script_name} <PR链接(支持逗号分隔的多个链接)> [用户名] "
        f"[--repo-root <本地仓库路径>]\n"
        "说明: PR链接支持 /pull/ 与 /merge_requests/ 两种形式；"
        "未传链接时自动读取环境变量 pr_list（entry.py 无参调用场景）\n"
        "      同仓库多个 PR 属输入问题（退出码 2）；多个 PR 各自独立检查并回传报告"
    )
    args = list(argv)
    repo_root = os.getenv("WORDSTOOL_REPO_ROOT", "").strip() or None

    if "--repo-root" in args:
        idx = args.index("--repo-root")
        if idx + 1 >= len(args):
            print(usage)
            raise SystemExit(EXIT_INTERNAL)
        repo_root = args[idx + 1].strip() or None
        del args[idx:idx + 2]

    if len(args) > 2:
        print(usage)
        raise SystemExit(EXIT_INTERNAL)

    raw_links = args[0] if args else ""
    username = args[1].strip() if len(args) == 2 and args[1].strip() else None
    return raw_links, username, repo_root


def get_pr_list(env_name: str = PR_LIST_ENV) -> List[PRRef]:
    """
    读取环境变量 pr_list，返回解析后的 PRRef 列表

    解析内核复用 parse_pr_refs（多 PR 逗号分隔/反引号清洗/非法链接一次报齐）。
    """
    raw = os.getenv(env_name)
    if raw is None:
        raise PRInputError(f"环境变量 {env_name} 未设置")
    return parse_pr_refs(raw, source_desc=f"环境变量 {env_name} ")


def get_pr_file_paths(env_name: str = PR_FILE_PATHS_ENV) -> Dict[str, List[str]]:
    """
    读取环境变量 PR_FILE_PATHS，返回「类别 → 修改文件路径列表」

    - 值为 JSON 对象，如 {"design-docs": ["a.md", "b.yaml"]}
    - 类别名不固定（design-docs / 源码仓名 / 其他），原样返回
    - 文件路径自动去除首尾空白，空白路径忽略
    - 校验：必须是合法 JSON、顶层必须是对象、每个类别的值必须是字符串列表
      （所有非法类别一起报错，方便 CI 一次看清）
    """
    raw = os.getenv(env_name)
    if raw is None:
        raise PRInputError(f"环境变量 {env_name} 未设置")

    raw = raw.strip()
    if not raw:
        raise PRInputError(f"环境变量 {env_name} 为空")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise PRInputError(f"环境变量 {env_name} 不是合法 JSON: {e}")

    if not isinstance(data, dict):
        raise PRInputError(
            f"环境变量 {env_name} 应为 JSON 对象（类别 → 文件路径列表），"
            f"实际类型: {type(data).__name__}"
        )

    result: Dict[str, List[str]] = {}
    bad_keys: List[str] = []
    for key, value in data.items():
        if isinstance(value, list) and all(isinstance(x, str) for x in value):
            result[key] = [x.strip() for x in value if x.strip()]
        else:
            bad_keys.append(key)

    if bad_keys:
        raise PRInputError(
            f"环境变量 {env_name} 中以下类别的值不是字符串列表: "
            + ", ".join(bad_keys)
        )
    if not result:
        raise PRInputError(f"环境变量 {env_name} 内容为空对象")
    return result


def get_all_pr_files(env_name: str = PR_FILE_PATHS_ENV) -> List[str]:
    """
    PR_FILE_PATHS 的扁平化版本：返回所有类别的文件路径合集（去重、保持顺序）
    """
    files: List[str] = []
    seen = set()
    for paths in get_pr_file_paths(env_name).values():
        for p in paths:
            if p not in seen:
                seen.add(p)
                files.append(p)
    return files


@dataclass
class RepoChange:
    """单个仓库的变更信息"""
    path: str                                   # 仓库路径（JSON 外层 key，如 base/startup/appspawn）
    name: str                                   # 仓库名/部件名（如 startup_appspawn；JSON 缺省时用 path）
    changed_file_list: Dict[str, List[str]] = field(default_factory=dict)  # 变更类型 → 文件列表

    def files_of(self, change_type: str) -> List[str]:
        """取指定变更类型（modified/added/deleted/...）的文件列表"""
        return self.changed_file_list.get(change_type, [])

    def all_files(self) -> List[str]:
        """全部变更类型的文件合集（去重、保持顺序）"""
        out: List[str] = []
        seen = set()
        for paths in self.changed_file_list.values():
            for p in paths:
                if p not in seen:
                    seen.add(p)
                    out.append(p)
        return out


def get_change_info(json_path: Optional[str] = None) -> Dict[str, RepoChange]:
    """
    读取当前路径下的 change_info.json，返回「仓库标识 → RepoChange」

    - 路径解析优先级: 参数 json_path > 环境变量 CHANGE_INFO_PATH > ./change_info.json
    - name 字段缺省或为空时，用外层 key 作为仓库名
    - 变更类型名不固定（modified/added/deleted/...），原样保留
    - 文件路径自动去除首尾空白，空白路径忽略
    - 校验：必须是合法 JSON、顶层是对象、各仓库必须有 changed_file_list
      且其值为「变更类型 → 字符串列表」（所有非法项一起报错）
    """
    path = json_path or os.getenv(CHANGE_INFO_PATH_ENV) or CHANGE_INFO_FILE
    if not os.path.isfile(path):
        raise PRInputError(f"变更信息文件不存在: {os.path.abspath(path)}")

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise PRInputError(f"{path} 不是合法 JSON: {e}")
    except OSError as e:
        raise PRInputError(f"读取 {path} 失败: {e}")

    if not isinstance(data, dict):
        raise PRInputError(
            f"{path} 应为 JSON 对象（仓库标识 → 变更信息），"
            f"实际类型: {type(data).__name__}"
        )

    result: Dict[str, RepoChange] = {}
    bad_items: List[str] = []
    for repo_key, info in data.items():
        if not isinstance(info, dict):
            bad_items.append(f"{repo_key}（值不是 JSON 对象）")
            continue

        file_list = info.get("changed_file_list")
        if not isinstance(file_list, dict):
            bad_items.append(f"{repo_key}（缺少 changed_file_list 或其不是 JSON 对象）")
            continue

        clean: Dict[str, List[str]] = {}
        for ctype, paths in file_list.items():
            if isinstance(paths, list) and all(isinstance(p, str) for p in paths):
                clean[ctype] = [p.strip() for p in paths if p.strip()]
            else:
                bad_items.append(f"{repo_key}.changed_file_list.{ctype}（值不是字符串列表）")

        name = info.get("name")
        if not isinstance(name, str) or not name.strip():
            name = repo_key
        result[repo_key] = RepoChange(path=repo_key, name=name.strip(), changed_file_list=clean)

    if bad_items:
        raise PRInputError(
            f"{path} 中以下内容不合法:\n"
            + "\n".join(f"  - {x}" for x in bad_items)
        )
    if not result:
        raise PRInputError(f"{path} 内容为空对象")
    return result


# ============================================================
# 方法4: 从 GitCode API 拉取 PR commit 列表
# ============================================================

@dataclass
class PRCommit:
    """单条 commit"""
    sha: str             # commit SHA
    message: str         # 提交信息（可能多行）
    author: str = ""     # 作者（优先 commit.author.name，缺省 GitCode 账号）
    date: str = ""        # 提交时间


def _clean_token(raw: str) -> str:
    """清洗 Token：去注释、去所有空白"""
    value = raw.split("#", 1)[0]
    return "".join(value.split())


def load_gitcode_token(token: Optional[str] = None) -> str:
    """
    解析 GitCode Token，优先级: 参数 token > 环境变量 GITCODE_TOKEN > 内置固定 Token

    内置 Token 为固定账号（liangliang），开箱即用；
    需要临时换账号时用参数 token 或环境变量 GITCODE_TOKEN 覆盖。
    """
    if token:
        cleaned = _clean_token(token)
        if not cleaned:
            raise PRRequestError("传入的 token 为空")
        return cleaned

    env_token = _clean_token(os.getenv(GITCODE_TOKEN_ENV, ""))
    if env_token:
        return env_token

    logger.info("方法4 使用内置 Token(账号: %s)", GITCODE_DEFAULT_USER)
    return GITCODE_DEFAULT_TOKEN


def _build_session(verify_ssl: bool):
    """构建带重试的 HTTP 会话：3 次退避重试，针对 429/5xx"""
    try:
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
    except ImportError as e:
        raise PRRequestError(f"方法4 依赖 requests 库，请先安装: {e}")

    retry_kwargs = dict(total=3, backoff_factor=0.3,
                        status_forcelist=[429, 500, 502, 503, 504])
    try:
        retry = Retry(allowed_methods=["GET"], **retry_kwargs)
    except TypeError:
        retry = Retry(method_whitelist=["GET"], **retry_kwargs)

    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"Accept": "application/json"})
    if not verify_ssl:
        session.verify = False
        # 关闭 SSL 校验时屏蔽 urllib3 告警（InsecureRequestWarning 会大量刷屏）；
        # 直接作用于实际使用的 urllib3（requests.packages 在老版 requests 中是 vendored 副本）
        try:
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        except Exception:
            pass
    return session


def _resolve_api_settings(token: Optional[str] = None,
                          api_base: Optional[str] = None) -> Tuple[str, str, bool]:
    """
    解析 API 地址 / Token / SSL 开关（方法4/5/6/7 与 GitCodePRClient 共用的统一入口）

    - API 地址优先级: 参数 api_base > 环境变量 GITCODE_API_BASE > 官方 v5 地址
    - Token 优先级: 参数 token > 环境变量 GITCODE_TOKEN > 内置 Token（见 load_gitcode_token）
    - SSL: 环境变量 GITCODE_VERIFY_SSL=0 可关闭校验（默认开启）
    """
    api = (api_base or os.getenv(GITCODE_API_BASE_ENV) or DEFAULT_API_BASE).rstrip("/")
    access_token = load_gitcode_token(token=token)
    verify_ssl = os.getenv(GITCODE_VERIFY_SSL_ENV, "1").strip() != "0"
    return api, access_token, verify_ssl


def _fetch_commits_for_pr(session, pr: PRRef, api_base: str, access_token: str,
                          timeout: int, per_page: int) -> List[PRCommit]:
    """单个 PR：分页拉取全部 commit"""
    path = f"/repos/{pr.owner}/{pr.repo}/pulls/{pr.pr_id}/commits"
    commits: List[PRCommit] = []
    seen_shas: set[str] = set()
    max_pages = 100
    page = 1
    while True:
        logger.info("拉取 PR commit: GET %s 第 %s 页", path, page)
        resp = session.get(
            f"{api_base}{path}",
            params={"access_token": access_token, "page": page, "per_page": per_page},
            timeout=timeout,
        )
        if resp.status_code == 404:
            raise PRRequestError(f"PR 不存在或 Token 无访问权限(404): {path}")
        if resp.status_code != 200:
            try:
                detail = str(resp.json().get("message", ""))
            except Exception:
                detail = resp.text[:200]
            raise PRRequestError(
                f"获取 PR commit 失败(状态码 {resp.status_code}): {detail}".rstrip()
            )
        try:
            data = resp.json()
        except ValueError:
            raise PRRequestError(f"PR commit 响应不是合法 JSON: {resp.text[:200]}")
        if not isinstance(data, list):
            raise PRRequestError(
                f"PR commit 返回格式异常(期望数组，实际 {type(data).__name__})"
            )

        new_count = 0
        for item in data:
            sha = item.get("sha", "")
            if sha in seen_shas:
                continue
            seen_shas.add(sha)
            new_count += 1
            commit_body = item.get("commit") or {}
            author_info = commit_body.get("author") or {}
            commits.append(PRCommit(
                sha=sha,
                message=commit_body.get("message", ""),
                author=(author_info.get("name")
                        or (item.get("author") or {}).get("login", "")),
                date=author_info.get("date", ""),
            ))
        logger.info("第 %s 页获取 %s 条（新增 %s），累计 %s 条", page, len(data), new_count, len(commits))
        if len(data) < per_page or new_count == 0 or page >= max_pages:
            break
        page += 1
    return commits


def _batch_fetch_pr_data(method_name: str, kind: str,
                         fetch: Callable[..., Any],
                         token: Optional[str] = None,
                         api_base: Optional[str] = None,
                         timeout: int = REQUEST_TIMEOUT,
                         **fetch_kwargs) -> Dict[str, Any]:
    """
    方法4/5/6 共用批拉取编排：同一会话逐 PR 拉取（PR 列表来自方法1），失败聚合一起报错

    :param method_name: 方法名（依赖缺失错误信息用，如「方法4」）
    :param kind:        失败聚合信息中的名词（含定制空格以保持原文：" commit " / "文件修改" / "详情"）
    :param fetch:       单 PR 拉取内核（_fetch_commits_for_pr / _fetch_files_for_pr / _fetch_detail_for_pr）
    :param token:       Token（优先级最高，见 load_gitcode_token）
    :param api_base:    API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
    :param timeout:     请求超时秒数（默认 30）
    :param fetch_kwargs: 透传给 fetch 的额外参数（如 per_page）
    :return: {PR链接: 单 PR 拉取结果}，PR 按方法1的顺序
    :raises: PRRequestError - requests 缺失 / 网络失败 / 404 / 响应格式异常
                            （多个 PR 时聚合所有失败项一起报）
    """
    prs = get_pr_list()

    try:
        import requests
    except ImportError as e:
        raise PRRequestError(f"{method_name} 依赖 requests 库，请先安装: {e}")

    api_base, access_token, verify_ssl = _resolve_api_settings(token=token, api_base=api_base)
    session = _build_session(verify_ssl)

    results: Dict[str, Any] = {}
    failures: List[str] = []
    try:
        for pr in prs:
            try:
                results[pr.url] = fetch(
                    session, pr, api_base=api_base, access_token=access_token,
                    timeout=timeout, **fetch_kwargs)
            except (PRRequestError, requests.exceptions.RequestException) as e:
                failures.append(f"{pr.url}: {e}")
    finally:
        session.close()

    if failures:
        raise PRRequestError(
            f"以下 PR 的{kind}拉取失败(共 {len(failures)}/{len(prs)} 个):\n"
            + "\n".join(f"  - {x}" for x in failures)
        )
    return results


def get_pr_commits(token: Optional[str] = None,
                   api_base: Optional[str] = None,
                   timeout: int = REQUEST_TIMEOUT,
                   per_page: int = COMMITS_PER_PAGE) -> Dict[str, List[PRCommit]]:
    """
    方法4：从 GitCode API v5 拉取全部 PR 的 commit

    PR 列表来自方法1（环境变量 pr_list），调用方无需传入 PR；
    Token 内置（账号 liangliang），无需配置，可用参数/环境变量覆盖；
    逐个 PR 分页拉取全部 commit。

    :param token:    直接传入 Token（优先级最高，见 load_gitcode_token）
    :param api_base: API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
    :param timeout:  请求超时秒数（默认 30）
    :return:         {PR链接: [PRCommit, ...]}，PR 按方法1的顺序
    :raises:         PRInputError  - pr_list 未配置/为空/存在非法链接
                     PRRequestError - 网络失败 / 404 / 响应格式异常
                                      （多个 PR 时聚合所有失败项一起报）
    """
    return _batch_fetch_pr_data(
        "方法4", " commit ", _fetch_commits_for_pr,
        token=token, api_base=api_base, timeout=timeout, per_page=per_page)


# ============================================================
# 方法5: 从 GitCode API 拉取 PR 文件修改(diff)
# ============================================================

HUNK_HEADER_PATTERN = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass
class PRFileDiff:
    """PR 单个文件的修改信息"""
    filename: str                                  # 文件路径
    status: str                                    # added / removed / renamed / modified
    diff: str = ""                                 # unified diff 原文（二进制/超大文件为空）
    too_large: bool = False                        # diff 超大未返回
    added_lines: List[Tuple[int, str]] = field(default_factory=list)   # (新文件行号, 行内容)
    removed_lines: List[Tuple[int, str]] = field(default_factory=list)  # (行号参考值, 行内容)


def parse_diff_lines(diff_text: str) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    """
    解析 unified diff 文本 → (新增行列表, 删除行列表)，元素为 (行号, 行内容)

    - hunk 头 @@ -a,b +c,d @@ 将新文件行号重置为 c
    - '+' 行记入新增行（行号为新文件真实行号）
    - '-' 行记入删除行（行号为当前新文件计数，仅作参考）
    - '+++'/'---' 文件头跳过；上下文行/空行推进计数
    """
    added: List[Tuple[int, str]] = []
    removed: List[Tuple[int, str]] = []
    new_line_no = 0
    for raw in (diff_text or "").splitlines():
        m = HUNK_HEADER_PATTERN.match(raw)
        if m:
            new_line_no = int(m.group(1))
            continue
        if raw.startswith("+++") or raw.startswith("---"):
            continue
        if raw.startswith("+"):
            added.append((new_line_no, raw[1:]))
            new_line_no += 1
        elif raw.startswith("-"):
            removed.append((new_line_no, raw[1:]))
        else:
            new_line_no += 1
    return added, removed


def _extract_diff_text(patch) -> str:
    """patch 字段归一化：GitCode 对象形式 {diff: ...} 与字符串形式都兼容"""
    if isinstance(patch, dict):
        return patch.get("diff") or ""
    if isinstance(patch, str):
        return patch
    return ""


def _fetch_files_for_pr(session, pr: PRRef, api_base: str, access_token: str,
                         timeout: int, per_page: int) -> List[PRFileDiff]:
    """单个 PR：分页拉取全部文件修改并解析增删行"""
    path = f"/repos/{pr.owner}/{pr.repo}/pulls/{pr.pr_id}/files"
    files: List[PRFileDiff] = []
    seen_filenames: set[str] = set()
    max_pages = 100
    page = 1
    while True:
        logger.info("拉取 PR 文件修改: GET %s 第 %s 页", path, page)
        resp = session.get(
            f"{api_base}{path}",
            params={"access_token": access_token, "page": page, "per_page": per_page},
            timeout=timeout,
        )
        if resp.status_code == 404:
            raise PRRequestError(f"PR 不存在或 Token 无访问权限(404): {path}")
        if resp.status_code != 200:
            try:
                detail = str(resp.json().get("message", ""))
            except Exception:
                detail = resp.text[:200]
            raise PRRequestError(
                f"获取 PR 文件修改失败(状态码 {resp.status_code}): {detail}".rstrip()
            )
        try:
            data = resp.json()
        except ValueError:
            raise PRRequestError(f"PR 文件修改响应不是合法 JSON: {resp.text[:200]}")
        if not isinstance(data, list):
            raise PRRequestError(
                f"PR 文件修改返回格式异常(期望数组，实际 {type(data).__name__})"
            )

        new_count = 0
        for item in data:
            filename = (item.get("filename") or item.get("new_path")
                        or item.get("old_path") or "<unknown>")
            if filename in seen_filenames:
                continue
            seen_filenames.add(filename)
            new_count += 1
            status = "modified"
            if item.get("new_file"):
                status = "added"
            elif item.get("deleted_file"):
                status = "removed"
            elif item.get("renamed_file"):
                status = "renamed"

            diff = _extract_diff_text(item.get("patch"))
            added, removed = parse_diff_lines(diff)
            files.append(PRFileDiff(
                filename=filename, status=status, diff=diff,
                too_large=bool(item.get("too_large")),
                added_lines=added, removed_lines=removed,
            ))
        logger.info("第 %s 页获取 %s 个文件（新增 %s），累计 %s", page, len(data), new_count, len(files))
        if len(data) < per_page or new_count == 0 or page >= max_pages:
            break
        page += 1
    return files


def get_pr_files(token: Optional[str] = None,
                 api_base: Optional[str] = None,
                 timeout: int = REQUEST_TIMEOUT,
                 per_page: int = FILES_PER_PAGE) -> Dict[str, List[PRFileDiff]]:
    """
    方法5：从 GitCode API v5 拉取全部 PR 的文件修改(diff)

    PR 列表来自方法1（环境变量 pr_list），调用方无需传入 PR；
    Token 内置（账号 liangliang），无需配置，可用参数/环境变量覆盖；
    逐个 PR 分页拉取全部文件，diff 已解析为带行号的新增/删除行。

    :param token:    直接传入 Token（优先级最高，见 load_gitcode_token）
    :param api_base: API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
    :param timeout:  请求超时秒数（默认 30）
    :return:         {PR链接: [PRFileDiff, ...]}，PR 按方法1的顺序
    :raises:         PRInputError  - pr_list 未配置/为空/存在非法链接
                     PRRequestError - 网络失败 / 404 / 响应格式异常
                                      （多个 PR 时聚合所有失败项一起报）
    """
    return _batch_fetch_pr_data(
        "方法5", "文件修改", _fetch_files_for_pr,
        token=token, api_base=api_base, timeout=timeout, per_page=per_page)


# ============================================================
# 方法6: 从 GitCode API 拉取 PR 详情
# ============================================================

def _fetch_detail_for_pr(session, pr: PRRef, api_base: str, access_token: str,
                         timeout: int) -> Dict:
    """单个 PR：拉取详情（state/title/body/mergeable/head/base 等）"""
    path = f"/repos/{pr.owner}/{pr.repo}/pulls/{pr.pr_id}"
    logger.info("拉取 PR 详情: GET %s", path)
    resp = session.get(
        f"{api_base}{path}",
        params={"access_token": access_token},
        timeout=timeout,
    )
    if resp.status_code == 404:
        raise PRRequestError(f"PR 不存在或 Token 无访问权限(404): {path}")
    if resp.status_code != 200:
        try:
            detail = str(resp.json().get("message", ""))
        except Exception:
            detail = resp.text[:200]
        raise PRRequestError(
            f"获取 PR 详情失败(状态码 {resp.status_code}): {detail}".rstrip()
        )
    try:
        data = resp.json()
    except ValueError:
        raise PRRequestError(f"PR 详情响应不是合法 JSON: {resp.text[:200]}")
    if not isinstance(data, dict):
        raise PRRequestError(
            f"PR 详情返回格式异常(期望对象，实际 {type(data).__name__})"
        )
    return data


def get_pr_detail(token: Optional[str] = None,
                  api_base: Optional[str] = None,
                  timeout: int = REQUEST_TIMEOUT) -> Dict[str, Dict]:
    """
    方法6：从 GitCode API v5 拉取全部 PR 的详情

    PR 列表来自方法1（环境变量 pr_list），调用方无需传入 PR；
    Token 内置（账号 liangliang），无需配置，可用参数/环境变量覆盖。

    典型用途：state 闸门（只检查 open 状态的 PR）、检查 PR 标题/描述、
    mergeable 判断冲突、head/base 分支过滤等。

    :param token:    直接传入 Token（优先级最高，见 load_gitcode_token）
    :param api_base: API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
    :param timeout:  请求超时秒数（默认 30）
    :return:         {PR链接: PR详情dict}，dict 含 state/title/body/mergeable/
                     head/base/user/assignees/created_at 等（字段以 API 实际返回为准）
    :raises:         PRInputError  - pr_list 未配置/为空/存在非法链接
                     PRRequestError - 网络失败 / 404 / 响应格式异常
                                      （多个 PR 时聚合所有失败项一起报）
    """
    return _batch_fetch_pr_data(
        "方法6", "详情", _fetch_detail_for_pr,
        token=token, api_base=api_base, timeout=timeout)


# ============================================================
# 方法7: 按 ref 拉取仓库文件原始内容(raw)
# ============================================================

def get_raw_file(repo: str, path: str, ref: str = "master",
                 token: Optional[str] = None,
                 api_base: Optional[str] = None,
                 timeout: int = REQUEST_TIMEOUT) -> str:
    """
    方法7：从 GitCode API v5 按 ref 拉取仓库文件的原始内容（raw）

    用途（oh-cicd issue #3 §3.6）：工作区不可用时的回退取数路径——
    不检出仓库即可探测/读取 .gitcode/ci/ 声明文件等文本内容。
    优先使用 CI 工作区读取，本方法仅作回退。

    :param repo:     "owner/name" 形式的仓库全名（owner 支持多级命名空间）
    :param path:     仓内相对路径（如 ".gitcode/ci/prcheck.yaml"）
    :param ref:      分支/标签/commit SHA（默认 "master"）
    :param token:    Token（优先级同方法4/5/6: 参数 > 环境变量 GITCODE_TOKEN > 内置）
    :param api_base: API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
    :param timeout:  请求超时秒数（默认 30）
    :return:         文件文本内容（面向文本文件；二进制文件会按文本解码返回）
    :raises:         PRInputError  - repo 为空/不含 "/"、path 为空、ref 为空
                      PRRequestError - 404（文件或 ref 不存在/无权限）/ 网络失败 / 非 200
    """
    repo = (repo or "").strip().strip("/")
    if not repo:
        raise PRInputError("repo 不能为空（应为 owner/name 形式，owner 支持多级命名空间）")
    if "/" not in repo:
        raise PRInputError(f"repo 应为 owner/name 形式: {repo!r}")
    path = (path or "").strip().lstrip("/")
    if not path:
        raise PRInputError("path 不能为空（仓内相对路径，如 .gitcode/ci/prcheck.yaml）")
    ref = str(ref or "").strip()
    if not ref:
        raise PRInputError("ref 不能为空（分支/标签/commit）")

    try:
        import requests
    except ImportError as e:
        raise PRRequestError(f"方法7 依赖 requests 库，请先安装: {e}")

    from urllib.parse import quote
    api, access_token, verify_ssl = _resolve_api_settings(token=token, api_base=api_base)
    session = _build_session(verify_ssl)

    # 仓库全名与路径逐段 URL 编码（保留 "/"，兼容路径中的中文/特殊字符）
    quoted_repo = "/".join(quote(seg) for seg in repo.split("/"))
    quoted_path = "/".join(quote(seg) for seg in path.split("/"))
    url = f"{api}/repos/{quoted_repo}/raw/{quoted_path}"
    logger.info("拉取 raw 文件: GET %s @%s", url, ref)
    try:
        resp = session.get(url, params={"access_token": access_token, "ref": ref},
                           timeout=timeout)
    except requests.exceptions.RequestException as e:
        raise PRRequestError(f"拉取 raw 文件失败(网络): {repo}/{path}@{ref}: {e}")
    finally:
        session.close()

    if resp.status_code == 404:
        raise PRRequestError(f"文件或 ref 不存在/无权限(404): {repo}/{path}@{ref}")
    if resp.status_code != 200:
        try:
            detail = str(resp.json().get("message", ""))
        except Exception:
            detail = resp.text[:200]
        raise PRRequestError(
            f"拉取 raw 文件失败(状态码 {resp.status_code}): {detail}".rstrip())
    return resp.text


# ============================================================
# GitCode API 会话级客户端（方法4/5/6 的封装 + PR 评论回传）
# ============================================================
class GitCodePRClient:
    """
    GitCode API v5 会话级客户端（归一实现）

    面向「逐 PR 独立检查」的场景：持有同一个会话（重试 429/5xx），
    以 PRRef 为单位提供 PR 详情 / 文件 diff / PR 评论回传能力。
    Token/API 地址/SSL 开关解析复用 _resolve_api_settings（与方法4/5/6/7 一致）。
    """

    def __init__(self, username: Optional[str] = None, token: Optional[str] = None,
                 api_base: Optional[str] = None, verify_ssl: Optional[bool] = None,
                 timeout: int = REQUEST_TIMEOUT):
        """
        :param username: 指定使用的 GitCode 用户名（当前内置单账号模式；
                         传入非默认用户名时告警并回退内置 Token）
        :param token:    Token（优先级: 参数 > 环境变量 GITCODE_TOKEN > 内置，见 load_gitcode_token）
        :param api_base: API 地址（缺省环境变量 GITCODE_API_BASE，再缺省官方 v5 地址）
        :param verify_ssl: None 时按环境变量 GITCODE_VERIFY_SSL（默认开启校验）
        :param timeout:  请求超时秒数（默认 30）
        """
        self.username = username
        if username and username != GITCODE_DEFAULT_USER:
            logger.warning(
                "当前为内置单账号模式，用户「%s」无独立 Token，"
                "回退使用内置默认用户「%s」", username, GITCODE_DEFAULT_USER
            )
        self.api_base, self.token, env_verify = _resolve_api_settings(
            token=token, api_base=api_base)
        if verify_ssl is None:
            verify_ssl = env_verify
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self.session = _build_session(verify_ssl)

    def close_session(self) -> None:
        """安全关闭会话，释放网络资源"""
        try:
            self.session.close()
            logger.info("请求会话已关闭")
        except Exception as e:
            logger.warning("关闭会话时发生异常：%s", e)

    def get_pr_detail(self, pr: PRRef) -> Dict:
        """
        获取 PR 详情（复用 _fetch_detail_for_pr）
        :return: PR 详情字典（含 state/mergeable/title 等）
        :raises PRRequestError: 请求失败
        """
        detail = _fetch_detail_for_pr(
            self.session, pr, api_base=self.api_base,
            access_token=self.token, timeout=self.timeout)
        logger.info("PR %s 详情获取成功: state=%s, title=%s",
                    pr, detail.get("state"), detail.get("title", ""))
        return detail

    def get_pr_files(self, pr: PRRef, per_page: int = FILES_PER_PAGE) -> List[PRFileDiff]:
        """
        获取 PR 的源码修改（分页拉取全部文件；复用 _fetch_files_for_pr，
        diff 已解析出新增/删除行及行号）
        :return: PRFileDiff 列表
        :raises PRRequestError: 请求失败
        """
        changes = _fetch_files_for_pr(
            self.session, pr, api_base=self.api_base,
            access_token=self.token, timeout=self.timeout, per_page=per_page)
        logger.info("PR %s 文件解析完成: 共 %s 个文件", pr, len(changes))
        return changes

    def post_pr_comment(self, pr: PRRef, body: str) -> str:
        """
        在 PR 上发表评论（检查结果回传，「检查结果评论化」）

        API: POST /repos/{owner}/{repo}/pulls/{pr_id}/comments，body 为 JSON {"body": ...}

        :param body: 评论正文（markdown）
        :return: 评论 note_id（回传成功后用于日志追溯）
        :raises PRRequestError: 发送失败（网络/权限/响应格式异常）
        """
        path = f"/repos/{pr.owner}/{pr.repo}/pulls/{pr.pr_id}/comments"
        logger.info("回传 PR 评论: POST %s", path)
        try:
            resp = self.session.post(
                f"{self.api_base}{path}",
                params={"access_token": self.token},
                json={"body": body},
                timeout=self.timeout,
            )
        except Exception as e:                       # requests.exceptions.RequestException 等
            raise PRRequestError(f"回传 PR 评论失败(网络): {path}: {e}")
        if resp.status_code not in (200, 201):
            try:
                detail = str(resp.json().get("message") or resp.text[:200])
            except Exception:
                detail = resp.text[:200]
            raise PRRequestError(
                f"回传 PR 评论失败(状态码 {resp.status_code}): {detail}".rstrip()
            )
        try:
            data = resp.json()
        except ValueError:
            raise PRRequestError(f"回传 PR 评论响应不是合法 JSON: {resp.text[:200]}")
        if not isinstance(data, dict):
            raise PRRequestError(
                f"回传 PR 评论返回格式异常(期望对象，实际 {type(data).__name__})"
            )
        note_id = str(data.get("note_id") or data.get("id") or "")
        logger.info("PR 评论回传成功: note_id=%s", note_id)
        return note_id


# ============================================================
# 检查结果数据类与报告渲染（账号等逐 PR 检查脚本共用）
# ============================================================
@dataclass
class CheckHit:
    """单处检查命中（账号信息等）"""
    category: str        # 命中类别（规则名 wordstool-<category>）
    word: str            # 命中的账号/关键词
    matched_text: str    # 实际命中的文本片段
    line_text: str       # 所在行内容（已去除首尾空白）
    line_no: Optional[int] = None  # 行号（diff 新增行行号；无则为 None）
    filename: Optional[str] = None # 所在文件（PR diff 检查时填充）

    def rule_name(self) -> str:
        return f"wordstool-{self.category}"

    def location(self) -> str:
        """命中位置描述（文件 + 行号），用于报告与 PR 评论渲染"""
        parts = []
        if self.filename:
            parts.append(self.filename)
        if self.line_no is not None:
            parts.append(f"第 {self.line_no} 行")
        return "，".join(parts) if parts else "文本中"


@dataclass
class PRCheckOutcome:
    """单个 PR 的检查结果（供脚本级汇总渲染与 entry 合并评论）"""
    pr: PRRef                # PR 定位
    rc: int                  # 该 PR 的退出码（EXIT_* 之一）
    hits: int = 0            # 命中数
    files: int = 0           # 实际检查的文件数
    note: str = ""           # 备注（如「非开放状态，跳过检查」「报告回传失败」）
    # —— entry 合并评论所需明细（脚本独立运行时仅用以上字段）——
    status: str = ""         # 状态（✅ 通过 / ⚠️ 告警 / ❌ 不通过 / 🚫 执行出错 / ➖ 跳过）
    result: str = ""         # 结果说明文案（合并评论表格「结果」列）
    duration: float = 0.0    # 耗时（秒）
    checked_at: str = ""     # 检查时间（%Y-%m-%d %H:%M:%S）
    hit_details: List[CheckHit] = field(default_factory=list)  # 命中明细（渲染进合并评论结果列单元格内折叠块）
    comment_worthy: bool = True  # 该 PR 是否应回传评论（非开放跳过/数据拉取失败 → False）


def print_report(content: str, level: str = "info") -> None:
    """输出检查报告文本块

    :param content: 报告文本块
    :param level: 日志级别，"error" 用于命中账号信息等，其余用 "info"
    """
    if not content:
        return
    text = content.rstrip("\n")
    if level == "error":
        logger.error(text)
    else:
        logger.info(text)


PR_COMMENT_FOOTER = "> 由 oh-cicd prcheck 工具自动生成，完整检查日志请查看 CI 构建记录"


def format_hit_item(hit: CheckHit, kind: str = "word") -> str:
    """
    渲染单处命中为明细行
    :param kind: account=账号信息，其余按通用命中渲染
    """
    if kind == "account":
        head = f"[{hit.rule_name()}] 发现账号「{hit.word}」"
    else:
        head = f"[{hit.rule_name()}] 命中「{hit.word}」"
    return f"{head}（{hit.location()}）"


# ---------- 结果列显示裁剪（PR 评论表格；超限折叠为单元格内「详情」） ----------
RESULT_CELL_LIMIT = 60        # 结果列单元格字符数上限，超过则折叠为单元格内「详情」
DETAILS_MARKER = "详情"       # 折叠标记：点击在单元格内展开完整信息


def clip_result_cell(text: str, limit: int = RESULT_CELL_LIMIT) -> Tuple[bool, str]:
    """
    结果列单元格：未超限原样显示；超限渲染为单元格内折叠块
    「<details><summary>详情</summary>…</details>」，点击展开完整明细
    （GitCode 渲染已验证：markdown 表格单元格支持内嵌 details，明细 <br> 分行）

    表格单元格不允许换行与裸竖线：压为单行、竖线转义为 \\|
    :return: (是否超限, 单元格显示文本)
    """
    flat = " ".join((text or "").split()).replace("|", "\\|")
    if len(flat) <= limit:
        return False, flat
    return True, render_inline_details(text)


def _escape_cell_line(ln: str) -> str:
    """表格单元格内单行文本：HTML 转义（& < >）+ 竖线转义（\\|）"""
    return (ln.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace("|", "\\|"))


def render_inline_details(full_text: str) -> str:
    """
    超限结果的单元格内折叠块（单行 HTML，明细以 <br> 分行，点击「详情」展开）

    - 明细文本先做 HTML 转义（& < >）再拼接，自身注入的 <br> 不受影响
    - 竖线转义为 \\|（markdown 表格单元格内的字面竖线需转义）
    """
    items = [ln.strip() for ln in (full_text or "").splitlines() if ln.strip()]
    body = "<br>".join(_escape_cell_line(ln) for ln in items)
    return f"<details><summary>{DETAILS_MARKER}</summary>{body}</details>"


def render_hit_details_cell(result: str, hits: List[CheckHit],
                           hit_kind: str = "word") -> str:
    """
    命中明细渲染为表格单元格内折叠块（如账号检查命中；与 gate-config 的
    嵌套详情展示一致）：

    - summary = 结果摘要（如「检测到账号信息 1 处，请整改后重新提交」），点击展开
    - 内容 = 编号命中列表（如 `1. [wordstool-w3account] 发现账号「s00517623」
      （.gitcode/sdd-gate.yaml，第 2947 行）`），以 <br> 分行
    - 表格下方不再渲染独立的「命中明细」分节
    """
    body = "<br>".join(
        f"{i}. {_escape_cell_line(format_hit_item(h, hit_kind))}"
        for i, h in enumerate(hits, 1))
    summary = _escape_cell_line(" ".join((result or "").split())) or DETAILS_MARKER
    return f"<details><summary>{summary}</summary>{body}</details>"


def render_pr_report(check_name: str, pr_url: str, status: str, result: str,
                     files_checked: int, hit_count: int, duration: float,
                     hits: List[CheckHit] = None,
                     hit_kind: str = "word") -> str:
    """
    渲染单个 PR 的检查报告（markdown 总表格；控制台输出与 PR 评论回传共用）

    :param check_name:    检查名（如「账号信息检查」）
    :param pr_url:        PR 链接
    :param status:        状态（✅ 通过 / ⚠️ 告警 / ❌ 不通过）
    :param result:        结果说明（如「检测到账号信息 2 处，请整改后重新提交」）
    :param files_checked: 检查文件数
    :param hit_count:     命中数
    :param duration:      耗时（秒）
    :param hits:          命中明细（非空时渲染为结果列单元格内折叠块，
                          summary=结果摘要、展开为编号命中列表，不再单独成节）
    :param hit_kind:      命中类型渲染（word / account）
    """
    if hits:
        cell = render_hit_details_cell(result, hits, hit_kind)
    else:
        cell = clip_result_cell(result)[1]
    lines = [
        f"## prcheck 检查报告 — {check_name}",
        "",
        f"- PR: {pr_url}",
        "",
        "| 检查项 | 状态 | 结果 | 命中数 | 检查文件数 | 耗时 | 检查时间 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        f"| {check_name} | {status} | {cell} | {hit_count} | {files_checked} "
        f"| {duration:.1f} 秒 | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} |",
    ]
    lines.append("")
    lines.append("---")
    lines.append(PR_COMMENT_FOOTER)
    return "\n".join(lines)


RC_LABELS = {
    EXIT_OK: "✅ 通过",
    EXIT_WARN: "⚠️ 告警",
    EXIT_FAIL: "❌ 不通过",
    EXIT_ERROR: "🚫 执行出错/输入问题",
    EXIT_INTERNAL: "脚本内部错误",
}


def render_script_summary(title: str, outcomes: List[PRCheckOutcome]) -> str:
    """渲染脚本级汇总（全部 PR 检查完成后打印到控制台）"""
    lines = [
        "",
        "=" * 60,
        f"{title} — 检查结果汇总",
        f"  PR 数: {len(outcomes)}",
    ]
    for o in outcomes:
        label = RC_LABELS.get(o.rc, f"退出码{o.rc}")
        line = f"  {label}  {o.pr.url}"
        if o.hits:
            line += f"（命中 {o.hits} 处）"
        if o.note:
            line += f" — {o.note}"
        lines.append(line)
    n_fail = sum(1 for o in outcomes if o.rc == EXIT_FAIL)
    n_warn = sum(1 for o in outcomes if o.rc == EXIT_WARN)
    n_err = sum(1 for o in outcomes if o.rc == EXIT_ERROR)
    if n_err:
        conclusion = "🚫 存在执行出错/输入问题的 PR，门禁不完整"
    elif n_fail:
        conclusion = f"❌ {n_fail} 个 PR 检查不通过"
    elif n_warn:
        conclusion = f"⚠️ {n_warn} 个 PR 命中（仅告警，不阻断门禁）"
    else:
        conclusion = "✅ 全部通过"
    lines.append(f"  结论: {conclusion}")
    lines.append("=" * 60)
    return "\n".join(lines)


def render_combined_pr_report(pr_url: str, rows: List[Dict]) -> str:
    """
    渲染合并检查报告（一个 PR 一条评论，包含全部检查项；entry.py 聚合回传用）

    结构：总表格（每个检查项一行；命中明细渲染进结果列单元格内折叠块）
    → 检查总结（计数行 + 结论行，与入口控制台汇总语义一致）→ 页脚

    :param pr_url: PR 链接
    :param rows:   每个检查项一行的数据，键：
                   check_name/status/result/hit_count/files/duration/checked_at（均为渲染文本），
                   duration_ms（该检查耗时毫秒，供总结行汇总），
                   hit_kind（word/account），hits（CheckHit 列表，非空时命中明细
                   渲染进结果列单元格内折叠块，不再单独成节）
    """
    lines = [
        "## prcheck 检查报告",
        "",
        f"- PR: {pr_url}",
        "",
        "| 检查项 | 状态 | 结果 | 命中数 | 检查文件数 | 耗时 | 检查时间 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    # 结果列：有命中明细的检查项（如账号检查命中）→ 单元格内折叠块
    # （summary=结果摘要、展开为编号命中列表）；其余超限折叠为「详情」
    cells = [
        render_hit_details_cell(r["result"], r["hits"], r.get("hit_kind", "word"))
        if r.get("hits") else clip_result_cell(r["result"])[1]
        for r in rows
    ]
    for r, cell in zip(rows, cells):
        lines.append(
            f"| {r['check_name']} | {r['status']} | {cell} "
            f"| {r['hit_count']} | {r['files']} | {r['duration']} | {r['checked_at']} |"
        )

    # 检查总结（计数行 + 结论行，与入口控制台汇总/结论语义一致）
    total = len(rows)
    passed = sum(1 for r in rows if "✅" in r["status"])
    warned = sum(1 for r in rows if "⚠️" in r["status"])
    failed = sum(1 for r in rows if "❌" in r["status"])
    broken = sum(1 for r in rows if "🚫" in r["status"])
    skipped = sum(1 for r in rows if "➖" in r["status"])
    total_ms = int(round(sum(r.get("duration_ms", 0) for r in rows)))
    if broken:
        conclusion = f"🚫 门禁不完整 —— {broken}/{total} 个检查未能执行"
    elif failed:
        conclusion = f"❌ {failed}/{total} 个检查不通过"
    elif warned:
        conclusion = f"✅ 全部通过（{total} 个检查，另有 {warned} 个 warn 告警未拦截）"
    else:
        conclusion = f"✅ 全部通过（{total} 个检查）"
    lines += [
        "",
        "### 检查总结",
        "",
        f"检查项 {total} | 真实执行 {passed + warned + failed}"
        f"（通过 {passed} / 告警 {warned} / 不通过 {failed}）"
        f" | 未能执行 {broken} | 跳过 {skipped} | 总耗时 {total_ms}ms",
        "",
        f"结论: {conclusion}",
    ]
    lines.append("")
    lines.append("---")
    lines.append(PR_COMMENT_FOOTER)
    return "\n".join(lines)


# entry 聚合模式：脚本检查结果落盘文件（entry.py 注入；设置时脚本不单独回传评论，
# 由入口把全部检查项合并成每个 PR 一条评论统一回传）
RESULT_FILE_ENV = "PRCHECK_RESULT_FILE"


def result_file_path() -> Optional[str]:
    """读取 entry 注入的结果文件路径；未注入（脚本独立运行）返回 None"""
    return os.getenv(RESULT_FILE_ENV, "").strip() or None


def dump_result_file(outcomes: List[PRCheckOutcome], script_name: str,
                     check_name: str, hit_kind: str) -> Optional[str]:
    """
    脚本检查结果落盘（entry 聚合模式）：PRCheckOutcome 含命中明细整体序列化
    :return: 落盘路径；非聚合模式（未注入环境变量）返回 None
    """
    path = result_file_path()
    if not path:
        return None
    payload = {
        "script": script_name,
        "check_name": check_name,
        "hit_kind": hit_kind,
        "prs": [asdict(o) for o in outcomes],
    }
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("检查结果已写入聚合文件: %s（%s 个 PR）", path, len(outcomes))
    return path


def load_result_file(path: str) -> Dict:
    """
    读取脚本落盘的检查结果（entry 聚合用），还原为结构化对象

    :return: {"script": str, "check_name": str, "hit_kind": str,
              "outcomes": [PRCheckOutcome(含 hit_details=[CheckHit])]}
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    outcomes = []
    for item in data.get("prs", []):
        pr_item = item.get("pr") or {}
        outcomes.append(PRCheckOutcome(
            pr=PRRef(url=pr_item.get("url", ""), owner=pr_item.get("owner", ""),
                     repo=pr_item.get("repo", ""), pr_id=pr_item.get("pr_id", "")),
            rc=int(item.get("rc", 0)),
            hits=int(item.get("hits", 0)),
            files=int(item.get("files", 0)),
            note=item.get("note", ""),
            status=item.get("status", ""),
            result=item.get("result", ""),
            duration=float(item.get("duration", 0.0)),
            checked_at=item.get("checked_at", ""),
            hit_details=[CheckHit(**h) for h in item.get("hit_details") or []],
            comment_worthy=bool(item.get("comment_worthy", True)),
        ))
    return {
        "script": data.get("script", ""),
        "check_name": data.get("check_name", ""),
        "hit_kind": data.get("hit_kind", "word"),
        "outcomes": outcomes,
    }


def print_err(message: str) -> None:
    """错误信息输出到标准错误流（检查脚本共用）"""
    print(message, file=sys.stderr)


def run_pr_check_script(script_name: str, check_name: str, banner_note: str,
                        check_factory: Callable[[GitCodePRClient, Optional[str]],
                                                Callable[[PRRef], PRCheckOutcome]],
                        hit_kind: str = "word") -> int:
    """
    检查脚本公共主流程（账号等逐 PR 检查脚本共用；各脚本只保留领域检查函数）

    流程：入参解析（命令行参数 > 环境变量 pr_list）→ 多 PR 解析 → 同仓库多 PR 校验
    （输入问题，退出码 2）→ 横幅打印 → API 客户端 → check_factory 构造逐 PR 检查闭包
    → 逐 PR 独立检查（报告独立渲染）→ 脚本级汇总打印 → 退出码聚合
    → entry 聚合模式下结果落盘（脚本不单独回传评论，由入口合并回传）。

    :param script_name:  脚本名（CLI 用法提示用）
    :param check_name:   检查名（横幅/汇总/合并评论用，如「账号信息检查」）
    :param banner_note:  横幅补充说明（如「（仅账号信息）」）
    :param check_factory: (client, repo_root) → (pr → PRCheckOutcome) 逐 PR 检查闭包工厂；
                         repo_root 为 --repo-root 参数（账号检查等按需使用）
    :param hit_kind:     命中类型渲染（word / account，合并评论明细分节用）
    :return: 聚合退出码（EXIT_* 之一，worst_rc 聚合）
    """
    client = None
    try:
        # 1. 入参获取（命令行参数 > 环境变量 pr_list）
        raw_links, username, repo_root = parse_cli_args(sys.argv[1:], script_name)
        if not raw_links.strip():
            raw_links = os.getenv("pr_list", "")
        if not raw_links.strip():
            print_err("错误: 未获取到 PR 链接。")
            print_err("请通过命令行参数传入 PR 链接（支持逗号分隔多个），"
                      "或在 CI 中注入环境变量 pr_list（entry.py 无参调用的数据来源）")
            return EXIT_ERROR
        if username:
            logger.info(f"指定使用的GitCode用户: {username}")

        # 2. 解析多个 PR 链接（清洗 + 逐链接格式校验）
        try:
            prs = parse_pr_refs(raw_links)
        except PRInputError as e:
            print_err(f"错误: {e}")
            return EXIT_ERROR

        # 3. 同仓库多 PR 校验：输入问题，报错并返回退出码 2（不执行任何检查）
        dups = find_same_repo_prs(prs)
        if dups:
            print_err("错误: pr_list 中存在同仓库的多个 PR，属于输入问题"
                      "（同仓库的 PR 请逐个触发检查，多个 PR 仅支持来自不同仓库）:")
            for repo, group in dups.items():
                for pr in group:
                    print_err(f"  - 仓库 {repo}: {pr.url}")
            return EXIT_ERROR

        print("=" * 60)
        print(f" GitCode PR {check_name}开始{banner_note}")
        print(f"   PR 链接: {', '.join(p.url for p in prs)}")
        print(f"   Python: {sys.executable}")
        if not pr_comment_enabled():
            print("   PR 评论回传: 已关闭（WORDSTOOL_PR_COMMENT=0）")
        print("=" * 60)

        # 4. 初始化 API 客户端并构造领域检查闭包（账号开关等由各脚本准备）
        client = GitCodePRClient(username=username)
        check = check_factory(client, repo_root)

        # 5. 逐 PR 独立检查（各 PR 互不影响，报告独立回传各自的 PR 评论）
        outcomes: List[PRCheckOutcome] = []
        for i, pr in enumerate(prs, 1):
            print(f"\n[{i}/{len(prs)}] 检查 PR: {pr.url}")
            outcomes.append(check(pr))

        # 6. 汇总（脚本级汇总打印 + 退出码聚合）
        print(render_script_summary(check_name, outcomes))
        overall = EXIT_OK
        for o in outcomes:
            overall = worst_rc(overall, o.rc)

        # 7. entry 聚合模式：结果落盘（脚本不单独回传评论，由入口合并成每个 PR 一条评论）
        if result_file_path():
            dump_result_file(outcomes, script_name, check_name, hit_kind)
        return overall

    except SystemExit:
        raise
    except Exception as e:
        # 未捕获异常 = 脚本内部错误（entry.py STATUS[3]）：兜底返回 3，
        # 而非 Python 默认退出码 1 被入口误判为「不通过」
        logger.error(f"❌ 脚本内部错误: {str(e)}", exc_info=True)
        return EXIT_INTERNAL
    finally:
        # 确保释放网络资源
        if client:
            client.close_session()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s - %(levelname)s - %(message)s")
    # 退出码（统一约定，见文件头）: 0=全部成功 / 2=输入问题或请求失败 / 3=脚本内部错误（本 demo 兜底）
    exit_code = 0
    prs: List[PRRef] = []

    try:
        prs = get_pr_list()
        print(f"[方法1][OK] 共解析到 {len(prs)} 个 PR:")
        for pr in prs:
            print(f"  {pr}  <-  {pr.url}")
    except PRInputError as e:
        print(f"[方法1][ERROR] {e}")
        exit_code = 2          # 输入问题（pr_list 未设置/非法）→ 2，与统一退出码约定一致

    try:
        files = get_pr_file_paths()
        total = sum(len(v) for v in files.values())
        print(f"[方法2][OK] 共 {len(files)} 个类别、{total} 个文件:")
        for cat, paths in files.items():
            print(f"  [{cat}] {len(paths)} 个文件:")
            for p in paths:
                print(f"    - {p}")
    except PRInputError as e:
        print(f"[方法2][ERROR] {e}")
        exit_code = 2          # 输入问题 → 2

    try:
        changes = get_change_info()
        print(f"[方法3][OK] 共 {len(changes)} 个仓库:")
        for repo_key, rc in changes.items():
            print(f"  仓库「{rc.name}」(path={rc.path}):")
            for ctype, paths in rc.changed_file_list.items():
                print(f"    [{ctype}] {len(paths)} 个文件:")
                for p in paths:
                    print(f"      - {p}")
    except PRInputError as e:
        print(f"[方法3][ERROR] {e}")
        exit_code = 2          # 输入问题 → 2

    # 方法4: 拉取 PR commit（PR 列表来自方法1，Token 内置）
    if prs:
        try:
            commit_map = get_pr_commits()
            for url, commits in commit_map.items():
                print(f"[方法4][OK] {url}: 共 {len(commits)} 条 commit")
                for c in commits[:3]:
                    first_line = c.message.splitlines()[0] if c.message else ""
                    print(f"    {c.sha[:8]} {first_line}")
                if len(commits) > 3:
                    print(f"    ...（共 {len(commits)} 条）")
        except (PRRequestError, PRInputError) as e:
            print(f"[方法4][ERROR] {e}")
            exit_code = 2
    else:
        print("[方法4][SKIP] 方法1未解析到 PR，跳过 API 拉取")

    # 方法5: 拉取 PR 文件修改 diff（PR 列表来自方法1，Token 内置）
    if prs:
        try:
            file_map = get_pr_files()
            for url, files in file_map.items():
                total_added = sum(len(f.added_lines) for f in files)
                total_removed = sum(len(f.removed_lines) for f in files)
                print(f"[方法5][OK] {url}: 共 {len(files)} 个文件（+{total_added}/-{total_removed} 行）")
                for f in files[:3]:
                    print(f"    [{f.status}] {f.filename}")
                if len(files) > 3:
                    print(f"    ...（共 {len(files)} 个）")
        except (PRRequestError, PRInputError) as e:
            print(f"[方法5][ERROR] {e}")
            exit_code = 2
    else:
        print("[方法5][SKIP] 方法1未解析到 PR，跳过 API 拉取")

    # 方法6: 拉取 PR 详情（PR 列表来自方法1，Token 内置）
    if prs:
        try:
            detail_map = get_pr_detail()
            for url, d in detail_map.items():
                print(f"[方法6][OK] {url}: state={d.get('state')}  {d.get('title', '')}")
        except (PRRequestError, PRInputError) as e:
            print(f"[方法6][ERROR] {e}")
            exit_code = 2
    else:
        print("[方法6][SKIP] 方法1未解析到 PR，跳过 API 拉取")

    # 方法7: 按 ref 拉取 raw 文件（示例: 第一个 PR 所在仓库 master 的 README.md）
    if prs:
        try:
            first = prs[0]
            content = get_raw_file(f"{first.owner}/{first.repo}", "README.md", ref="master")
            head = [l for l in content.splitlines() if l.strip()][:3]
            print(f"[方法7][OK] {first.owner}/{first.repo}/README.md@master: "
                  f"{len(content)} 字符，前 3 行: {head}")
        except (PRRequestError, PRInputError) as e:
            print(f"[方法7][ERROR] {e}")
            exit_code = 2
    else:
        print("[方法7][SKIP] 方法1未解析到 PR，跳过 raw 拉取")

    raise SystemExit(exit_code)
