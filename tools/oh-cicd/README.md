# prcheck_tool — 引擎与中央检查维护指南

> **读者导航**
> - 给业务仓添加自定义门禁（`.gitcode/ci/` 声明、仓内检查脚本）→ [自定义门禁接入指南](docs/custom-gate-guide.md)
> - 维护本仓引擎（`common.py` 方法1~7、`entry.py`、`dispatcher.py`）或新增中央检查（`checks/`）→ 继续阅读本文
>
> 本文是引擎契约与中央检查维护的权威说明；业务仓接入细节只在指南中维护，避免两类读者互相干扰。

`common.py` 是通用能力脚本：**把 CI 注入的 PR 相关输入统一收口解析，并提供 GitCode API 拉取能力**，供其他脚本 import 调用。

`entry.py` 是**入口脚本**：统一调用所有检查脚本并汇总结果，对外只从它进出。

`gate_stats.py` 是**门禁运行数据回传模块**：入口汇总出门禁结论后，把本次运行的完整数据（结论/计数/逐 PR 逐检查明细/输入原文/配置快照）POST 到中央接口服务（非阻塞遥测，不影响门禁退出码）。

别人对接时不需要关心 CI 环境变量怎么传、JSON 什么格式、怎么清洗校验、怎么发请求——只调 `common.py` 的方法拿结构化结果，把自己的检查逻辑写成脚本登记到 `entry.py` 即可。

| 方法 | 数据来源 | 干什么用 |
| --- | --- | --- |
| 方法1 `get_pr_list()` | 环境变量 `pr_list` | 拿 PR 链接（可能多个），解析成仓库/PR号 |
| 方法2 `get_pr_file_paths()` | 环境变量 `PR_FILE_PATHS` | 拿 PR 修改了哪些文件（类别 → 文件清单） |
| 方法3 `get_change_info()` | 当前路径 `change_info.json` | 拿各仓库的增/删/改文件明细 |
| 方法4 `get_pr_commits()` | GitCode API v5 | 按 pr_list 拉取各 PR 全部 commit（分页） |
| 方法5 `get_pr_files()` | GitCode API v5 | 按 pr_list 拉取各 PR 文件修改 diff（分页，已解析增删行） |
| 方法6 `get_pr_detail()` | GitCode API v5 | 按 pr_list 拉取各 PR 详情（state/title/body 等） |
| 方法7 `get_raw_file()` | GitCode API v5 | 按 owner/repo + path + ref 拉取文件原始内容（raw） |

方法1~3 互相独立、被动接收 CI 注入的输入；方法4~7 主动访问远端（方法4/5/6 的 PR 列表来自 `pr_list`，方法7 独立指定仓库与 ref；Token 内置，无需配置）。

## 快速开始

```python
from common import (
    get_pr_list, get_pr_file_paths, get_change_info, get_pr_commits, get_pr_files,
    PRRef, RepoChange, PRCommit, PRFileDiff, PRInputError, PRRequestError,
)

try:
    prs    = get_pr_list()          # 方法1
    files  = get_pr_file_paths()    # 方法2
    change = get_change_info()      # 方法3
except PRInputError as e:
    print(f"输入不合法: {e}")        # 错误信息可直接展示给 CI/用户
    # 自行决定退出码，比如 sys.exit(3)

try:
    commit_map = get_pr_commits()   # 方法4，PR 列表自动来自 pr_list，Token 内置
    diff_map = get_pr_files()       # 方法5
    detail_map = get_pr_detail()    # 方法6
except PRRequestError as e:
    print(f"拉取失败: {e}")            # 网络/配置/权限问题
```

自检 demo（六个方法一起跑）：

```bash
pr_list="https://gitcode.com/a/b/pull/1" \
PR_FILE_PATHS='{"design-docs": ["x.md"]}' \
python3 common.py
```

---

## 方法1：`get_pr_list()` — 获取 PR 链接

**干什么用**：CI 把 PR 链接放进环境变量 `pr_list`，本方法解析成结构化对象，下游不用自己抠仓库名和 PR 号。

**输入格式**（环境变量格式 `pr_list`）：

- 单个：`https://gitcode.com/ns/repo/pull/123`
- 多个：英文逗号分隔
- 自动清洗：反引号包裹、首尾空白、连续逗号/空片段（CI 注入杂质）
- 支持 `/pull/` 与 `/merge_requests/` 两种链接形式；owner 支持多级命名空间（`org/subgroup/repo`）

**调用与返回**：

```python
prs = get_pr_list()          # → List[PRRef]
```

```python
>>> pr_list="https://gitcode.com/a/b/pull/1, https://gitcode.com/huawei/cloud/demo/merge_requests/2"
>>> get_pr_list()
[PRRef(url='https://gitcode.com/a/b/pull/1', owner='a', repo='b', pr_id='1'),
 PRRef(url='https://gitcode.com/huawei/cloud/demo/merge_requests/2',
       owner='huawei/cloud', repo='demo', pr_id='2')]
```

**PRRef 字段**：

| 字段 | 含义 | 示例 |
| --- | --- | --- |
| `url` | 原始链接（清洗后） | `https://gitcode.com/a/b/pull/1` |
| `owner` | 仓库所属（可为多级） | `a` / `huawei/cloud` |
| `repo` | 仓库名 | `demo` |
| `pr_id` | PR 编号 | `42` |

配套函数 `parse_pr_link(link) -> PRRef`：解析单个链接，规则同上。

**报错**（抛 `PRInputError`）：未设置 / 为空 / 存在非法链接（**全部非法链接一次报齐**，附正确格式示例）。

---

## 方法2：`get_pr_file_paths()` — 获取修改文件清单

**干什么用**：CI 把 PR 修改的文件放进环境变量 `PR_FILE_PATHS`（JSON 对象），本方法校验并返回。类别名不固定（design-docs、源码仓名……），原样透传。

**输入格式**（环境变量 `PR_FILE_PATHS`，JSON 对象）：

```json
{"design-docs": ["codespec/changes/xxx/proposal.md", "codespec/changes/xxx/spec.md"]}
```

**调用与返回**：

```python
files = get_pr_file_paths()   # → Dict[str, List[str]]  类别 → 文件路径列表
all_files = get_all_pr_files()  # → List[str] 所有类别合集（去重、保持顺序）
```

**清洗与校验**：文件路径自动去首尾空白、空白项忽略；空白路径忽略；不合法内容**一次报齐**。

**报错**（抛 `PRInputError`）：未设置 / 为空 / 不是合法 JSON / 顶层不是 JSON 对象 / 类别值不是字符串列表 / 空对象。

---

## 方法3：`get_change_info()` — 获取各仓库增删改文件明细

**干什么用**：CI 在当前目录生成 `change_info.json`，本方法解析出「哪个仓库、修改/新增/删除了哪些文件」。多仓场景通用。

**输入格式**（`change_info.json`，JSON 对象）：

```json
{
  "base/startup/appspawn": {
    "name": "startup_appspawn",
    "changed_file_list": {
      "modified": ["interfaces/innerkits/client/appspawn_msg.c", "..."],
      "added":     ["modules/common/spawn_primitives.c"],
      "deleted":   ["frameworks/core/components/old_widget.cpp"]
    }
  },
  "base/security/selinux_adapter": {
    "name": "security_selinux_adapter",
    "changed_file_list": {"modified": ["sepolicy/base/public/domain.te"]}
  }
}
```

要点：

- 外层 key 是**仓库路径**（如 `base/startup/appspawn`），存进 `RepoChange.path`
- `name` 是**部件名**（如 `startup_appspawn`），缺省或为空时自动用外层 key 兜底
- 变更类型名不写死（modified/added/deleted/renamed...），原样保留

**路径解析优先级**：`json_path` 参数 > 环境变量 `CHANGE_INFO_PATH` > 当前路径 `./change_info.json`

**调用与返回**：

```python
changes = get_change_info()   # → Dict[str, RepoChange]  仓库路径 → 变更信息

rc = changes["base/startup/appspawn"]
rc.path                    # 'base/startup/appspawn'   仓库路径
rc.name                     # 'startup_appspawn'        部件名
rc.files_of("modified")     # → List[str] 指定变更类型的文件列表
rc.files_of("added")       # → List[str]；不存在的类型返回 []
rc.all_files()             # → List[str] 增删改全量合集（去重、保持顺序）
```

**RepoChange 字段/方法**：

| 名称 | 类型 | 含义 |
| --- | --- | --- |
| `path` | str | 仓库路径（JSON 外层 key） |
| `name` | str | 部件名（JSON 的 name 字段，缺省用 path） |
| `changed_file_list` | Dict[str, List[str]] | 变更类型 → 文件列表 |
| `files_of(type)` | 方法 | 取指定类型（modified/added/deleted/...）的文件列表 |
| `all_files()` | 方法 | 全部类型文件合集（去重） |

**报错**（抛 `PRInputError`）：文件不存在（含绝对路径提示）/ 不是合法 JSON / 顶层不是对象 / 仓库缺 `changed_file_list` / 变更类型值不是字符串列表（**所有非法项一次报齐**）/ 空对象。

---

## 方法4：`get_pr_commits()` — 从 GitCode API 拉取 PR commit 列表

**干什么用**：方法1~3 都是被动接收 CI 注入的数据；本方法**主动访问 GitCode API v5**，拉取全部 PR 的 commit（SHA/提交信息/作者/时间）。

**PR 列表来自方法1**：内部自动读环境变量 `pr_list`（多个 PR 逗号分隔），调用方**不需要传任何 PR**，只需配置 Token。

**依赖**：`pip install requests`（方法1~3 不需要；仅调用方法4 时才要求）。

**调用与返回**：

```python
commit_map = get_pr_commits()        # 无需传 PR，自动读 pr_list

# → Dict[str, List[PRCommit]]，key 为 PR 链接
```

```python
>>> commit_map
{'https://gitcode.com/a/b/pull/1': [PRCommit(sha='a1b2c3d4...',
    message='fix: xxx\n\nSigned-off-by: dev <dev@example.com>',
    author='dev', date='2026-11-13T10:00:00+08:00'), ...],
 'https://gitcode.com/huawei/cloud/demo/pull/2': [...]}
```

**PRCommit 字段**：

| 字段 | 含义 |
| --- | --- |
| `sha` | commit SHA |
| `message` | 提交信息（可能多行，含标题与正文） |
| `author` | 作者（优先 commit.author.name，缺省 GitCode 账号 login） |
| `date` | 提交时间 |

**Token 配置**（优先级从高到低，方法4/5/6/7 通用）：

1. 调用时直接传 `token="xxx"` 参数
2. 环境变量 `GITCODE_TOKEN`
3. **内置固定 Token**（固定账号 `liangliang`，已硬编码在 `common.py`，开箱即用，无需任何配置）

需要临时换账号时用前两种方式覆盖；也可用独立函数 `load_gitcode_token(token=...)` 单独取 Token。

> 注意：Token 硬编码在脚本中，若仓库对外公开需评估泄露风险。

**其他可配项**：

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `GITCODE_API_BASE` | `https://api.gitcode.com/api/v5` | API 地址（对接内网代理/测试时可改） |
| `GITCODE_VERIFY_SSL` | `1` | 置 `0` 关闭 SSL 证书校验（内网自签场景） |

**内置行为**：分页拉取（每页 100 条，直到不足一页）；3 次退避重试（针对 429/5xx）；30s 超时；Token 只进请求参数，不打进日志；多个 PR 逐个拉取，**失败的 PR 聚合报错**（错误信息列出失败链接、原因与计数，如 `共 1/2 个`）。

**报错**（抛 `PRRequestError`）：网络失败 / 404（PR 不存在或 Token 无权限）/ 响应非 JSON 或非数组。`pr_list` 未设置/含非法链接时抛 `PRInputError`（即方法1的校验）。

---

## 方法5：`get_pr_files()` — 从 GitCode API 拉取 PR 文件修改 diff

**干什么用**：按 `pr_list` 拉取各 PR 的文件修改，**diff 已解析成带行号的新增/删除行**，可直接对"这次 PR 新写了什么"做检查。PR 列表来自方法1，Token 内置，调用方零输入。

**调用与返回**：

```python
file_map = get_pr_files()        # 无需传 PR，自动读 pr_list

# → Dict[str, List[PRFileDiff]]，key 为 PR 链接
```

**PRFileDiff 字段**：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `filename` | str | 文件路径（兜底顺序 filename → new_path → old_path） |
| `status` | str | `added` / `removed` / `renamed` / `modified`（由 new_file/deleted_file/renamed_file 映射） |
| `diff` | str | unified diff 原文（二进制/超大文件为空） |
| `too_large` | bool | diff 超大未返回（跳过检查的依据） |
| `added_lines` | List[(行号, 内容)] | **新增行**，行号为新文件真实行号 |
| `removed_lines` | List[(行号, 内容)] | 删除行，行号仅为参考值 |

**说明**：
- 二进制/超大文件 diff 为空、`too_large=True`，检查方应跳过并告警
- GitCode 的 `patch` 是对象（diff 在 `patch.diff`），兼容字符串形式（Gitee 风格）
- 独立工具函数 `parse_diff_lines(diff_text) -> (新增行, 删除行)`：纯本地解析 unified diff，不访问网络，可单独使用

**依赖/Token/报错**：与方法4 完全一致（`requests`、内置 Token、分页、聚合报错、`PRInputError`/`PRRequestError`）。

---

## 方法6：`get_pr_detail()` — 从 GitCode API 拉取 PR 详情

**干什么用**：按 `pr_list` 拉取各 PR 的**元信息**（不含代码内容）。PR 列表来自方法1，Token 内置，调用方零输入。

**调用与返回**：

```python
detail_map = get_pr_detail()       # → Dict[str, Dict]，key 为 PR 链接

d = detail_map["https://gitcode.com/a/b/pull/1"]
d["state"]       # 'open' / 'merged' / 'closed'
d["title"]       # PR 标题
d["body"]        # PR 描述全文
d["mergeable"]   # 是否可无冲突合入
d["head"]["ref"] # 源分支
d["base"]["ref"] # 目标分支
```

**典型用途**：
- **状态闸门**：`state != "open"` 的 PR（已合入/已关闭）跳过后续检查，省 API 配额
- 对 PR 标题/描述（`title`/`body`）做内容检查
- 按目标分支（`base`）过滤，如只检查指向 master 的 PR

返回字段以 API 实际响应为准（常含 state/title/body/mergeable/head/base/user/assignees/labels/created_at 等约 30 个字段）。

**依赖/Token/报错**：与方法4/5 完全一致。

---

---

## 方法7：`get_raw_file()` — 按 ref 拉取仓库文件原始内容（raw）

**干什么用**：不检出仓库即可按分支/标签/commit 拉取文件内容（oh-cicd issue #3 §3.6：工作区不可用时探测/读取 `.gitcode/ci/` 声明文件的**回退**取数路径；工作区可用时优先读工作区）。

**调用与返回**：

```python
content = get_raw_file("OpenHarmonyAI/oh-cicd", ".gitcode/ci/prcheck.yaml", ref="main")
# → str（文件文本内容；面向文本文件，二进制会按文本解码返回）
```

**参数**：

| 参数 | 说明 |
| --- | --- |
| `repo` | `owner/name` 仓库全名（owner 支持多级命名空间），必填 |
| `path` | 仓内相对路径（自动去首部 `/`），必填 |
| `ref` | 分支/标签/commit（缺省 `master`；注意各仓默认分支可能不同，如本仓为 `main`） |

**报错**（`PRInputError`：repo 为空/不含 `/`、path 为空、ref 为空；`PRRequestError`：404（文件或 ref 不存在/无权限）、网络失败、非 200）。

**依赖/Token**：与方法4/5/6 完全一致（`requests`、Token 优先级、SSL 开关）。

## 统一错误约定

- **`PRInputError`**：输入类问题（环境变量未设置/为空/格式错误），对应"CI 没把东西传对"
- **`PRRequestError`**：远端类问题（Token 缺失/网络失败/权限不足/响应异常），对应"输入对了但拿不回来"
- 错误信息**中文、含定位信息、可直接展示给 CI/用户**；完整的三段式（位置 → 原因 → 建议）文案规范以 [指南的错误信息规范](docs/custom-gate-guide.md#error-message-spec) 为权威定义，本文不复制正文
- 校验风格：**收集全部非法项后一次报错**（不逐条炸），CI 日志一次看清
- 调用方自行决定退出码映射（demo 里：输入类 → 3，远端类 → 2，可参考）

## 环境变量/常量速查

| 常量 | 值 | 说明 |
| --- | --- | --- |
| `PR_LIST_ENV` | `pr_list` | 方法1 数据来源 |
| `PR_FILE_PATHS_ENV` | `PR_FILE_PATHS` | 方法2 数据来源 |
| `CHANGE_INFO_FILE` | `change_info.json` | 方法3 默认文件名 |
| `CHANGE_INFO_PATH_ENV` | `CHANGE_INFO_PATH` | 方法3 文件路径覆盖 |
| `GITCODE_TOKEN_ENV` | `GITCODE_TOKEN` | 方法4~7 Token 覆盖（默认用内置 Token） |
| `GITCODE_API_BASE_ENV` | `GITCODE_API_BASE` | 方法4~7 API 地址覆盖 |
| `GITCODE_VERIFY_SSL_ENV` | `GITCODE_VERIFY_SSL` | 方法4~7 SSL 校验开关（`0` 关闭） |

---

# 入口脚本 entry.py

所有检查都从入口脚本进出，用法固定、**无任何参数**：

```bash
python3 entry.py
```

## 目录结构

```
prcheck_tool/
├── entry.py               # 入口脚本（唯一调用方）
├── dispatcher.py           # 仓内声明检查分发器（探测 .gitcode/ci/ 并执行，零登记接入）
├── gate_stats.py           # 门禁运行数据回传（gate_run 事件 → 中央接口服务）
├── common.py              # 通用能力脚本（方法1~7 + 统一退出码/多 PR 编排/公共 CLI/API 客户端）
├── examples/               # 接入声明模板（design-docs 试点）
├── docs/
│   └── custom-gate-guide.md # 业务仓自定义门禁接入指南（业务仓视角）
└── tests/                  # 单元测试（python3 tests/test_dispatcher.py / tests/test_checks.py）
└── checks/                # 检查脚本目录（中央全局检查，登记制）
    ├── example_check.py   # 模板示例（复制改名即用）
    └── account_info_check.py      # 账号信息检查（仅 W3 账号；命中即不通过，退出码 1；
                                   #   W3 扫描组件内置于本脚本）
```

## 中央账号检查行为

中央账号检查的行为约定：

- **输入**：环境变量 `pr_list`（多个 PR 用英文逗号分隔）；也支持命令行直接传链接（逗号分隔多个）；
- **同仓库多 PR**：`pr_list` 中同一仓库出现多个 PR 时属**输入问题**，报错并返回**退出码 2**（不执行检查）——同仓库的 PR 请逐个触发；多个 PR 仅支持来自不同仓库；
- **多 PR 独立检查**：每个 PR 独立拉取 diff、独立判定、互不影响；
- **报告回传 PR 评论（合并模式）**：`entry.py` 运行时，各检查脚本把结果落盘（`PRCHECK_RESULT_FILE` 注入），dispatcher 仓声明检查先行执行，入口把**中央检查 + 仓声明检查**合并成每个 PR 一条评论回传（总表格每检查一行 + 检查总结：计数行与结论行；仓声明行按「仓键末段 == PR 仓库名」映射，仓声明检查的告警/不通过/跳过均计入总结）；环境变量 `WORDSTOOL_PR_COMMENT=0` 可关闭回传（本地调试用）；回传失败视为执行出错（退出码 2）——失败构建日志不归档，评论是开发者看到结果的唯一通道；检查脚本独立运行时仍各自回传单检查报告；
- **结果列渲染（通用规则，适用全部检查项，单检查与合并评论一致）**：总表格每检查一行，列序固定为 检查项/状态/结果/命中数/检查文件数/耗时/检查时间；命中明细不单独成节，统一渲染进**结果列单元格内的折叠块**（`<details><summary>`，GitCode 渲染已验证支持）。结果列单元格按以下优先级取其一：
    1. **原样显示**：无命中明细且结果文本未超 `RESULT_CELL_LIMIT`（60 字符）——直接显示结果文本（换行压平、竖线转义，保持表格单行结构）；
    2. **命中明细折叠块**：检查项产出命中明细（`hits` 非空，当前仅账号检查产出）——summary 为结果摘要，展开为编号命中列表（每条命中一行，格式由 `format_hit_item` 统一定义）；
    3. **超限折叠块**：结果文本超过 60 字符（如仓声明检查的违规明细）——summary 为「详情」，展开为完整结果（换行以 `<br>` 分行、HTML 转义防注入）；仓声明检查的违规明细最多呈现 20 条，超出以「…(其余 N 条，见 CI 日志)」收尾，完整输出在 CI 构建日志。
- **检查范围**：只检查 PR diff 的**新增行**（删除行/上下文行不查，避免对"正在删除违规内容"的变更误报）；含 `wordstool:ignore` 的行跳过；PR 非 open 状态跳过该 PR；
- **账号信息命中** → **不通过**（退出码 1，门禁拦截）；commit 信息检查已移除；
- **W3 账号规则**（仅账号检查，命中规则名 `wordstool-w3account`，须为独立单词）：小写带前缀 5 种格式（字母+00/60+6位数字、字母+300+5位数字、wx+6~7位数字、字母+wx+6~7位数字）、大写 `WX`+6~7位数字、纯数字 8 位（60+6位、00+6位、300+5位，无 60 开头 7 位形态）；完整规则与示例见 `checks/account_info_check.py` 文件头；
- **账号开关**（仅账号检查）：`WORDSTOOL_W3_CHECK=0` 关闭账号检查；`WORDSTOOL_W3_BARE_DIGITS=0` 关闭纯数字工号匹配。
- **公共函数归一**：统一退出码（0/1/2/3/4）、多 PR 解析（`parse_pr_refs`）、同仓库多 PR 检测（`find_same_repo_prs`）、检查脚本公共 CLI（`parse_cli_args`）、API 客户端（`GitCodePRClient`，以 PRRef 为参数）、方法4/5/6 批拉取共用编排（`_batch_fetch_pr_data`）、行级豁免标记（`IGNORE_MARKER`）、命中数据类（`CheckHit`/`PRCheckOutcome`）、报告渲染（`render_pr_report`/`render_script_summary`/`print_report`）、检查脚本公共主流程（`run_pr_check_script` + `print_err`，各脚本 main() 的共用实现）均在 `common.py` 唯一定义，`entry.py` 与各检查脚本共用；W3 账号组件内置于 `account_info_check.py`（无独立公共检查模块）。

## 两种接入方式

| 方式 | 适用 | 接入动作 |
| --- | --- | --- |
| **中央登记制**（`checks/` + `CHECK_SCRIPTS`） | 组织级全局检查（账号信息等，对所有仓生效） | 在本仓写脚本 + 登记 |
| **仓内声明制**（`.gitcode/ci/` + dispatcher） | 某个仓的专属检查（业务仓自治） | 业务仓自己加声明文件，**本仓零改动** |

---

# 仓内声明检查（dispatcher，零登记接入）

dispatcher 是本仓引擎的一部分：运行时探测业务仓 `<仓>/.gitcode/ci/` 声明并执行仓专属检查，业务仓无需在本仓登记。**面向业务仓的完整接入说明（pipeline-as-code 理念、三步接入、声明 schema、脚本约定、退出码 warn/strict 矩阵、安全模型、错误信息规范）已迁至 [自定义门禁接入指南](docs/custom-gate-guide.md)**，本文只保留引擎维护视角的最小说明。

- 无 `.gitcode/ci/` 声明的仓静默跳过，行为与旧版完全一致；
- 声明文件支持 `*.yaml` / `*.yml` / `*.json`，逐文件隔离加载；
- 仓声明命令输出**全量**透出 CI 构建日志（不截断，CI 日志即完整信息）；失败/warn 时自动提取 `- ` 开头的违规明细进 PR 评论（前 20 条 + 单条长度 60K 兜底，超出以「…(其余 N 条，见 CI 日志)」收尾）；
- 发现、校验、执行与安全的实现细节见 `dispatcher.py` 模块头；业务仓怎么用见指南。

---

<a id="script-exit-codes"></a>
## 中央检查脚本接入约定（四条，缺一不可）

本约定**只适用于登记到本仓 `entry.py` 的中央检查**。仓内声明脚本是独立进程，按 [指南的业务仓脚本约定](docs/custom-gate-guide.md#business-script-conventions) 执行，不适用「登记」「不带参数」两条。

1. **登记**：脚本放在 `checks/` 目录下，加进 `entry.py` 的 `CHECK_SCRIPTS` 列表（按列表顺序执行）。
   登记写法两种，**可混用**：

   ```python
   CHECK_SCRIPTS = [
       "example_check.py",                  # 纯文件名：汇总中只显示文件名
       ("your_check.py", "你的检查"),        # ← 新脚本在这里登记（推荐）
   ]
   ```

   - `"文件名.py"` —— 不标注功能说明，汇总中只显示文件名
   - `("文件名.py", "功能说明")` —— 汇总展示为「功能说明 文件名」，一眼可读
   - 非法登记项（空名/格式不对）启动即报错，绝不静默跳过
   - dispatcher 的仓内检查无登记处，只显示原名，不受影响

2. **不带参数**：入口调用脚本时**不传任何参数**，所有输入一律从环境变量 / `change_info.json` 获取（即调 `common.py` 的方法1~7）
3. **退出码约定**（只用 0/1 完全兼容，但建议区分 2）：
   - `0` = 通过
   - `1` = 不通过
   - `2` = 执行出错 / 输入问题（网络失败 / 依赖不满足 / 输入缺失或输入违规，如 `pr_list` 未设置或同一仓库出现多个 PR）——**强烈建议区分**，否则「CI 没把 `pr_list` 传对」和「代码真有问题」在门禁上长得一模一样
   - `3` = 脚本内部错误（含用法错误/参数不合法；统一退出码常量 `EXIT_INTERNAL`，唯一定义处 `common.py`）
   - `4` = 告警（命中但不拦截，如仓声明 mode=warn 命中）——门禁仍算通过，汇总中呈现为 ⚠️（issue #6：让 warn 命中对开发者可见）
   - ⚠️ 未捕获异常时 Python 退出码也是 1，会被当成「不通过」——请自己 try/except 兜住，异常时 return 3（见模板示例）
4. **报告直接打印到控制台**，入口脚本原样透出并汇总（账号检查还会把各 PR 的报告回传到对应 PR 的评论）

<a id="entry-exit-codes"></a>
## 入口脚本行为

- 按登记顺序逐个执行（子进程调用，互不影响），某脚本失败/异常**不会中断**后续脚本
- 自动把上级目录加进 `PYTHONPATH`，检查脚本内直接 `import common` 即可
- **超时保障**：每个脚本默认 300s 超时（环境变量 `PRCHECK_TIMEOUT` 可覆盖，`CHECK_TIMEOUTS` 可对个别脚本单独设置）；超时杀掉**整个进程组**（含脚本派生的子进程，SIGTERM → SIGKILL 升级），防止一个死循环脚本挂住整条门禁
- 中央检查跑完后，**dispatcher 自动探测**本次 PR 涉及仓库的 `.gitcode/ci/` 声明并执行仓专属检查（见上文「仓内声明检查」）；探测不到声明的仓静默跳过，零破坏
- 末尾打印汇总表（✅通过 / ⚠️告警(warn) / ❌不通过 / 🚫未能执行 / ➖跳过 + 耗时），并**显式列出哪些检查没跑成**——未执行脚本的「无问题」不可信

入口脚本退出码（优先级 2 > 1）：

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部通过（退出码 4 的告警不拦截门禁，仅呈现为 ⚠️） |
| `1` | 存在判定不通过的检查 |
| `2` | 门禁不完整（存在超时/崩溃/不存在/跑不起来的脚本）——「门禁没跑完整」比「跑出失败」更紧急 |

```
==================================================
 检查结果汇总
   example_check.py                         通过
   your_check.py                            未通过
 结论: ❌ 1/2 个检查未通过/异常
=================================================
```

---

# 门禁运行数据回传（gate_stats）

入口脚本在汇总出门禁结论后，自动把本次运行的完整数据 POST 到中央接口服务
（hooks.openharmonyhub.cn），供门禁统计分析与规则变更归因：

- **非阻塞**：回传是遥测通道，不是检查项——失败只打 ⚠️ 日志、不改门禁退出码；
  `report_gate_run` 兜底捕获一切异常（组装/序列化/网络）绝不上抛，
  `entry.py` 懒加载本模块且调用处再套一层 try/except（模块缺失也不影响门禁）
  （PR 评论回传不同：评论是开发者看到结果的唯一通道，失败算执行出错）
- **幂等**：服务端按 `run_id` 去重，同一 run 重复上报不会重复计数（CI 重试安全）
- **重试**：429/5xx/网络失败退避重试 3 次（1s/2s），4xx 立即失败
- 依赖 `requests`（缺失时跳过并提示，与方法4~7 一致）
- **仓库白名单**：缺省全部上传（`DEFAULT_REPO_WHITELIST = ["*"]`）；
  `PRCHECK_STATS_REPO_WHITELIST` 可收紧（逗号分隔条目，支持 `owner/repo`
  全名、裸仓库名、通配符如 `OpenHarmonyAI/*`）；命中过滤 `prs[]`，
  全不命中或运行无法归因到任何 PR 时跳过整次回传（宁漏勿泄）

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `PRCHECK_STATS_UPLOAD` | `1` | 置 `0` 关闭回传 |
| `PRCHECK_STATS_URL` | `https://hooks.openharmonyhub.cn/openharmonyai-ci/v1/gate-runs` | 接口地址 |
| `PRCHECK_STATS_TOKEN` | 内置 Bearer Token | 鉴权 Token（仓库公开需评估泄露风险，同 `GITCODE_TOKEN`） |
| `PRCHECK_STATS_REPO_WHITELIST` | 内置缺省（`*`，全部上传） | 上传仓库白名单，逗号分隔；条目支持 `owner/repo` 全名、裸仓库名、通配符（如 `OpenHarmonyAI/*`）；置 `*` 全部上传 |
| `PRCHECK_RUN_ID` | `BUILD_TAG` 或 uuid4 | 运行标识（幂等去重键） |
| `PRCHECK_CI_SYSTEM` / `PRCHECK_CI_TRIGGER` / `PRCHECK_CI_BUILD_URL` | 自动探测 | 覆盖 ci 元信息（缺省自动识别 Jenkins/GitLab/GitHub Actions 标准变量） |
| `PRCHECK_TOOL_COMMIT` / `PRCHECK_TOOL_REPO` | git 自动探测 | 覆盖 tool 元信息 |

payload 要点（完整结构与字段说明见 `gate_stats.py` 模块头；示例见 `examples/gate_stats_payload.json`）：

- 顶层：`conclusion`（incomplete > failed > passed_with_warnings > passed）、`counts`
  （与入口控制台汇总同源）、`entry_exit_code`、`duration_ms`、`inputs`（CI 注入原文，
  排查输入问题）、`config`（超时/开关快照）、`tool`（本仓 commit，规则变更归因必需）、
  `ci`（回链构建日志）
- `prs[]`：逐 PR 的 `checks[]`（中央 `central` / 仓声明 `repo_declared`），
  每条含 `status`（五态）、`executed`（三态：真实执行/未能执行/有意跳过）、`rc`
  （原始退出码：2=输入/网络 vs 3=内部错误，PR 评论里分不出来）、`hit_details`
  （★命中行原文：规则/命中词/行内容/行号/文件）、`violations`（仓声明违规**全量**，
  不截断 20 条）、`raw_output`（命令完整 stdout，64KB 上限）、`comment`（评论回传结果）
- 计数口径（⭐前后端一致性）：`checks[].status` 聚合必须与顶层 `counts` 一致——
  中央检查对非开放 PR 的「➖ 跳过」按 **passed** 计（脚本真实执行、退出码 0，
  入口按通过计；跳过原因在 `result`/`note` 文本）；`skipped` 仅用于仓声明 paths
  未命中（`executed=null`）；仓声明检查 `hits`/`files_checked` 为 null，违规计数
  走 `violations_total`；中央检查分列 `script`/`hit_kind`，仓声明分列
  `repo_key`/`check_id`/`mode`/`decl_source`（前端展示字段，缺失会显示成 `mode=?`）
- 数据映射：中央检查逐 PR 结果来自各脚本落盘的 `PRCHECK_RESULT_FILE`；
  脚本崩溃/超时未落盘时由入口合成 broken 条目（携带捕获的控制台输出=崩溃现场）；
  仓声明检查来自 dispatcher 结果元组（含原始 rc/违规全量/完整输出）
- 白名单过滤只作用于 `prs[]`（仓库归属数据）；`counts`/`conclusion` 仍为整次
  门禁的匿名计数（不含仓库身份），白名单本身会记入 `config.stats_repo_whitelist`
- 查看回传结果：`https://hooks.openharmonyhub.cn/openharmonyai-ci/`（简易统计页）；
  `GET /openharmonyai-ci/api/stats` 为聚合数据接口

## 新写一个中央检查脚本（三步）

1. 复制 `checks/example_check.py` 改名为 `xxx_check.py`
2. 把 `main()` 里的检查逻辑换成你的：数据用 `common` 的方法拿；`PRInputError`/`PRRequestError`（输入/网络）返回 2，自身异常返回 3，检查不通过返回 1
3. 在 `entry.py` 的 `CHECK_SCRIPTS` 登记（`"文件名.py"` 或 `("文件名.py", "功能说明")`），执行 `python3 entry.py` 验证

**注意**：中央检查脚本内禁止读 `sys.argv`（约定2）；超时想放宽的脚本在 `entry.py` 的 `CHECK_TIMEOUTS` 里单独设置。业务仓声明脚本的三步接入见 [自定义门禁接入指南](docs/custom-gate-guide.md#three-steps)。


