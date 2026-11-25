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
"""
HotreloadTestDemo 产物归档脚本

职责：
  1) 构建工程，产出 hap；
  2) 把最新的 signed hap 复制为 resource/hap/hotreload_test.hap；
  3) 把工程 outputs 目录里最新的热重载 hqf 复制为 resource/hqf/HotreloadTestDemo.hqf，
     并写一份 .meta.json（含 patch.json 内容与 sha256），供用例核对基线。

说明：
  hqf 只能由 DevEco Studio 的热重载/增量调试构建生成（hvigor 命令行没有 assembleHqf 任务），
  本脚本不伪造补丁，只做「选取最新产物 + 归档 + 记录元信息」。

用法（在 debug_optimization 仓库根目录下）：
  python resource/project/HotreloadTestDemo/make_assets.py            # 构建并归档
  python resource/project/HotreloadTestDemo/make_assets.py --no-build # 只归档现有产物
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
REPO_DIR = PROJECT_DIR.parents[2]                     # debug_optimization
RESOURCE_DIR = REPO_DIR / 'resource'
HAP_OUT_DIR = RESOURCE_DIR / 'hap'
HQF_OUT_DIR = RESOURCE_DIR / 'hqf'
OUTPUT_DIR = PROJECT_DIR / 'entry' / 'build' / 'default' / 'outputs' / 'default'

DEFAULT_HAP_NAME = 'hotreload_test.hap'
DEFAULT_HQF_NAME = 'HotreloadTestDemo.hqf'


ENV_HOME_KEYS = ('DEVECO_HOME', 'DEVECO_STUDIO_HOME')
STUDIO_BASES = ('C:\\Program Files', 'D:\\Program Files', 'C:\\Program Files (x86)')
STUDIO_GLOBS = ('*DevEco Studio*', '*/*DevEco Studio*')
STUDIO_FALLBACK = 'C:\\Program Files\\DevEco Studio'


def home_from_env():
    """环境变量里指定的安装目录，存在才认"""
    for key in ENV_HOME_KEYS:
        value = os.environ.get(key)
        if value and Path(value).is_dir():
            return Path(value)
    return None


def home_in_base(base):
    """某个安装基目录下一到两层的 DevEco Studio 目录"""
    for pattern in STUDIO_GLOBS:
        for candidate in Path(base).glob(pattern):
            if candidate.is_dir():
                return candidate
    return None


def home_in_program_files():
    """按安装基目录顺序找，第一个命中即返回"""
    for base in STUDIO_BASES:
        found = home_in_base(base)
        if found is not None:
            return found
    return None


def studio_home():
    """DevEco Studio 安装目录：环境变量优先，其次探测 Program Files 下一到两层的安装目录"""
    return home_from_env() or home_in_program_files() or Path(STUDIO_FALLBACK)


STUDIO_HOME = studio_home()
STUDIO_SDK = os.environ.get('DEVECO_SDK_HOME') or str(STUDIO_HOME / 'sdk')
HVIGORW = str(STUDIO_HOME / 'tools' / 'hvigor' / 'bin' / 'hvigorw.bat')


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest().upper()


def newest(paths):
    if not paths:
        return None
    return max(paths, key=lambda p: p.stat().st_mtime)


def build():
    env = dict(os.environ)
    env['DEVECO_SDK_HOME'] = STUDIO_SDK
    env.setdefault('JAVA_TOOL_OPTIONS', '-Xmx512m')
    print(f'[build] hvigorw assembleHap in {PROJECT_DIR}')
    proc = subprocess.run(
        [HVIGORW, '--mode', 'module', '-p', 'product=default', '-p', 'module=entry@default',
         'assembleHap', '--no-daemon'],
        cwd=str(PROJECT_DIR), env=env, capture_output=True, text=True, encoding='utf-8',
        errors='replace')
    tail = '\n'.join([line for line in proc.stdout.splitlines() if line.strip()][-8:])
    print(tail)
    if proc.returncode != 0 or 'BUILD SUCCESSFUL' not in proc.stdout:
        print(proc.stderr[-2000:])
        raise SystemExit('[build] FAILED')


def archive_hap(name: str) -> Path:
    signed = [p for p in OUTPUT_DIR.glob('*.hap') if p.name != name]
    signed_signed = [p for p in signed if 'signed' in p.name and 'unsigned' not in p.name]
    src = newest(signed_signed) or newest(signed)
    if src is None:
        raise SystemExit(f'[hap] no hap under {OUTPUT_DIR}')
    HAP_OUT_DIR.mkdir(parents=True, exist_ok=True)
    dst = HAP_OUT_DIR / name
    shutil.copy2(src, dst)
    # hvigorfile.ts 的 emitFinalHapName 钩子在 SignHap 之前执行，outputs 里的同名包可能是旧一轮的，
    # 这里用刚选中的 signed hap 再刷一次，保证 outputs/<name> 与 resource/hap/<name> 同源同哈希。
    out_copy = OUTPUT_DIR / name
    if out_copy != src:
        shutil.copy2(src, out_copy)
    print(f'[hap] {src.name} -> {dst.relative_to(REPO_DIR)}  ({dst.stat().st_size} B)')
    return dst


def pick_hqf():
    """优先取签名后的热重载补丁，其次增量调试补丁。"""
    if not OUTPUT_DIR.exists():
        return None
    names = ['entry_signed_hotReload.hqf', 'entry-default-signed.hqf', 'entry_hotReload.hqf']
    for name in names:
        p = OUTPUT_DIR / name
        if p.is_file():
            return p
    return newest(list(OUTPUT_DIR.glob('*.hqf')))


def archive_hqf(name: str):
    src = pick_hqf()
    if src is None:
        print('[hqf] 未找到任何 hqf，跳过（需先在 DevEco Studio 触发一次热重载构建）')
        return None
    HQF_OUT_DIR.mkdir(parents=True, exist_ok=True)
    dst = HQF_OUT_DIR / name
    shutil.copy2(src, dst)
    patch = {}
    try:
        with zipfile.ZipFile(dst) as z:
            patch = json.loads(z.read('patch.json').decode('utf-8'))
    except Exception as exc:                      # noqa: BLE001 - 归档不应因解析失败中断
        print(f'[hqf] patch.json 解析失败: {exc}')
    hap_ref = OUTPUT_DIR / 'hotreload_test.hap'
    stale = hap_ref.is_file() and src.stat().st_mtime < hap_ref.stat().st_mtime
    meta = {
        'source': str(src.relative_to(REPO_DIR)),
        'mtime': src.stat().st_mtime,
        'size': dst.stat().st_size,
        'sha256': sha256(dst),
        'stale': stale,
        'patch': patch,
    }
    (HQF_OUT_DIR / (name + '.meta.json')).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'[hqf] {src.name} -> {dst.relative_to(REPO_DIR)}  ({dst.stat().st_size} B)')
    if patch:
        app = patch.get('app', {})
        module = patch.get('module', {})
        print(f'[hqf] bundleName={app.get("bundleName")} versionCode={app.get("versionCode")} '
              f'patchVersionCode={app.get("patchVersionCode")} type={module.get("type")}')
        hap = OUTPUT_DIR / 'hotreload_test.hap'
        if hap.is_file() and src.stat().st_mtime < hap.stat().st_mtime:
            print('[hqf] 注意：补丁比 hap 旧，源码改过 UI/接口后补丁会失配，请重新触发一次 Hot Reload')
    return dst


def main():
    parser = argparse.ArgumentParser(description='构建并归档 HotreloadTestDemo 的 hap / hqf')
    parser.add_argument('--hap-name', default=DEFAULT_HAP_NAME)
    parser.add_argument('--hqf-name', default=DEFAULT_HQF_NAME)
    parser.add_argument('--no-build', action='store_true', help='跳过构建，只归档现有产物')
    args = parser.parse_args()

    if not args.no_build:
        build()
    hap = archive_hap(args.hap_name)
    hqf = archive_hqf(args.hqf_name)
    print('\n[done] hap=%s hqf=%s' % (hap, hqf if hqf else '(none)'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
