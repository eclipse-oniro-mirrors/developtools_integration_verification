# 自定义门禁接入指南

> **适用读者**：业务仓维护者——想在任意 OpenHarmonyAI 仓里增加自己的 PR 门禁，但不修改 `oh-cicd` 引擎。
>
> 本文是**业务仓接入的权威说明**。引擎 API（`common.py` 方法1~7）、中央检查（`checks/`）与入口维护见 [README](../README.md)。
>
> **权威源约定**：退出码 `0/1/2/3/4` 的基础语义以 [README#script-exit-codes](../README.md#script-exit-codes) 为权威；错误信息三段式规范以本文 [错误信息三段式规范](#error-message-spec) 为权威。交叉处只引用锚点，不复制正文。

## 1. 它是什么：pipeline-as-code

对齐 GitHub Actions 的 pipeline-as-code 模式：

- **「怎么跑」在平台**：`oh-cicd` 的 dispatcher 负责发现声明、校验命令、执行脚本、汇总结果、回传 PR 评论；
- **「跑什么」在被检仓**：业务仓用 `.gitcode/ci/` 声明自己的检查项，用 `.gitcode/scripts/` 放检查逻辑；
- `.gitcode` ≈ `.github`，`.gitcode/ci/` ≈ `.github/workflows/`，`.gitcode/scripts/xxx.py` ≈ action 本体。

业务仓接入是**零登记**的：

- 不需要修改 `oh-cicd` 的 `CHECK_SCRIPTS`，也不需要提交 PR 到本仓；
- 检查脚本是独立进程，**不 import `common.py`**，只通过参数和环境变量获取输入；
- 没有 `.gitcode/ci/` 声明的仓会被静默跳过，行为与未接入前完全一致。

## 2. 运行时如何发现（你只需要知道这些）

1. CI 把本次 PR 涉及的每个仓库检出到工作区（PR 合入态），并注入 `PR_FILE_PATHS`（键=仓标识）和 `change_info.json`（键=仓库路径）；
2. dispatcher 取这两个输入源键的并集，逐仓探测 `<仓>/.gitcode/ci/`；
3. 探测不到声明 → 静默跳过；
4. 探测到 → 加载目录下全部 `*.yaml` / `*.yml` / `*.json` 声明，按声明逐条执行；
5. 执行时 `cwd` 固定为该仓工作区根目录，命令只接受白名单解释器与 `.gitcode/` 内脚本（见 [安全模型](#security-model)）。

你不需要关心 dispatcher 的内部实现，只需要保证：脚本放在 `.gitcode/scripts/`、声明放在 `.gitcode/ci/`、脚本按约定接收参数并返回退出码。

<a id="three-steps"></a>
## 3. 接入三步（业务仓视角）

### 第一步：编写检查脚本 `<仓>/.gitcode/scripts/xxx.py`

脚本必须遵守以下几点：

- **用 argv 接收变更文件**：声明里的 `${CHANGED_PATHS}` 会展开为多个命令行参数，脚本从 `sys.argv[1:]` 读取；
- **独立进程、零框架依赖**：不要 `import common`，不要假设 `oh-cicd` 的目录在 `sys.path` 中；只使用标准库或你能保证存在的依赖；
- **不依赖调用方的注册**：脚本自己就是完整入口，可以单独运行；
- **退出码只用 0/1/2/3**（含义见 [退出码与 warn/strict 矩阵](#exit-code-matrix)），异常必须自己兜住并返回 3，不要让 Python 默认的退出码 1 冒充「检查不通过」；
- **违规信息按三段式输出**：位置、原因、建议，便于自动提取到 PR 评论（见 [错误信息三段式规范](#error-message-spec)）。

最小示例：

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""<仓>/.gitcode/scripts/validate.py"""

import sys


def main(paths):
    bad = []
    for p in paths:
        if p.endswith(".md") and "TODO" in open(p, encoding="utf-8").read():
            bad.append(p)

    if bad:
        for p in bad:
            print(f"- {p}: 文档中仍包含 TODO，请补充内容后重试")
        print(f"[validate] 未通过：{len(bad)}/{len(paths)} 个文件含 TODO")
        return 1

    print(f"[validate] 通过：共检查 {len(paths)} 个文件")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:                       # 自身错误一律 3，避免被当成业务不通过
        print(f"- 检查脚本内部错误：{e}；请联系仓维护者或查看 CI 日志")
        sys.exit(3)
```

### 第二步：编写声明 `<仓>/.gitcode/ci/prcheck.yaml`

先以 `mode: warn` 灰度上线，观察无误报后再转 `strict`：

```yaml
# <仓>/.gitcode/ci/prcheck.yaml
version: 1
checks:
  - id: gate-config                          # 检查标识，同仓必须唯一
    paths: [".gitcode/**", "codespec/**"]    # 触发范围 glob（fnmatch 语义，* 可跨 /）
    command: python3 .gitcode/scripts/validate.py ${CHANGED_PATHS}
    timeout: 120                             # 秒，可选，只能调小（上限=入口全局超时）
    mode: warn                               # warn=命中仅告警 / strict=计入门禁，缺省 warn
```

声明要点：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `version` | 是 | 当前固定为 `1` |
| `checks` | 是 | 非空列表，每项是一条检查 |
| `id` | 是 | 检查标识，同仓内必须唯一 |
| `paths` | 是 | 触发范围 glob 列表；未命中本次变更文件则跳过（➖） |
| `command` | 是 | 解释器 + `.gitcode/` 内脚本路径，支持 `${CHANGED_PATHS}` 占位符 |
| `timeout` | 否 | 秒，正整数；实际执行取 `min(声明值, 入口全局超时)` |
| `mode` | 否 | `warn` 或 `strict`，缺省 `warn` |

补充说明：

- 一个仓可以有多个声明文件（`*.yaml` / `*.yml` / `*.json`），dispatcher 会全部加载；单个文件解析失败只影响该文件；
- `paths` 使用 `fnmatch` 语义，`*` 可以跨 `/`；写 `**` 与写 `*` 在本引擎中效果一致；
- 命令按 **argv 列表**执行（`shlex` 切分，禁止 shell），因此不能写管道、重定向或 `&&`；
- 解析 `.yaml` 需要 PyYAML；没有该依赖的 CI 环境可改用 `.json` 声明文件。

### 第三步：本地自测，再灰度转 strict

在业务仓根目录直接运行脚本，模拟 dispatcher 传参：

```bash
cd <业务仓>
python3 .gitcode/scripts/validate.py path/to/a.md path/to/b.md
echo "exit=$?"
```

也可以模拟环境变量（部分脚本会用 `CHANGED_PATHS` 兜底）：

```bash
cd <业务仓>
CHANGED_PATHS=$'path/to/a.md\npath/to/b.md' \
PRCHECK_DECL_REPO=<仓键> PRCHECK_DECL_ID=gate-config PRCHECK_DECL_MODE=warn \
python3 .gitcode/scripts/validate.py path/to/a.md path/to/b.md
```

自测确认：

1. 正常输入返回 `0`；
2. 构造违规输入返回 `1`，且违规明细能看懂；
3. 缺参数/坏输入返回 `2`，脚本自身异常返回 `3`；
4. 把声明提交到业务仓后，先观察 `warn` 阶段的 PR 评论；确认无误报后，只改本仓声明里的 `mode: strict`，门禁即生效。

## 4. 环境变量与参数

`${CHANGED_PATHS}` 优先展开为 **argv 参数**，这是推荐用法；同时 dispatcher 会注入以下环境变量供脚本自取：

| 名称 | 来源 | 说明 |
| --- | --- | --- |
| `${CHANGED_PATHS}` | 声明命令占位符 | 展开为该仓本次变更文件路径，多个独立 argv 参数 |
| `CHANGED_PATHS` | 环境变量 | 变更文件路径，换行分隔；变更列表较小时注入 |
| `CHANGED_PATHS_FILE` | 环境变量 | 变更列表超过约 32KB 时，完整列表写入临时文件，值为该文件路径（避免 ARG_MAX 启动失败） |
| `PRCHECK_DECL_REPO` | 环境变量 | 当前检查所属仓键（`PR_FILE_PATHS` / `change_info.json` 的键） |
| `PRCHECK_DECL_ID` | 环境变量 | 当前检查的 `id` |
| `PRCHECK_DECL_MODE` | 环境变量 | 当前检查的 `mode`（`warn` / `strict`） |
| `PRCHECK_DECL_SOURCE` | 环境变量 | 声明文件相对路径，便于报错定位 |

`PRCHECK_DECL_*` 是声明元信息的统一前缀（`REPO/ID/MODE/SOURCE`），脚本应把它们当作只读信息使用。

使用建议：

- **优先读 argv**：即使变更列表超大、`CHANGED_PATHS` 未注入，argv 仍然完整；
- 若必须读环境变量，请同时兼容 `CHANGED_PATHS_FILE`：

```python
import os

paths = sys.argv[1:]
if not paths:
    paths = [p for p in os.environ.get("CHANGED_PATHS", "").splitlines() if p]
if not paths:
    path_file = os.environ.get("CHANGED_PATHS_FILE", "")
    if path_file:
        with open(path_file, encoding="utf-8") as f:
            paths = [p for p in f.read().splitlines() if p]
```

<a id="business-script-conventions"></a>
## 5. 业务仓脚本约定（与中央检查的区别）

这是业务仓读者最容易照错的地方：**中央检查脚本和仓内声明脚本是两种接入形态，规则不同**。

| 项目 | 中央检查脚本（登记到 `entry.py`） | 业务仓声明脚本（dispatcher 零登记） |
| --- | --- | --- |
| 登记 | 必须加入 `CHECK_SCRIPTS` | **不登记**，靠 `.gitcode/ci/` 声明发现 |
| 入参 | **不带参数**，输入来自环境变量 / `change_info.json` | **必须接收 `${CHANGED_PATHS}` 参数**，通常从 `sys.argv[1:]` 读取 |
| 依赖 | 可直接 `import common` 用方法1~7 | **独立进程，不 import `common`**；只用标准库或自备依赖 |
| 执行目录 | 中央脚本目录（入口统一设置） | 业务仓工作区根目录 |
| 退出码 | `0/1/2/3/4`（4=告警） | 只用 `0/1/2/3`；告警由声明 `mode: warn` 控制，不要返回 4 |
| 报告 | 控制台 + 合并 PR 评论 | 控制台**全量**透出（CI 构建日志即完整信息）；非 0 时自动提取违规明细进 PR 评论结果列（单元格内折叠块「详情」展开，前 20 条，超出见 CI 日志） |

业务仓脚本的硬性要求：

1. **argv 接参**：把 `${CHANGED_PATHS}` 展开后的路径当作唯一权威输入；不要假设当前目录下一定有 `change_info.json`；
2. **独立进程、零框架依赖**：脚本必须能在业务仓根目录单独运行，不依赖 `oh-cicd` 的 `common.py`；
3. **本地可自测**：用 `python3 .gitcode/scripts/xxx.py <文件...>` 直接验证，不需要先接入 CI；
4. **路径按业务仓相对路径处理**：dispatcher 已把 `cwd` 设到业务仓根目录；
5. **不要读取/打印密钥**：`GITCODE_TOKEN` 及 `*_TOKEN/_SECRET/_PASSWORD/_PASSWD/_KEY/_CREDENTIAL` 类环境变量不会传给声明命令；
6. **控制台输出便于提取**：建议每条违规单独一行并以 `- ` 开头，dispatcher 会把这类行作为 PR 评论「结果」列单元格内折叠块的明细（折叠块最多呈现前 20 条，`…(其余 N 条，见 CI 日志)` 收尾；完整输出已全量透出 CI 构建日志；渲染规则见 [README「中央账号检查行为 — 结果列渲染」](../README.md#中央账号检查行为)）。

> 需要复用 `common.py` 能力（GitCode API、PR 解析等）时，不要直接 import；应在业务仓脚本内自行实现所需的最小逻辑，或由平台提供新的公共能力后再接入。

<a id="exit-code-matrix"></a>
## 6. 退出码与 warn/strict 矩阵

退出码的基础语义（`0/1/2/3/4` 各自代表什么）以 [README#script-exit-codes](../README.md#script-exit-codes) 为权威。业务仓声明脚本在此基础上只使用 `0/1/2/3`，由声明里的 `mode` 决定 `1` 是否拦截：

| 声明检查退出码 | `mode: strict` | `mode: warn` |
| --- | --- | --- |
| `0` 通过 | ✅ 通过 | ✅ 通过 |
| `1` 不通过 | ❌ 计入门禁 | ⚠️ 仅告警，不拦截 |
| `2` 跑不起来（输入/网络/依赖） | 🚫 门禁不完整 | 🚫 门禁不完整（**warn 也拦**） |
| `3` 脚本内部错误 | 🚫 门禁不完整 | 🚫 门禁不完整（**warn 也拦**） |
| 超时 / 崩溃 / 启动失败 / 其他退出码 | 🚫 门禁不完整 | 🚫 门禁不完整（**warn 也拦**） |

解释：

- `warn` 只降级「检查跑成了，且判定不通过」这一种情况；**检查没跑成时，无论 warn 还是 strict 都算门禁不完整**，因为「没检查」不能证明「没问题」；
- 业务脚本返回 `4` 会被 dispatcher 视为异常退出码（门禁不完整），不要用退出码表达告警；告警语义请交给 `mode: warn`；
- 灰度顺序：先 `warn` 观察误报 → 再 `strict` 转强制；只改本仓声明的一个字段，无需改动 `oh-cicd`。

<a id="security-model"></a>
## 7. 安全模型（为什么命令受限）

声明文件会被平台自动执行，因此 dispatcher 对「能执行什么」做了白名单限制：

- **解释器白名单**：只允许 `python3` / `python` / `bash` / `sh`（裸名，不允许绝对路径或 `/usr/bin/env`）；
- **脚本路径白名单**：首参必须是 `.gitcode/` 前缀的仓内相对路径；拒绝绝对路径、`..` 逃逸，以及 resolve 后越出仓库目录的路径；
- **参数限制**：参数中出现 shell 元字符（``;|&`<>()$\`` 等）即拒绝，`${CHANGED_PATHS}` 占位符除外；
- **禁止任意命令**：因为脚本必须在 `.gitcode/` 下，curl/wget/ssh 等网络命令无法被直接调用；
- **声明变更审批**：声明文件本身的变更由各仓 `.gitcode/CODEOWNERS` 强制审批兜底（等价且严于 GitHub 对 fork workflow 的审批机制）；
- **secrets 隔离**：`GITCODE_TOKEN` 及 `*_TOKEN/_SECRET/_PASSWORD/_PASSWD/_KEY/_CREDENTIAL` 后缀的环境变量**不透传**给仓声明命令（只记变量名，不回显值）；声明命令需要 Token 时应由各仓自行显式申请；
- **超时保护**：每条声明都有超时，超时杀掉整个进程组（SIGTERM → SIGKILL），防止脚本挂住整条门禁；
- **工作区根目录**：可用环境变量 `PRCHECK_WORKSPACE_ROOT` 覆盖（缺省当前目录，与 `change_info.json` 读取位置一致）；
- **YAML 依赖**：解析 `.yaml` 需要 PyYAML（`pip install pyyaml`）；无该依赖的 CI 环境可改用 `.json` 声明文件。

这些限制的目的是：**让业务仓能声明检查逻辑，但不能借声明执行任意命令或读取平台密钥**。如果你的检查确实需要额外能力，应在业务仓脚本内用受控方式实现，而不是试图绕过白名单。

## 8. 错误信息三段式规范（权威定义）

<a id="error-message-spec"></a>

本规范原为中央检查接入约定的第 5 条，现迁移至指南并作为**权威定义**；中央检查与业务仓声明检查都适用。核心目标：**开发者只看 PR 评论/控制台，就能定位并修复问题，不需要再翻源码或猜规则**。

每条错误/告警信息按三段式组织：

1. **位置（Where）**：文件路径，能取到行号时写 `文件:行号`；多个命中逐条列出。没有文件位置时写清 PR / commit / 检查项。
2. **原因（Why）**：命中了哪条规则/检查项，实际值或行为是什么，期望是什么。不要只写「检查失败」。
3. **建议（How）**：可执行的整改动作；如有豁免方式或文档链接，一并给出。

格式要求：

- 使用中文，避免只输出英文异常或裸堆栈；
- 一条违规一行，建议以 `- ` 开头，便于 dispatcher 自动提取到 PR 评论「结果」列（单元格内折叠块展开呈现；最多前 20 条，`…(其余 N 条，见 CI 日志)` 收尾；完整输出以 CI 构建日志为准）；
- 结尾给一行汇总（命中数/检查数/结论），但汇总不能替代每条违规的三段式信息；
- **不要输出 Token、密码、密钥或其他敏感值**；
- 退出码 `2`（输入/依赖问题）和 `3`（脚本内部错误）的信息同样要说明「哪里不对、调用方/维护者该怎么处理」，不要只抛异常类型。

正面示例：

```text
- codespec/changes/foo/spec.md:42: 命中禁用词「xxx」，该词不允许出现在规格文档中；请删除或改写后重试
- .gitcode/ci/prcheck.yaml: 配置项 checks[0].paths 为空；请至少配置一个 glob，例如 paths: [".gitcode/**"]
[validate] 未通过：2 个问题（共检查 18 个文件）
```

反面示例：

```text
检查失败
Traceback (most recent call last): ...
```

后者没有位置、没有原因、没有整改建议，开发者无法仅凭 PR 评论完成修复，不符合本规范。

## 9. 接入检查清单

提交业务仓 PR 前，逐项确认：

- [ ] 检查脚本位于 `<仓>/.gitcode/scripts/`，可独立运行；
- [ ] 脚本从 `sys.argv[1:]` 接收 `${CHANGED_PATHS}`，不依赖 `common.py`；
- [ ] 退出码只使用 `0/1/2/3`，异常已兜底为 `3`；
- [ ] 违规输出符合三段式，且每条以 `- ` 开头；
- [ ] 声明位于 `<仓>/.gitcode/ci/`，`id` 在本仓唯一；
- [ ] `paths` 能覆盖预期触发的变更，`command` 无 shell 管道/重定向；
- [ ] 首次上线使用 `mode: warn`，观察后再改 `strict`；
- [ ] `.gitcode/` 已配置 `CODEOWNERS` 审批，防止声明被随意修改。

## 相关文档

- 引擎 API、中央检查维护、入口行为：[README](../README.md)
- 退出码基础语义：[README#script-exit-codes](../README.md#script-exit-codes)
- 入口退出码：[README#entry-exit-codes](../README.md#entry-exit-codes)
- design-docs 声明模板：[`examples/design-docs.prcheck.yaml`](../examples/design-docs.prcheck.yaml)
