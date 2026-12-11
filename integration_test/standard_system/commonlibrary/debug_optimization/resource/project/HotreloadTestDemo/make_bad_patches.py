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
make_bad_patches.py —— 生成 J 维度（热重载错误处理）用例需要的「坏补丁」基线

这些补丁只用于验证 quickfix 的拒绝路径，不要求 abc 与当前 hap 匹配，
因此可以直接从任意一份历史 hqf（默认取 resource/hqf/_legacy 下的旧 UI 补丁）派生：
    j01_bundle_mismatch         patch.json 的 bundleName 改成不存在的包
    j02_version_mismatch        patch.json 的 app.versionCode 改成与本机 hap 不一致
    j03_patch_version_rollback  patch.json 的 patchVersionCode 回退到一个很小的值
    j04_corrupt_hqf             丢弃 ets/modules.abc，只留 patch.json（结构不完整）

用法：python resource/project/HotreloadTestDemo/make_bad_patches.py [--source <hqf>]
"""
import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
REPO_DIR = PROJECT_DIR.parents[2]
PATCH_DIR = REPO_DIR / 'resource' / 'hqf' / 'patches'
LEGACY_DIR = REPO_DIR / 'resource' / 'hqf' / '_legacy'


def default_source():
    candidates = sorted(LEGACY_DIR.glob('*.hqf')) if LEGACY_DIR.is_dir() else []
    if not candidates:
        raise SystemExit('[bad] 找不到历史 hqf，请用 --source 指定一份')
    return candidates[0]


def read_entries(src: Path):
    with zipfile.ZipFile(src) as z:
        return [(n, z.read(n)) for n in z.namelist()]


def write_hqf(dst: Path, entries):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            z.writestr(name, data)


def mutate_patch_json(entries, mutator):
    out = []
    for name, data in entries:
        if name == 'patch.json':
            obj = json.loads(data.decode('utf-8'))
            mutator(obj)
            data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        out.append((name, data))
    return out


def main():
    parser = argparse.ArgumentParser(description='生成错误处理用例需要的坏补丁')
    parser.add_argument('--source', default='')
    args = parser.parse_args()
    src = Path(args.source) if args.source else default_source()
    print('[bad] source =', src)
    entries = read_entries(src)

    def set_bundle(obj):
        obj.setdefault('app', {})['bundleName'] = 'com.example.notexist'

    def set_version(obj):
        obj.setdefault('app', {})['versionCode'] = 1000099

    def set_patch_version(obj):
        obj.setdefault('app', {})['patchVersionCode'] = 1000000
        obj['app']['patchVersionName'] = '1000000'

    write_hqf(PATCH_DIR / 'j01_bundle_mismatch.hqf', mutate_patch_json(entries, set_bundle))
    write_hqf(PATCH_DIR / 'j02_version_mismatch.hqf', mutate_patch_json(entries, set_version))
    write_hqf(PATCH_DIR / 'j03_patch_version_rollback.hqf', mutate_patch_json(entries, set_patch_version))
    write_hqf(PATCH_DIR / 'j04_corrupt_hqf.hqf',
              [(n, d) for n, d in entries if not n.endswith('modules.abc')])
    # J07 内部错误：同样丢弃 ets/modules.abc，让 LoadPatch 在解析阶段失败（INTERNAL_ERROR 路径）
    write_hqf(PATCH_DIR / 'j07_internal_error.hqf',
              [(n, d) for n, d in entries if not n.endswith('modules.abc')])
    for p in sorted(PATCH_DIR.glob('*.hqf')):
        print('[bad] %-34s %8d B' % (p.name, p.stat().st_size))
    return 0


if __name__ == '__main__':
    sys.exit(main())
