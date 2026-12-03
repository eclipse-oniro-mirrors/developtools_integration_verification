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
"""Repos collector: parse repo manifest and collect git metadata per repository.

Root-level collector with no dependencies. Reads the repo manifest entry
(.repo/manifest.xml, regular file or symlink, falling back to
.repo/manifests/default.xml) and its XML include chain for project declarations,
then reads git metadata per repo (HEAD commit, remote URL).

The lookup interface supports label/path matching with longest-path-first
for nested repos.
"""
import re
from pathlib import Path

from . import manifest as manifest_parser
from .git_info import collect_all
from .lookup import RepoIndex
from .models import RepoFilter
from .query import RepoQuery
from ...core.framework import BaseCollector, ScanContext, register
from ...core.io import canonical
from ...core.models import RequestError, ScanResult, ScanRequest
from oskm_schema.repos import REPOS


_VPCEP_OPENHARMONY = re.compile(
    r'^https?://vpcep-[^/]+\.huaweicloud\.com/openharmony/',
    re.IGNORECASE,
)


def _public_remote_url(remote_url, product):
    """Use the public GitCode URL for single-level products.

    OpenHarmony CI rewrites repo download URLs to a VPCEP endpoint. Two-level
    products are internal builds and keep that endpoint unchanged.
    """
    if not remote_url or '/' in product:
        return remote_url
    return _VPCEP_OPENHARMONY.sub(
        'https://gitcode.com/openharmony/', remote_url)


class ReposContext(ScanContext):
    """Workspace roots for the repos collector."""

    def setup(self):
        """Resolve .repo roots; a materialised manifest.xml alone is enough."""
        self.repo_dir = self.workspace / '.repo'
        self.manifests_dir = self.repo_dir / 'manifests'
        self.manifest_entry = self.repo_dir / 'manifest.xml'
        # A materialised .repo/manifest.xml is enough: some workspaces carry no
        # .repo/manifests/ checkout at all.
        self.repo_available = (self.manifests_dir.is_dir()
                               or self.manifest_entry.is_file())
        if self.repo_available:
            entry = (self.manifest_entry if self.manifest_entry.is_file()
                     else self.manifests_dir / 'default.xml')
            self.inputs.add(str(entry))


@register
class ReposCollector(BaseCollector):
    """Parse the repo manifest and collect per-repo git metadata."""
    NAME = 'repos'
    DESCRIPTION = 'Parse repo manifest and collect git metadata per repository'
    DEPENDS_ON = ()
    SCHEMA_VERSION = '1.0.0'
    TABLES = (REPOS,)
    CONTEXT_TYPE = ReposContext
    EXPORT_ORDER = 'name'
    RESULT_FIELD = 'repos'
    ROLE = 'repo'

    def collect(self, ctx):
        """Emit one repos row per manifest project, with git metadata attached."""
        if not ctx.repo_available:
            return  # not a repo workspace; produce zero rows, stay complete
        projects, remotes = manifest_parser.parse(ctx.manifests_dir)
        project_list_path = ctx.repo_dir / 'project.list'
        listed = set()
        if project_list_path.is_file():
            listed = set(line.strip() for line in project_list_path.read_text().splitlines() if line.strip())
        ctx.progress('manifest', len(projects), len(projects))

        git_data = collect_all(ctx.workspace, [p['path'] for p in projects.values()])

        for name, attrs in sorted(projects.items()):
            ctx.check()
            path = attrs.get('path', name)
            pointer = '/' + name
            record = dict(attrs)

            if listed and path not in listed:
                ctx.issue(ctx.repo_dir, 'REPO_NOT_IN_LIST', pointer)

            info = git_data.get(path, {})
            if info.get('head_commit') is None:
                ctx.issue(ctx.workspace / path, 'GIT_HEAD_UNAVAILABLE', pointer)
            if info.get('remote_url') is None:
                ctx.issue(ctx.workspace / path, 'REMOTE_URL_UNAVAILABLE', pointer)

            clone_depth = attrs.get('clone-depth')
            row = dict(
                name=name,
                path=path,
                remote=attrs.get('remote'),
                remote_url=_public_remote_url(
                    info.get('remote_url'), ctx.request.product),
                revision=attrs.get('revision'),
                groups=attrs.get('groups'),
                clone_depth=int(clone_depth) if clone_depth and clone_depth.isdigit() else None,
                head_commit=info.get('head_commit'),
            )
            ctx.emit('repos', row)

    def scope(self, ctx):
        """Name the manifest source that was actually read."""
        return ('.repo/manifests' if ctx.manifests_dir.is_dir()
                else '.repo/manifest.xml')

    @classmethod
    def export_record(cls, row, connection, scan_id):
        """Publish the manifest declaration plus the collected columns."""
        from ...core.export import record_from_row
        return record_from_row(row, cls.TABLES[0])
