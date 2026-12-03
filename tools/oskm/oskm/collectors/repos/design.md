# Repos 采集器设计

schema 1.0.0 | 依赖：无

## 输入

入口是 `.repo/manifest.xml`，它记录实际同步的是哪份清单（`repo init -m <name>`）。新版 repo 把它写成**普通文件**（内容只有一条 `<include>`，见 `XmlManifest.Link`），旧版写成指向 `.repo/manifests/` 内清单的 symlink；两种形态都认，也认直接声明 `<project>` 的实体清单，以及只有 `.repo/manifest.xml`、没有 `.repo/manifests/` 目录的工作空间。`manifest.xml` 缺失时退回 `.repo/manifests/default.xml`；`manifest.xml` 存在但 include 目标没落地（陈旧入口）时同样退回，不让它挡住真正在那儿的清单。

`<include>` 按 repo 的规则相对 `.repo/manifests/` 解析，而不是相对发起 include 的文件；该处找不到时再按发起文件所在目录试一次，兼容把名字写成 `manifests/<name>.xml` 的实体 `manifest.xml`。`<default>` 的 `remote`/`revision` 跨 include 继承。每个 `<project>` 声明一个仓：

```xml
<project groups="default,ohos:standard" name="ability_ability_base"
         path="foundation/ability/ability_base" remote="gitcode" revision="master"/>
```

每仓的 HEAD commit 通过直接读 `.git/HEAD` 获取（跟随 gitdir 指针到 `.repo/projects/`），无子进程。remote URL 读取 `.git/config` 的第一个 `[remote "..."]` 段，因此 `gitcode`、`OH`、`TC`、`kirin_CR` 等不同 remote 命名都可采集。OpenHarmony CI 会把单层产品的下载地址改写为 VPCEP；采集器将其归一化为公开 GitCode URL，两层内部构建则保留 VPCEP 原值。

无 `.repo/` 目录时静默产出零行，不降级。

## 表结构

```sql
CREATE TABLE repos (
    id          INTEGER PRIMARY KEY,
    scan_id     INTEGER NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    path        TEXT NOT NULL,
    remote      TEXT,
    remote_url  TEXT,
    revision    TEXT,
    groups      TEXT,
    clone_depth INTEGER,
    head_commit TEXT,
    UNIQUE (scan_id, name)
);
```

索引：path、remote、revision。

## 查询接口

```python
# 按仓名、路径、groups 过滤
query.list_repos(filters=RepoFilter(names=('ability_ability_base',),
                                     paths=('foundation/ability/',),
                                     groups=('ohos:mini',)))

# label/path 最长前缀匹配（支持嵌套仓）
index = RepoIndex(repos)
index.match_label('//foundation/ability/ability_base:base')  # → 仓 ability_ability_base
index.match_path('foundation/ability/ability_base/sub/dir')  # → 同上
index.locate(label='//...', path='foundation/...', name='ability_ability_base')
```

匹配规则：所有仓路径按长度降序排列，第一个满足 `directory == repo_path` 或 `directory.startswith(repo_path + '/')` 的即为归属仓。

## issue 规则

| 条件 | issue |
| --- | --- |
| `.repo/` 不存在（既无 `manifests/` 也无 `manifest.xml`） | 不发 issue，静默产出零行 |
| 两个入口都没有，或 include 链断裂且无备选入口 | 采集器 `failed`，`collector_runs.error` 记 `FileNotFoundError`；下游按 `REPO_INDEX_UNAVAILABLE` 处理 |
| include 链成环（实体 `manifest.xml` 可能 include 自己） | 采集器 `failed`，error 记 `manifest include cycle at …`，不递归到栈溢出 |
| manifest 中 path 不在 project.list | `REPO_NOT_IN_LIST` |
| HEAD commit 读取失败 | `GIT_HEAD_UNAVAILABLE` |
| remote URL 读取失败 | `REMOTE_URL_UNAVAILABLE` |
