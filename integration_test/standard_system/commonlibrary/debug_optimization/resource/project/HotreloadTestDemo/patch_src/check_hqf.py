#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# -*- coding: utf-8 -*-
"""校验热重载 hqf 的补丁是否真的覆盖了每一份被测源码。

背景：DevEco 的 hot reload 只把「和上次构建产物有差异」的文件打进补丁。如果某个
源文件在生成 hqf 时仍是 v1（例如 apply_patch.py 刚改完、IDE 还没同步），它就不会
进补丁，运行时表现为「quickfix succeed，但该维度的语义值仍是旧值」——这种失败很
隐蔽（用例只看到断言不符，看不到补丁漏了文件）。

做法：abc（ets/modules.abc）里会保留各源文件的函数名字符串/组件 id 字符串，
拿每个文件的一组专有特征串去 abc 里查，缺了就说明这份补丁没带该文件。

用法：
    python patch_src/check_hqf.py                 # 查 resource/hqf/*.hqf + hap 基线
    python patch_src/check_hqf.py --hqf <路径>   # 只查指定 hqf（仍会对照 hap 基线）
"""

import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent          # .../resource/project/HotreloadTestDemo
RES = PROJECT.parent.parent    # .../resource
DEFAULT_HAP = RES / 'hap' / 'hotreload_test.hap'
DEFAULT_HFQ = RES / 'hqf' / 'HotreloadTestDemo.hqf'

# 每个源文件挑一组「在本文件里定义、且在 v1/v2 都存在」的特征串
MARKS = [
    ('reload/HotreloadScenarios.ets', ['storeText', 'f01()=']),
    ('reload/SymbolTargets.ets', ['NewClass']),
    ('reload/UiProbe.ets', ['probe_d01']),
    ('reload/ClassProbe.ets', ['probe_c05']),
    ('reload/SpecProbe.ets', ['probe_n08']),
    ('reload/PageInfo.ets', ['Page2']),
]


def read_abc(path):
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.endswith('modules.abc')]
        if not names:
            raise SystemExit(f'[error] {path} 里没有 ets/modules.abc')
        return z.read(names[0])


def covered(raw, marks):
    return [m for m in marks if m.encode('utf-8') in raw]


def report(abc_raw, label):
    miss = []
    print(f'[{label}] abc 大小 {len(abc_raw)}')
    for name, marks in MARKS:
        hit = covered(abc_raw, marks)
        ok = len(hit) == len(marks)
        state = '覆盖' if ok else '缺失'
        detail = '特征串齐全' if ok else f'命中 {len(hit)}/{len(marks)}：{", ".join(hit) or "-"}'
        print(f'   {state:<8}{name:<34} {detail}')
        if not ok:
            miss.append(name)
    return miss


def main(argv):
    hqf = DEFAULT_HFQ
    if '--hqf' in argv:
        hqf = Path(argv[argv.index('--hqf') + 1])
    for p in (DEFAULT_HAP, hqf):
        if not p.is_file():
            raise SystemExit(f'[error] 找不到 {p}')

    print(f'[check] hap 基线：{DEFAULT_HAP}')
    baseline_miss = report(read_abc(DEFAULT_HAP), 'hap')
    if baseline_miss:
        print(f'[warn] 基线 hap 自身不含这些文件的特征串，说明特征串选错了：{", ".join(baseline_miss)}')

    print(f'[check] 补丁：{hqf}')
    miss = report(read_abc(hqf), 'hqf')
    if miss:
        print(f'[FAIL] 补丁漏了这些文件：{", ".join(miss)}')
        print('       常见原因：生成 hqf 时该文件还是 v1（IDE 未同步 apply_patch 的改动）。')
        print('       处理：确认源码已是 v2（apply_patch.py --check）→ IDE 里重新同步并生成 hqf。')
        return 1
    print('[ok] 6 份被测源码都在补丁里')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
