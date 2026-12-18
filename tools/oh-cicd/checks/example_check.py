#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
example_check.py — 检查脚本模板示例（接入约定见 entry.py 文件头）

演示接入约定:
  - 不接收任何命令行参数，输入全部来自环境变量（common.py 方法1~6）
  - 退出码: 0=通过 / 1=不通过 / 2=跑不起来（输入缺失/网络失败/依赖不满足）
           3=脚本内部错误（未捕获异常兜底）
           4=告警（命中但不拦截，门禁仍算通过，汇总中呈现为 ⚠️）
  - 报告直接打印到控制台

本示例的检查逻辑: 每个 PR 的 commit 提交信息必须非空。
新写检查脚本时复制本文件改名为 xxx_check.py，实现自己的检查逻辑后，
在 entry.py 的 CHECK_SCRIPTS 列表中登记文件名即可。

⚠️ 注意: 未捕获异常时 Python 默认退出码是 1，会被入口当成「不通过」；
   请像本示例一样把异常兜住，脚本自身错误时 return 3。
"""
import sys

from common import get_pr_commits, PRInputError, PRRequestError


def main() -> int:
    try:
        commit_map = get_pr_commits()      # 方法4: PR 列表来自 env pr_list，Token 内置
    except PRInputError as e:
        print(f"[example_check] 输入不合法（CI 没传对环境变量）: {e}")
        return 2
    except PRRequestError as e:
        print(f"[example_check] 拉取失败（网络/权限）: {e}")
        return 2
    except Exception as e:
        print(f"[example_check] 脚本内部错误: {e}")
        return 3

    bad = []
    total = 0
    try:
        for url, commits in commit_map.items():
            for c in commits:
                total += 1
                if not c.message.strip():
                    bad.append(f"{url} {c.sha[:8]}")
    except Exception as e:
        print(f"[example_check] 脚本内部错误: {e}")
        return 3

    if bad:
        for x in bad:
            print(f"[example_check] commit 信息为空: {x}")
        print(f"[example_check] 结论: 未通过（{len(bad)}/{total} 条空提交信息）")
        return 1

    print(f"[example_check] 结论: 通过（共检查 {total} 条 commit，提交信息均非空）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
