# -*- coding: utf-8 -*-
# MIT License
#
# Copyright (c) 2021-2026 Lonny Wong <lonnywong@qq.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

import os
import shutil
import stat
import tempfile
import unittest

from .trzsz.libs import utils
from .trzsz.libs import transfer


class TestTransferPath(unittest.TestCase):

    def setUp(self):
        # Preserve process-wide state so this test class does not affect other tests.
        self.original_config = utils.CONFIG
        self.original_global = utils.GLOBAL
        self.original_file_name_map = dict(transfer.file_name_map)

        self.temp_dir = tempfile.mkdtemp(prefix='trzsz_path_test_')
        self.root_path = os.path.join(self.temp_dir, 'destination')
        os.mkdir(self.root_path)

        utils.CONFIG = utils.TransferConfig()
        utils.CONFIG.overwrite = True
        utils.CONFIG.directory = True
        utils.GLOBAL = utils.GlobalVariables()
        transfer.file_name_map.clear()

    def tearDown(self):
        try:
            transfer.file_name_map.clear()
            transfer.file_name_map.update(self.original_file_name_map)
            utils.CONFIG = self.original_config
            utils.GLOBAL = self.original_global
        finally:
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def assert_path_does_not_exist(self, path):
        self.assertFalse(os.path.lexists(path), 'unexpected path created: %s' % path)

    def make_file_info(self, path_name, path_id=1, is_dir=False, perm=None):
        result = {
            'path_name': path_name,
            'path_id': path_id,
            'is_dir': is_dir,
        }
        if perm is not None:
            result['perm'] = perm
        return result

    def create_file(self, path_name, content=b'payload', path_id=1, perm=None):
        file_obj, local_name, file_name = transfer.create_dir_or_file(
            self.root_path, self.make_file_info(path_name, path_id, False, perm))
        self.assertIsNotNone(file_obj)
        try:
            file_obj.write(content)
        finally:
            file_obj.close()
        return local_name, file_name

    def create_symlink(self, target, link, target_is_directory=False):
        if not hasattr(os, 'symlink'):
            self.skipTest('symbolic links are unavailable')
        try:
            try:
                os.symlink(target, link, target_is_directory=target_is_directory)
            except TypeError:
                # Python 2 does not accept target_is_directory.
                os.symlink(target, link)
        except (OSError, NotImplementedError) as ex:
            if utils.IS_RUNNING_ON_WINDOWS:
                self.skipTest('symbolic links are unavailable: %s' % ex)
            raise

    def assert_real_directory(self, path):
        info = os.lstat(path)
        self.assertTrue(stat.S_ISDIR(info.st_mode), '%s is not a real directory' % path)
        self.assertFalse(stat.S_ISLNK(info.st_mode), '%s is still a symlink' % path)

    def test_is_path_within_dir(self):
        sep = os.path.sep
        root = self.root_path
        tests = [
            ('same directory not allowed', root, False, False),
            ('same directory allowed', root, True, True),
            ('direct child', os.path.join(root, 'file.txt'), False, True),
            ('nested child', os.path.join(root, 'sub', 'file.txt'), False, True),
            ('normalized child', root + sep + 'sub' + sep + '..' + sep + 'file.txt', False, True),
            ('parent directory', os.path.dirname(root), True, False),
            ('outside directory', os.path.join(os.path.dirname(root), 'outside'), True, False),
            ('parent traversal', root + sep + '..' + sep + 'outside', True, False),
            ('sibling with common prefix', root + '-sibling' + sep + 'file.txt', True, False),
        ]

        for name, path, allow_same, expected in tests:
            result = transfer.is_path_within_dir(path, root, allow_same)
            self.assertEqual(expected, result, name)

    def test_is_path_within_dir_rejects_invalid_arguments(self):
        for path, directory in ((None, self.root_path), (self.root_path, None), ('', self.root_path),
                                (self.root_path, ''), (123, self.root_path), (self.root_path, 123)):
            self.assertFalse(transfer.is_path_within_dir(path, directory, True))

    def test_validate_path_component(self):
        valid_names = [
            'file.txt',
            '..hidden',
            'nested..name',
            'name with spaces',
            u'\u4e2d\u6587',
        ]
        for name in valid_names:
            try:
                transfer.validate_path_component(name)
            except utils.TrzszError as ex:
                self.fail('valid component %r was rejected: %s' % (name, ex))

        invalid_names = [
            '',
            '.',
            '..',
            '../file.txt',
            'dir/file.txt',
            'dir\\file.txt',
            'name\x00suffix',
            None,
            123,
        ]
        if os.path.splitdrive('C:relative')[0]:
            invalid_names.append('C:relative')
        invalid_names.append(os.path.abspath('absolute-name'))

        for name in invalid_names:
            try:
                transfer.validate_path_component(name)
            except utils.TrzszError:
                continue
            self.fail('invalid component %r was accepted' % (name, ))

    def test_validate_windows_path_component(self):
        valid_names = [
            'file.txt',
            '.hidden',
            'foo..bar',
            'name with spaces',
            'bad<name',
            'bad>name',
            'bad"name',
            'bad|name',
            'bad?name',
            'bad*name',
            'COM0',
            'COM10',
            'LPT10',
            'CONSOLE',
        ]
        for name in valid_names:
            try:
                transfer.validate_windows_path_component(name)
            except utils.TrzszError as ex:
                self.fail('valid Windows component %r was rejected: %s' % (name, ex))

        invalid_names = [
            'file.txt:stream',
            'file:',
            'CON',
            'PRN',
            'AUX',
            'NUL',
            'nul.txt',
            'CON.tar.gz',
            'NUL .txt',
            'COM1',
            'com9.log',
            'LPT1',
            'lpt9.log',
            u'COM\u00b9',
            u'COM\u00b2',
            u'COM\u00b3',
            u'LPT\u00b9',
            u'LPT\u00b2',
            u'LPT\u00b3',
            'CONIN$',
            'CONOUT$',
            ' file.txt',
            'file.txt ',
            'file.txt.',
        ]
        for name in invalid_names:
            try:
                transfer.validate_windows_path_component(name)
            except utils.TrzszError:
                continue
            self.fail('invalid Windows component %r was accepted' % (name, ))

    def test_create_file_writes_inside_receive_root(self):
        file_obj, local_name = transfer.create_file(self.root_path, 'file.txt')
        try:
            file_obj.write(b'payload')
        finally:
            file_obj.close()

        self.assertEqual('file.txt', local_name)
        with open(os.path.join(self.root_path, 'file.txt'), 'rb') as file_obj:
            self.assertEqual(b'payload', file_obj.read())

    def test_create_file_rejects_invalid_names(self):
        tests = [
            ('empty', ''),
            ('dot', '.'),
            ('parent', '..'),
            ('parent traversal', '../outside.txt'),
            ('path separator', 'dir/file.txt'),
            ('backslash', 'dir\\file.txt'),
            ('nul', 'bad\x00name'),
        ]
        for test_name, file_name in tests:
            try:
                transfer.create_file(self.root_path, file_name)
            except utils.TrzszError:
                continue
            self.fail('create_file accepted invalid name %r (%s)' % (file_name, test_name))

        self.assert_path_does_not_exist(os.path.join(self.temp_dir, 'outside.txt'))
        self.assertEqual([], os.listdir(self.root_path))

    def test_create_dir_or_file_rejects_invalid_metadata(self):
        invalid_files = [
            ('not a dictionary', None),
            ('empty path name', self.make_file_info([])),
            ('missing path id', {
                'path_name': ['top', 'file.txt'],
                'is_dir': False
            }),
            ('parent traversal', self.make_file_info(['top', '..', 'outside.txt'])),
            ('absolute component', self.make_file_info(['top', os.path.abspath('outside.txt')])),
            ('path name is not a list', self.make_file_info('../outside.txt')),
            ('negative path id', self.make_file_info(['top', 'file.txt'], -1)),
            ('boolean path id', self.make_file_info(['top', 'file.txt'], True)),
            ('non-boolean directory flag', self.make_file_info(['top'], 1, 1)),
            ('invalid permission', self.make_file_info(['top'], 1, True, True)),
            ('separator in component', self.make_file_info(['top', 'sub/file.txt'])),
            ('nul in component', self.make_file_info(['top', 'bad\x00name'])),
        ]

        for test_name, file_info in invalid_files:
            try:
                transfer.create_dir_or_file(self.root_path, file_info)
            except utils.TrzszError:
                continue
            self.fail('create_dir_or_file accepted invalid metadata: %s' % test_name)

        self.assert_path_does_not_exist(os.path.join(self.root_path, 'outside.txt'))
        self.assert_path_does_not_exist(os.path.join(self.temp_dir, 'outside.txt'))
        self.assertEqual([], os.listdir(self.root_path))

    def test_create_dir_or_file_creates_nested_directory_and_file(self):
        directory = self.make_file_info(['top', 'nested'], is_dir=True)
        result, local_name, file_name = transfer.create_dir_or_file(self.root_path, directory)
        self.assertIsNone(result)
        self.assertEqual('top', local_name)
        self.assertEqual('nested', file_name)
        self.assertTrue(os.path.isdir(os.path.join(self.root_path, 'top', 'nested')))

        file_info = self.make_file_info(['top', 'nested', 'file.txt'])
        file_obj, local_name, file_name = transfer.create_dir_or_file(self.root_path, file_info)
        try:
            file_obj.write(b'nested payload')
        finally:
            file_obj.close()

        self.assertEqual('top', local_name)
        self.assertEqual('file.txt', file_name)
        with open(os.path.join(self.root_path, 'top', 'nested', 'file.txt'), 'rb') as file_obj:
            self.assertEqual(b'nested payload', file_obj.read())

    def test_create_rejects_paths_outside_top_level(self):
        sibling = os.path.join(self.root_path, 'sibling')
        os.mkdir(sibling)

        outside_file = os.path.join(sibling, 'outside.txt')
        try:
            transfer.do_create_file(outside_file, self.root_path, 'top')
        except utils.TrzszError:
            pass
        else:
            self.fail('do_create_file accepted a path outside the top-level directory')
        self.assert_path_does_not_exist(outside_file)

        outside_dir = os.path.join(sibling, 'outside')
        try:
            transfer.do_create_directory(outside_dir, self.root_path, 'top')
        except utils.TrzszError:
            pass
        else:
            self.fail('do_create_directory accepted a path outside the top-level directory')
        self.assert_path_does_not_exist(outside_dir)

        for local_name in ('../outside', '.'):
            path = os.path.join(self.root_path, local_name, 'file.txt')
            try:
                transfer.do_create_file(path, self.root_path, local_name)
            except utils.TrzszError:
                pass
            else:
                self.fail('do_create_file accepted invalid local name %r' % local_name)
            self.assert_path_does_not_exist(path)

    def test_create_replaces_top_level_directory_symlink(self):
        outside = tempfile.mkdtemp(prefix='trzsz_outside_')
        try:
            link = os.path.join(self.root_path, 'top')
            self.create_symlink(outside, link, True)

            self.create_file(['top', 'sub', 'file.txt'])

            self.assert_real_directory(link)
            self.assert_real_directory(os.path.join(link, 'sub'))
            self.assertTrue(os.path.isfile(os.path.join(link, 'sub', 'file.txt')))
            self.assert_path_does_not_exist(os.path.join(outside, 'sub'))
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_create_replaces_nested_directory_symlink(self):
        outside = tempfile.mkdtemp(prefix='trzsz_outside_')
        try:
            top = os.path.join(self.root_path, 'top')
            os.mkdir(top)
            link = os.path.join(top, 'sub')
            self.create_symlink(outside, link, True)

            self.create_file(['top', 'sub', 'file.txt'])

            self.assert_real_directory(link)
            self.assertTrue(os.path.isfile(os.path.join(link, 'file.txt')))
            self.assert_path_does_not_exist(os.path.join(outside, 'file.txt'))
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_create_replaces_file_symlink(self):
        outside_dir = tempfile.mkdtemp(prefix='trzsz_outside_')
        try:
            outside = os.path.join(outside_dir, 'outside.txt')
            with open(outside, 'wb') as file_obj:
                file_obj.write(b'outside')
            top = os.path.join(self.root_path, 'top')
            os.mkdir(top)
            link = os.path.join(top, 'file.txt')
            self.create_symlink(outside, link)

            self.create_file(['top', 'file.txt'], b'inside')

            self.assertTrue(stat.S_ISREG(os.lstat(link).st_mode))
            with open(link, 'rb') as file_obj:
                self.assertEqual(b'inside', file_obj.read())
            with open(outside, 'rb') as file_obj:
                self.assertEqual(b'outside', file_obj.read())
        finally:
            shutil.rmtree(outside_dir, ignore_errors=True)

    def test_create_replaces_final_directory_symlink(self):
        outside = tempfile.mkdtemp(prefix='trzsz_outside_')
        try:
            marker = os.path.join(outside, 'marker')
            with open(marker, 'wb') as file_obj:
                file_obj.write(b'outside')
            top = os.path.join(self.root_path, 'top')
            os.mkdir(top)
            link = os.path.join(top, 'sub')
            self.create_symlink(outside, link, True)

            result, local_name, file_name = transfer.create_dir_or_file(
                self.root_path, self.make_file_info(['top', 'sub'], is_dir=True))
            self.assertIsNone(result)
            self.assertEqual('top', local_name)
            self.assertEqual('sub', file_name)
            self.assert_real_directory(link)
            with open(marker, 'rb') as file_obj:
                self.assertEqual(b'outside', file_obj.read())
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_create_replaces_dangling_symlink(self):
        link = os.path.join(self.root_path, 'top')
        self.create_symlink(os.path.join(self.root_path, 'missing'), link, True)

        self.create_file(['top', 'file.txt'])

        self.assert_real_directory(link)
        self.assertTrue(os.path.isfile(os.path.join(link, 'file.txt')))

    def test_create_keeps_dangling_symlink_when_not_overwriting(self):
        link = os.path.join(self.root_path, 'top')
        self.create_symlink(os.path.join(self.root_path, 'missing'), link, True)
        utils.CONFIG.overwrite = False

        file_obj, local_name, file_name = transfer.create_dir_or_file(self.root_path,
                                                                      self.make_file_info(['top', 'file.txt']))
        self.assertEqual('top.0', local_name)
        self.assertEqual('file.txt', file_name)
        file_obj.close()

        self.assertTrue(stat.S_ISLNK(os.lstat(link).st_mode))
        self.assertTrue(os.path.isfile(os.path.join(self.root_path, 'top.0', 'file.txt')))

    def test_create_allows_root_path_symlink(self):
        parent = tempfile.mkdtemp(prefix='trzsz_root_parent_')
        try:
            real_root = os.path.join(parent, 'real')
            os.mkdir(real_root)
            root_link = os.path.join(parent, 'receive')
            self.create_symlink(real_root, root_link, True)

            file_obj, local_name, unused = transfer.create_dir_or_file(root_link,
                                                                       self.make_file_info(['top', 'sub', 'file.txt']))
            file_obj.write(b'root link')
            file_obj.close()

            with open(os.path.join(real_root, 'top', 'sub', 'file.txt'), 'rb') as file_obj:
                self.assertEqual(b'root link', file_obj.read())
            self.assertEqual('top', local_name)
        finally:
            shutil.rmtree(parent, ignore_errors=True)

    def test_create_rejects_other_file_types(self):
        top = os.path.join(self.root_path, 'top')
        os.mkdir(top)
        os.mkdir(os.path.join(top, 'file.txt'))
        try:
            transfer.create_dir_or_file(self.root_path, self.make_file_info(['top', 'file.txt']))
        except utils.TrzszError as ex:
            self.assertTrue('Not a regular file' in str(ex))
        else:
            self.fail('directory was accepted as a file')

        os.rmdir(os.path.join(top, 'file.txt'))
        os.rmdir(top)
        with open(top, 'wb') as file_obj:
            file_obj.write(b'not a directory')
        try:
            transfer.create_dir_or_file(self.root_path, self.make_file_info(['top', 'sub', 'file.txt']))
        except utils.TrzszError as ex:
            self.assertTrue('Not a directory' in str(ex))
        else:
            self.fail('file was accepted as a directory')

    def test_create_rejects_special_file(self):
        if not hasattr(os, 'mkfifo'):
            self.skipTest('named pipes are unavailable')
        path = os.path.join(self.root_path, 'top')
        os.mkfifo(path)
        try:
            transfer.do_create_file(path, self.root_path, 'top')
        except utils.TrzszError as ex:
            self.assertTrue('Not a regular file' in str(ex))
        else:
            self.fail('named pipe was accepted as a regular file')

    def test_create_lstat_errors(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Windows reports a different error for paths below a regular file')

        top = os.path.join(self.root_path, 'top')
        with open(top, 'wb') as file_obj:
            file_obj.write(b'not a directory')
        path = os.path.join(top, 'child')

        for create in (lambda: transfer.do_create_file(path, self.root_path, 'top'),
                       lambda: transfer.do_create_directory(path, self.root_path, 'top')):
            try:
                create()
            except utils.TrzszError as ex:
                self.assertTrue('Lstat path' in str(ex))
            else:
                self.fail('expected an Lstat error for a path below a regular file')

    def test_create_file_permissions(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Unix file permission semantics')

        top = os.path.join(self.root_path, 'top')
        os.mkdir(top)
        path = os.path.join(top, 'file.txt')
        with open(path, 'wb') as file_obj:
            file_obj.write(b'old')
        os.chmod(path, 0o600)

        file_obj = transfer.do_create_file(path, self.root_path, 'top', 0o644)
        file_obj.close()
        self.assertEqual(0o644, stat.S_IMODE(os.stat(path).st_mode))

    def test_create_directory_permissions(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Unix directory permission semantics')

        top = os.path.join(self.root_path, 'top')
        os.mkdir(top, 0o700)
        os.chmod(top, 0o700)
        transfer.do_create_directory(top, self.root_path, 'top', 0o755)
        self.assertEqual(0o755, stat.S_IMODE(os.stat(top).st_mode))

    def test_create_file_ignores_special_permission_bits(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Unix file permission semantics')

        file_info = self.make_file_info(['top', 'file.txt'], perm=0o4777)
        file_obj, unused_local, unused_file = transfer.create_dir_or_file(self.root_path, file_info)
        file_obj.close()

        path = os.path.join(self.root_path, 'top', 'file.txt')
        mode = os.stat(path).st_mode
        self.assertEqual(0, mode & 0o7000)

    def test_get_file_mode_masks_special_bits(self):
        self.assertEqual(0o777, transfer._get_file_mode(0o4777, 0o644, 0o600))
        self.assertEqual(0o644, transfer._get_file_mode(0o4644, 0o644, 0o600))
        self.assertEqual(0o600, transfer._get_file_mode(0o10000, 0o644, 0o600))

    def test_create_new_directory_permissions(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Unix directory permission semantics')

        transfer.create_dir_or_file(self.root_path, self.make_file_info(['top'], is_dir=True, perm=0o755))
        mode = stat.S_IMODE(os.stat(os.path.join(self.root_path, 'top')).st_mode)
        self.assertEqual(0o700, mode & 0o700)

    def test_create_keeps_parent_permissions(self):
        if utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Unix directory permission semantics')

        top = os.path.join(self.root_path, 'top')
        sub = os.path.join(top, 'sub')
        os.makedirs(sub)
        os.chmod(top, 0o700)
        os.chmod(sub, 0o710)

        file_obj, unused_local, unused_file = transfer.create_dir_or_file(
            self.root_path, self.make_file_info(['top', 'sub', 'file.txt'], perm=0o644))
        file_obj.close()
        self.assertEqual(0o700, stat.S_IMODE(os.stat(top).st_mode))
        self.assertEqual(0o710, stat.S_IMODE(os.stat(sub).st_mode))

    def test_create_file_windows_clears_read_only(self):
        if not utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Windows read-only attribute semantics')

        top = os.path.join(self.root_path, 'top')
        os.mkdir(top)
        path = os.path.join(top, 'file.txt')
        with open(path, 'wb') as file_obj:
            file_obj.write(b'old')
        os.chmod(path, 0o444)

        file_obj = transfer.do_create_file(path, self.root_path, 'top', 0o644)
        file_obj.close()
        self.assertTrue(os.stat(path).st_mode & 0o200)

    def test_create_directory_windows_clears_read_only(self):
        if not utils.IS_RUNNING_ON_WINDOWS:
            self.skipTest('Windows read-only attribute semantics')

        top = os.path.join(self.root_path, 'top')
        os.mkdir(top)
        os.chmod(top, 0o444)
        transfer.do_create_directory(top, self.root_path, 'top', 0o755)
        self.assertTrue(os.stat(top).st_mode & 0o200)

    def test_create_reuses_local_name(self):
        os.mkdir(os.path.join(self.root_path, 'top'))
        utils.CONFIG.overwrite = False

        first = self.make_file_info(['top', 'first.txt'], path_id=7)
        second = self.make_file_info(['top', 'second.txt'], path_id=7)
        for file_info in (first, second):
            file_obj, local_name, unused = transfer.create_dir_or_file(self.root_path, file_info)
            self.assertEqual('top.0', local_name)
            file_obj.close()

    def test_recv_files_passes_one_root_path(self):
        original_recv_file_num = transfer.recv_file_num
        original_recv_file_name = transfer.recv_file_name
        original_file_name_map = dict(transfer.file_name_map)
        captured = {}

        def fake_recv_file_num(callback):
            return 1

        def fake_recv_file_name(root_path, callback):
            captured['root_path'] = root_path
            return None, 'top'

        try:
            # Isolate this test from other tests using the global mapping.
            transfer.file_name_map.clear()
            transfer.recv_file_num = fake_recv_file_num
            transfer.recv_file_name = fake_recv_file_name
            result = transfer.recv_files('.', None)
        finally:
            transfer.recv_file_num = original_recv_file_num
            transfer.recv_file_name = original_recv_file_name
            transfer.file_name_map.clear()
            transfer.file_name_map.update(original_file_name_map)

        expected_root = os.path.abspath('.')
        self.assertEqual(['top'], result)
        self.assertEqual(expected_root, captured.get('root_path'))

    def test_recv_file_name_closes_file_if_callback_fails(self):
        original_recv_json = utils.recv_json
        original_send_string = utils.send_string
        original_create_dir_or_file = transfer.create_dir_or_file
        captured = {}
        file_info = self.make_file_info(['top', 'callback.txt'])

        def fake_recv_json(message_type):
            self.assertEqual('NAME', message_type)
            return file_info

        def fake_send_string(message_type, value):
            self.assertEqual('SUCC', message_type)
            self.assertEqual('top', value)

        def capture_create_dir_or_file(root_path, received_file_info):
            result = original_create_dir_or_file(root_path, received_file_info)
            captured['file_obj'] = result[0]
            return result

        class FailingCallback(object):

            def on_name(self, file_name):
                raise RuntimeError('callback failed')

        try:
            utils.recv_json = fake_recv_json
            utils.send_string = fake_send_string
            transfer.create_dir_or_file = capture_create_dir_or_file

            try:
                transfer.recv_file_name(self.root_path, FailingCallback())
            except RuntimeError as ex:
                self.assertEqual('callback failed', str(ex))
            else:
                self.fail('recv_file_name did not propagate the callback error')

            self.assertIn('file_obj', captured)
            self.assertTrue(captured['file_obj'].closed, 'file was not closed after callback failure')
        finally:
            utils.recv_json = original_recv_json
            utils.send_string = original_send_string
            transfer.create_dir_or_file = original_create_dir_or_file


if __name__ == '__main__':
    unittest.main()
