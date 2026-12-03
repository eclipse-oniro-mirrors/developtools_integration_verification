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
"""Tests for the repos collector: manifest parsing, git metadata, and lookup."""
import os
import sqlite3
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from oskm.collectors.repos import manifest as manifest_parser
from oskm.collectors.repos.collector import ReposCollector, ReposContext
from oskm.collectors.repos.lookup import RepoIndex
from oskm.collectors.repos.git_info import collect
from oskm.core.models import ScanRequest


def _write(path, content):
    """Create parent directories and write text in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def _init_git(workspace, path):
    """Initialise a one-commit git repo so HEAD and remote reads succeed."""
    repo = workspace / path
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(['git', 'init', '--quiet'], cwd=repo)
    subprocess.check_call(['git', 'config', 'user.email', 'test@test.com'], cwd=repo)
    subprocess.check_call(['git', 'config', 'user.name', 'test'], cwd=repo)
    (repo / 'README.md').write_text('# test\n')
    subprocess.check_call(['git', 'add', '.'], cwd=repo)
    subprocess.check_call(['git', 'commit', '--quiet', '-m', 'init'], cwd=repo)


def _make_manifest(workspace, repos):
    """Build a default.xml + ohos.xml include chain and project.list."""
    manifests = workspace / '.repo' / 'manifests'
    manifests.mkdir(parents=True, exist_ok=True)
    _write(manifests / 'default.xml', textwrap.dedent('''\
        <manifest>
          <remote fetch="https://gitcode.com/openharmony" name="gitcode"/>
          <default remote="gitcode" revision="master"/>
          <include name="ohos.xml"/>
        </manifest>'''))
    project_xml = '<manifest>\n'
    for r in repos:
        groups = r.get('groups', 'default')
        project_xml += f'  <project name="{r["name"]}" path="{r["path"]}" groups="{groups}"/>\n'
    project_xml += '</manifest>\n'
    _write(manifests / 'ohos.xml', project_xml)
    _write(workspace / '.repo' / 'manifest.xml',
           '<manifest>\n  <include name="default.xml"/>\n</manifest>\n')
    project_list = workspace / '.repo' / 'project.list'
    _write(project_list, '\n'.join(r['path'] for r in repos) + '\n')
    return workspace / '.repo'


class ManifestTest(unittest.TestCase):
    """Manifest entry shapes, include chain and default inheritance."""
    def test_include_chain_and_default_inheritance(self):
        """Includes inherit remote/revision from the parent <default>."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            _make_manifest(workspace, [
                {'name': 'ability_base', 'path': 'foundation/ability/ability_base'},
                {'name': 'ace_engine', 'path': 'foundation/arkui/ace_engine'},
            ])
            projects, remotes = manifest_parser.parse(workspace / '.repo' / 'manifests')
            self.assertEqual(len(projects), 2)
            self.assertEqual(projects['ability_base']['remote'], 'gitcode')
            self.assertEqual(projects['ability_base']['revision'], 'master')
            self.assertIn('gitcode', remotes)

    def test_clone_depth(self):
        """clone-depth survives parsing as a manifest attribute."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            manifests.mkdir(parents=True, exist_ok=True)
            _write(manifests / 'default.xml', textwrap.dedent('''\
                <manifest>
                  <remote fetch="https://gitcode.com/openharmony" name="gitcode"/>
                  <default remote="gitcode" revision="master"/>
                  <project name="kernel" path="kernel/linux" clone-depth="1"/>
                </manifest>'''))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="default.xml"/>\n</manifest>\n')
            projects, _ = manifest_parser.parse(workspace / '.repo' / 'manifests')
            self.assertEqual(projects['kernel']['clone-depth'], '1')

    def test_fallback_to_manifest_xml_when_default_missing(self):
        """Internal platform workspaces may have no default.xml; parse() must fall back to
        the .repo/manifest.xml symlink target instead of failing.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            manifests.mkdir(parents=True, exist_ok=True)
            # No default.xml; manifest.xml points at system_general.xml.
            _write(manifests / 'system_general.xml', textwrap.dedent('''\
                <manifest>
                  <remote fetch="https://mirror.example.invalid" name="OH"/>
                  <default remote="OH" revision="master"/>
                  <include name="ohos.xml"/>
                </manifest>'''))
            _write(manifests / 'ohos.xml', textwrap.dedent('''\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>'''))
            (workspace / '.repo' / 'manifest.xml').symlink_to('manifests/system_general.xml')
            projects, remotes = manifest_parser.parse(workspace / '.repo' / 'manifests')
            self.assertEqual(len(projects), 1)
            self.assertEqual(projects['ability_base']['remote'], 'OH')
            self.assertIn('OH', remotes)

    def test_regular_manifest_xml_wrapper_without_default(self):
        """Current repo writes .repo/manifest.xml as a regular file holding one
        <include> (not a symlink). With no default.xml it must still be followed.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'system_general.xml', textwrap.dedent("""\
                <manifest>
                  <remote fetch="https://mirror.example.invalid" name="OH"/>
                  <default remote="OH" revision="master"/>
                  <include name="ohos.xml"/>
                </manifest>"""))
            _write(manifests / 'ohos.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="system_general.xml"/>\n</manifest>\n')
            projects, remotes = manifest_parser.parse(manifests)
            self.assertEqual(list(projects), ['ability_base'])
            self.assertEqual(projects['ability_base']['remote'], 'OH')
            self.assertEqual(projects['ability_base']['revision'], 'master')
            self.assertIn('OH', remotes)

    def test_regular_manifest_xml_names_the_synced_manifest(self):
        """`repo init -m other.xml` leaves default.xml in the checkout, but the
        regular manifest.xml is what was synced: it wins over default.xml.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'default.xml', textwrap.dedent("""\
                <manifest>
                  <project name="not_synced" path="foundation/not_synced"/>
                </manifest>"""))
            _write(manifests / 'product.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="product.xml"/>\n</manifest>\n')
            projects, _ = manifest_parser.parse(manifests)
            self.assertEqual(list(projects), ['ability_base'])

    def test_regular_manifest_xml_with_inline_projects(self):
        """A materialised manifest may declare projects directly, with no
        .repo/manifests/ checkout at all.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            _write(workspace / '.repo' / 'manifest.xml', textwrap.dedent("""\
                <manifest>
                  <remote fetch="https://gitcode.com/openharmony" name="gitcode"/>
                  <default remote="gitcode" revision="master"/>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            projects, remotes = manifest_parser.parse(workspace / '.repo' / 'manifests')
            self.assertEqual(list(projects), ['ability_base'])
            self.assertEqual(projects['ability_base']['remote'], 'gitcode')
            self.assertIn('gitcode', remotes)

    def test_include_relative_to_repo_dir(self):
        """A real .repo/manifest.xml may spell includes out relative to .repo/
        instead of relative to the manifests directory.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'ohos.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="manifests/ohos.xml"/>\n</manifest>\n')
            projects, _ = manifest_parser.parse(manifests)
            self.assertEqual(list(projects), ['ability_base'])

    def test_stale_manifest_xml_falls_back_to_default(self):
        """A manifest.xml whose include target was never materialised must not
        hide the default.xml that is actually there.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'default.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="gone.xml"/>\n</manifest>\n')
            projects, _ = manifest_parser.parse(manifests)
            self.assertEqual(list(projects), ['ability_base'])

    def test_manifests_dir_is_a_symlink(self):
        """.repo/manifests may be a symlink: manifest.xml still lives in .repo/,
        not next to the symlink's target.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            real = workspace / 'manifest_checkout'
            _write(real / 'ohos.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            repo_dir = workspace / '.repo'
            repo_dir.mkdir()
            (repo_dir / 'manifests').symlink_to(real, target_is_directory=True)
            _write(repo_dir / 'manifest.xml',
                   '<manifest>\n  <include name="ohos.xml"/>\n</manifest>\n')
            projects, _ = manifest_parser.parse(repo_dir / 'manifests')
            self.assertEqual(list(projects), ['ability_base'])

    def test_broken_manifest_xml_symlink_falls_back_to_default(self):
        """A dangling manifest.xml symlink must not hide default.xml."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'default.xml', textwrap.dedent("""\
                <manifest>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            (workspace / '.repo' / 'manifest.xml').symlink_to('manifests/gone.xml')
            projects, _ = manifest_parser.parse(manifests)
            self.assertEqual(list(projects), ['ability_base'])

    def test_include_cycle_is_reported(self):
        """A real manifest.xml can include itself: report the cycle instead of
        recursing until the interpreter stack blows.
        """
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            manifests = workspace / '.repo' / 'manifests'
            _write(manifests / 'a.xml', '<manifest><include name="b.xml"/></manifest>')
            _write(manifests / 'b.xml', '<manifest><include name="a.xml"/></manifest>')
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest><include name="a.xml"/></manifest>')
            with self.assertRaises(ValueError):
                manifest_parser.parse(manifests)

    def test_self_including_real_manifest_xml_is_reported(self):
        """A real manifest.xml including itself is a cycle, not a hang."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / '.repo').mkdir()
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest><include name="manifest.xml"/></manifest>')
            with self.assertRaises(ValueError):
                manifest_parser.parse(workspace / '.repo' / 'manifests')

    def test_no_manifest_entry_at_all_raises(self):
        """Neither entry present: report it instead of returning empty."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            (workspace / '.repo' / 'manifests').mkdir(parents=True)
            with self.assertRaises(FileNotFoundError):
                manifest_parser.parse(workspace / '.repo' / 'manifests')


class GitInfoTest(unittest.TestCase):
    """Direct reads of .git/HEAD and .git/config."""
    def test_collect_returns_metadata(self):
        """HEAD commit and remote URL come back from the git dir."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            _init_git(workspace, 'foundation/ability/ability_base')
            repo = workspace / 'foundation/ability/ability_base'
            subprocess.check_call(['git', 'remote', 'add', 'gitcode',
                                   'https://gitcode.com/openharmony/ability_ability_base'], cwd=repo)
            info = collect(workspace, 'foundation/ability/ability_base')
            self.assertIsNotNone(info['head_commit'])
            self.assertIsNotNone(info['remote_url'])

    def test_collect_remote_url_with_any_remote_name(self):
        """Non-default remotes must still yield the first fetch URL."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            _init_git(workspace, 'foundation/ability/ability_base')
            repo = workspace / 'foundation/ability/ability_base'
            subprocess.check_call(['git', 'remote', 'add', 'vendor',
                                   'https://scm.example.invalid/example/project'], cwd=repo)
            info = collect(workspace, 'foundation/ability/ability_base')
            self.assertEqual(
                info['remote_url'],
                'https://scm.example.invalid/example/project')


class ReposCollectorTest(unittest.TestCase):
    """Remote URL normalisation policy per product depth."""
    VPCEP_URL = (
        'https://vpcep-f2878022-9474-4e70-80e2-86fdcbb5ca6d.'
        'cn-north-4.huaweicloud.com/openharmony/ability_base'
    )

    def test_single_level_product_maps_vpcep_remote_to_gitcode(self):
        """Single-level products map the CI VPCEP URL to public GitCode."""
        record = self._collect('wukong100')
        self.assertEqual(
            record['remote_url'],
            'https://gitcode.com/openharmony/ability_base')
        # 只归一化 URL；remote 名称与 commit 是原样采集的事实
        self.assertEqual(record['remote'], 'gitcode')
        self.assertIsNotNone(record['head_commit'])

    def test_two_level_product_keeps_vpcep_remote(self):
        """Two-level internal builds keep the VPCEP URL unchanged."""
        product = 'generic_generic_arm_64only/general_all_phone_standard'
        record = self._collect(product)
        self.assertEqual(record['remote_url'], self.VPCEP_URL)

    def test_non_vpcep_remote_is_passed_through_untouched(self):
        """URLs that are not VPCEP are never rewritten."""
        for url in ('https://gitcode.com/openharmony/ability_base.git',
                    'https://gitlab.example.com/oh/ability_base',
                    'https://szv-open.codehub.example.invalid/mirror/ability_base',
                    'https://vpcep-x.cn-north-4.huaweicloud.com/openharmony-aiad/kb'):
            with self.subTest(url=url):
                record = self._collect('wukong100', remote_url=url)
                self.assertEqual(record['remote_url'], url)

    def _collect(self, product, remote_url=None):
        """Scan a one-repo workspace and return its published row."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        workspace = Path(temporary.name)
        path = 'foundation/ability/ability_base'
        _make_manifest(workspace, [{'name': 'ability_base', 'path': path}])
        _init_git(workspace, path)
        subprocess.check_call(
            ['git', 'remote', 'add', 'gitcode', remote_url or self.VPCEP_URL],
            cwd=workspace / path)

        connection = sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        collector = ReposCollector()
        ctx = ReposContext(
            scan_id=1,
            connection=connection,
            request=ScanRequest(workspace, product),
            collector=collector,
        )
        collector.collect(ctx)
        return ctx.records['repos'][0]


class ReposCollectorManifestShapeTest(unittest.TestCase):
    """End-to-end: a regular .repo/manifest.xml must yield repos rows, not a
    failed collector, with or without a .repo/manifests/ checkout.
    """

    PATH = 'foundation/ability/ability_base'
    URL = 'https://gitcode.com/openharmony/ability_base'

    def test_regular_wrapper_file_with_manifests_checkout(self):
        """Regular wrapper file plus a manifests/ checkout, no default.xml."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self._workspace(Path(tmp))
            _write(workspace / '.repo' / 'manifests' / 'ohos.xml', textwrap.dedent("""\
                <manifest>
                  <remote fetch="https://gitcode.com/openharmony" name="gitcode"/>
                  <default remote="gitcode" revision="master"/>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            _write(workspace / '.repo' / 'manifest.xml',
                   '<manifest>\n  <include name="ohos.xml"/>\n</manifest>\n')
            ctx, collector = self._scan(workspace)
            self._assert_one_repo(ctx)
            self.assertEqual(ctx.records['repos'][0]['revision'], 'master')
            self.assertEqual(collector.scope(ctx), '.repo/manifests')

    def test_inline_manifest_without_manifests_checkout(self):
        """A materialised manifest alone, with no manifests/ checkout."""
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self._workspace(Path(tmp))
            _write(workspace / '.repo' / 'manifest.xml', textwrap.dedent("""\
                <manifest>
                  <remote fetch="https://gitcode.com/openharmony" name="gitcode"/>
                  <default remote="gitcode" revision="master"/>
                  <project name="ability_base" path="foundation/ability/ability_base"/>
                </manifest>"""))
            ctx, collector = self._scan(workspace)
            self._assert_one_repo(ctx)
            self.assertEqual(collector.scope(ctx), '.repo/manifest.xml')

    def _workspace(self, workspace):
        """Prepare a one-repo workspace with git metadata and project.list."""
        _init_git(workspace, self.PATH)
        subprocess.check_call(['git', 'remote', 'add', 'gitcode', self.URL],
                              cwd=workspace / self.PATH)
        _write(workspace / '.repo' / 'project.list', self.PATH + '\n')
        return workspace

    def _scan(self, workspace):
        """Run the repos collector over a workspace and return its context."""
        connection = sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        collector = ReposCollector()
        ctx = ReposContext(
            scan_id=1,
            connection=connection,
            request=ScanRequest(workspace, 'wukong100'),
            collector=collector,
        )
        collector.collect(ctx)
        return ctx, collector

    def _assert_one_repo(self, ctx):
        """Assert exactly one complete, non-degraded repos row."""
        self.assertTrue(ctx.repo_available)
        rows = ctx.records['repos']
        self.assertEqual([r['name'] for r in rows], ['ability_base'])
        self.assertEqual(rows[0]['path'], self.PATH)
        self.assertEqual(rows[0]['remote_url'], self.URL)
        self.assertIsNotNone(rows[0]['head_commit'])
        self.assertFalse(ctx.degraded(), ctx.issues)
        self.assertIn(str(ctx.manifest_entry), ctx.inputs)


class RepoIndexTest(unittest.TestCase):
    """label/path longest-prefix matching and locate()."""
    def setUp(self):
        """Three repos, one of them nested under another repo path."""
        self.repos = [
            {'name': 'vendor_rk3568', 'path': 'vendor/hihope/rk3568'},
            {'name': 'ability_base', 'path': 'foundation/ability/ability_base'},
            {'name': 'ace_engine', 'path': 'foundation/arkui/ace_engine'},
        ]

    def test_match_label_longest_path(self):
        """A GN label resolves to the repo owning its directory."""
        index = RepoIndex(self.repos)
        r = index.match_label('//foundation/ability/ability_base:base')
        self.assertEqual(r['name'], 'ability_base')

    def test_match_label_nested(self):
        """A nested repo wins over its parent by longest path."""
        # Simulate nested repos: vendor/hihope contains vendor/hihope/rk3568
        nested = self.repos + [{'name': 'vendor_hihope', 'path': 'vendor/hihope'}]
        index = RepoIndex(nested)
        r = index.match_label('//vendor/hihope/rk3568/hdf_config:config')
        self.assertEqual(r['name'], 'vendor_rk3568')

    def test_match_path(self):
        """An exact repo path matches its own repo."""
        index = RepoIndex(self.repos)
        r = index.match_path('foundation/ability/ability_base')
        self.assertEqual(r['name'], 'ability_base')

    def test_match_path_prefix(self):
        """A subdirectory matches the repo that owns it."""
        index = RepoIndex(self.repos)
        r = index.match_path('foundation/ability/ability_base/sub/dir')
        self.assertEqual(r['name'], 'ability_base')

    def test_match_path_nested_longest_wins(self):
        """The longest matching repo path wins."""
        nested = self.repos + [{'name': 'vendor_hihope', 'path': 'vendor/hihope'}]
        index = RepoIndex(nested)
        r = index.match_path('vendor/hihope/rk3568')
        self.assertEqual(r['name'], 'vendor_rk3568')

    def test_locate_by_name(self):
        """locate() finds a repo by its manifest name."""
        index = RepoIndex(self.repos)
        r = index.locate(name='ace_engine')
        self.assertEqual(r['name'], 'ace_engine')

    def test_locate_by_label(self):
        """locate() finds a repo by GN label."""
        index = RepoIndex(self.repos)
        r = index.locate(label='//foundation/arkui/ace_engine:ace_engine')
        self.assertEqual(r['name'], 'ace_engine')

    def test_locate_fallback(self):
        """locate() falls back to path when the label does not match."""
        index = RepoIndex(self.repos)
        r = index.locate(label='//nonexistent:target', path='foundation/arkui/ace_engine')
        self.assertEqual(r['name'], 'ace_engine')

    def test_no_match(self):
        """Unknown names, labels and paths all return None."""
        index = RepoIndex(self.repos)
        self.assertIsNone(index.match_label('//nonexistent:target'))
        self.assertIsNone(index.match_path('nonexistent/path'))
        self.assertIsNone(index.locate(name='nonexistent'))


if __name__ == '__main__':
    unittest.main()
