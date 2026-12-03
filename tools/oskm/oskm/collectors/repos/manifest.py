#!/usr/bin/env python3
# coding=utf-8

#
# Copyright (c) 2021-2026 Huawei Device Co., Ltd.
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
#
"""Recursive repo manifest parser: include chains, remotes and projects.

`.repo/manifest.xml` names the manifest that was actually synced. Current repo
writes it as a **regular file** holding a single `<include>` (see
`XmlManifest.Link`: "This file is interpreted as if it existed inside the
manifest repo"); older repo wrote a symlink into `.repo/manifests/`. Both
shapes are accepted, as is a materialised manifest that declares `<project>`s
directly and workspaces that carry no `.repo/manifests/` directory at all.

Includes are resolved relative to the manifests directory, not relative to the
file doing the include, matching the repo tool's resolution rule. A name that
does not resolve there is also tried relative to the including file, which
covers real `.repo/manifest.xml` files that spell out `manifests/<name>.xml`.
"""
import xml.etree.ElementTree as ET
from pathlib import Path


def parse(manifest_dir, entry='default.xml'):
    """Parse the manifest include chain, returning (projects, remotes).

    manifest_dir: path to .repo/manifests/; need not exist when the workspace
        only carries a materialised .repo/manifest.xml
    entry: filename within manifest_dir to start from when .repo/manifest.xml
        is absent (default: default.xml)

    <default> attributes are inherited across includes: a sub-manifest
    that does not redeclare <default> keeps the parent's remote/revision.
    """
    # Lexical parent: `.repo/manifests` may itself be a symlink, and resolving
    # first would look for manifest.xml next to its target instead of in .repo/.
    manifest_dir = Path(manifest_dir)
    wrapper = manifest_dir.parent / 'manifest.xml'
    candidates = [p for p in (wrapper, manifest_dir / entry) if p.is_file()]
    if not candidates:
        raise FileNotFoundError(
            f'no repo manifest: neither {wrapper} nor {manifest_dir / entry} exists')
    missing = None
    for start in candidates:
        records = ({}, {})
        try:
            _parse(start, manifest_dir, {}, records)
        except FileNotFoundError as exc:
            # A stale entry (its include target was never materialised) must not
            # hide the manifest that is actually there: try the next candidate.
            missing = exc
            continue
        return records
    raise FileNotFoundError(f'no usable repo manifest under {manifest_dir}') from missing


def _include_path(name, current, manifest_dir):
    """Resolve one <include name>: manifests dir first (repo's rule), then the
    including file's own directory (materialised .repo/manifest.xml).
    """
    for base in (manifest_dir, current.parent):
        candidate = base / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f'manifest include not found: {name} (from {current})')


def _parse(path, manifest_dir, inherited, records, ancestors=()):
    """Fill records, a (projects, remotes) pair shared by the whole chain."""
    # A real .repo/manifest.xml can resolve an include of itself (or a cycle
    # further down the chain); report it instead of recursing until the stack
    # blows. Only ancestors count, so a repeated include is still honoured.
    projects, remotes = records
    resolved = path.resolve()
    if resolved in ancestors:
        raise ValueError(f'manifest include cycle at {path}')
    ancestors = ancestors + (resolved,)
    root = ET.parse(path).getroot()
    for r in root.findall('remote'):
        remotes[r.get('name')] = dict(r.attrib)
    default = root.find('default')
    merged = dict(inherited)
    if default is not None:
        merged.update(default.attrib)
    for inc in root.findall('include'):
        _parse(_include_path(inc.get('name'), path, manifest_dir),
               manifest_dir, merged, records, ancestors)
    for p in root.findall('project'):
        attrs = dict(p.attrib)
        attrs.setdefault('remote', merged.get('remote'))
        attrs.setdefault('revision', merged.get('revision'))
        projects[attrs['name']] = attrs
