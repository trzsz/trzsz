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

import errno
import os
import stat
import sys
import time
import select
import hashlib
from . import utils

try:
    string_types = (basestring, )
except NameError:  # Python 3
    string_types = (str, )

try:
    integer_types = (int, long)
except NameError:  # Python 3
    integer_types = (int, )


def send_action(confirm, version, remote_is_windows):
    action = {
        'lang': 'py',
        'confirm': confirm,
        'version': version,
        'support_dir': True,
        'protocol': utils.PROTOCOL_VERSION
    }
    if utils.IS_RUNNING_ON_WINDOWS or remote_is_windows:
        action['newline'] = '!\n'
        action['binary'] = False
    if remote_is_windows:
        utils.GLOBAL.windows_protocol = True
        utils.CONFIG.newline = '!\n'
    utils.send_json('ACT', action)


def recv_action():
    action = utils.recv_json('ACT', True)
    if 'newline' in action:
        utils.CONFIG.newline = action['newline']
    return action


def send_config(args, action, escape_chars):
    config = {'lang': 'py'}
    if args.quiet:
        config['quiet'] = True
    if args.binary:
        config['binary'] = True
        config['escape_chars'] = escape_chars
    if args.directory:
        config['directory'] = True
    if args.bufsize:
        config['bufsize'] = args.bufsize
    if args.timeout:
        config['timeout'] = args.timeout
    if args.overwrite:
        config['overwrite'] = True
    if utils.GLOBAL.tmux_mode == utils.TMUX_NORMAL_MODE:
        config['tmux_output_junk'] = True
    if utils.CONFIG.tmux_pane_width > 0:
        config['tmux_pane_width'] = utils.CONFIG.tmux_pane_width
    elif action.get('tmuxcc') is True:
        width = utils.get_columns()
        if width > 0:
            config['tmux_pane_width'] = width
    if 'protocol' in action:
        config['protocol'] = min(action['protocol'], utils.PROTOCOL_VERSION)
    utils.CONFIG.loads(config)
    utils.send_json('CFG', config)


def recv_config():
    config = utils.recv_json('CFG', True)
    utils.CONFIG.loads(config)
    return utils.CONFIG


def client_exit(msg):
    utils.send_string('EXIT', msg)


def recv_exit():
    return utils.recv_string('EXIT')


def server_exit(msg):
    utils.clean_input(0.5)
    utils.reset_stdin_tty()
    if utils.IS_RUNNING_ON_WINDOWS:
        msg = msg.replace('\n', '\r\n')
        sys.stdout.write('\x1b[H\x1b[2J\x1b[?1049l')
    else:
        sys.stdout.write('\x1b8\x1b[0J')
    sys.stdout.write(msg)
    sys.stdout.write('\r\n')
    sys.stdout.write('\x1b[?25h')
    if utils.CONFIG.tmux_output_junk:
        utils.tmux_refresh_client()


def client_error(ex):
    utils.clean_input(utils.GLOBAL.clean_timeout)
    err_msg = utils.TrzszError.get_err_msg(ex)
    trace = True
    if isinstance(ex, utils.TrzszError):
        trace = ex.trace_back()
        if ex.is_remote_exit():
            return
        if ex.is_remote_fail():
            if trace:
                sys.stderr.write(err_msg + '\n')
            return
    utils.send_string('FAIL' if trace else 'fail', err_msg)
    if trace:
        sys.stderr.write(err_msg + '\n')


def server_error(ex):
    utils.clean_input(utils.GLOBAL.clean_timeout)
    err_msg = utils.TrzszError.get_err_msg(ex)
    trace = True
    if isinstance(ex, utils.TrzszError):
        if ex.is_stop_and_delete():
            deleted_files = utils.delete_created_files()
            if deleted_files:
                server_exit('\r\n- '.join([ex.msg + ':'] + deleted_files))
                return
        trace = ex.trace_back()
        if ex.is_remote_exit() or ex.is_remote_fail():
            server_exit(err_msg)
            return
    utils.send_string('FAIL' if trace else 'fail', err_msg)
    server_exit(err_msg)


def send_file_num(num, callback):
    utils.send_integer('NUM', num)
    utils.check_integer(num)
    if callback:
        callback.on_num(num)


def send_file_name(file, callback):
    name = file['path_name'][-1]
    if utils.CONFIG.directory:
        file_copy = file.copy()
        del file_copy['abs_path']
        utils.send_json('NAME', file_copy)
    else:
        utils.send_string('NAME', name)
    remote_name = utils.recv_string('SUCC')
    if callback:
        callback.on_name(name)
    return remote_name


def send_file_size(file, callback):
    file_size = os.path.getsize(file['abs_path'])
    utils.send_integer('SIZE', file_size)
    utils.check_integer(file_size)
    if callback:
        callback.on_size(file_size)
    return file_size


def send_file_data(file, size, callback):
    step = 0
    if callback:
        callback.on_step(step)
    buf_size = 1024
    md5 = hashlib.md5()
    while step < size:
        begin_time = time.time()
        while True:
            try:
                data = file.read(buf_size)
                break
            except (OSError, select.error) as err:
                if utils.is_eintr_error(err):
                    continue
                raise
        length = len(data)
        utils.send_data(data)
        md5.update(data)
        utils.check_integer(length)
        step += length
        if callback:
            callback.on_step(step)
        chunk_time = time.time() - begin_time
        if length == buf_size and chunk_time < 0.5 and buf_size < utils.CONFIG.max_buf_size:
            buf_size = min(buf_size * 2, utils.CONFIG.max_buf_size)
        elif chunk_time >= 2.0 and buf_size > 1024:
            buf_size = 1024
        if chunk_time > utils.GLOBAL.max_chunk_time:
            utils.GLOBAL.max_chunk_time = chunk_time
    return md5.digest()


def send_file_md5(digest, callback):
    utils.send_binary('MD5', digest)
    utils.check_binary(digest)
    if callback:
        callback.on_done()


def send_files(file_list, callback=None):
    send_file_num(len(file_list), callback)

    remote_list = []
    for file in file_list:
        remote_name = send_file_name(file, callback)

        if remote_name not in remote_list:
            remote_list.append(remote_name)

        if file['is_dir']:
            continue

        size = send_file_size(file, callback)

        with open(file['abs_path'], 'rb') as file_obj:
            md5 = send_file_data(file_obj, size, callback)

        send_file_md5(md5, callback)

    return remote_list


def recv_file_num(callback):
    num = utils.recv_integer('NUM')
    utils.send_integer('SUCC', num)
    if callback:
        callback.on_num(num)
    return num


def is_path_within_dir(path, directory, allow_same):
    """Return whether path is lexically inside directory.

    Symbolic links are not resolved. The receive path is checked one
    component at a time by create_dir_or_file().
    """
    if (not isinstance(path, string_types) or not path or not isinstance(directory, string_types) or not directory):
        return False

    try:
        abs_path = os.path.abspath(path)
        abs_dir = os.path.abspath(directory)
        rel_path = os.path.relpath(abs_path, abs_dir)
    except (OSError, TypeError, ValueError, AttributeError):
        # On Windows, relpath() may fail for paths on different drives.
        # Python 2 may raise AttributeError for invalid path arguments.
        return False

    if rel_path == os.curdir:
        return allow_same
    return rel_path != os.pardir and not rel_path.startswith(os.pardir + os.sep)


def validate_windows_path_component(name):
    """Reject Windows names that may resolve to a different target."""
    if (':' in name or name.startswith(' ') or name.endswith(' ') or name.endswith('.')
            or is_windows_device_name(name)):
        raise utils.TrzszError('Invalid path component %r' % (name, ), trace=False)


def is_windows_device_name(name):
    # Windows reserves device names even when followed by an extension.
    base = name.split('.', 1)[0].rstrip(' .').upper()
    if base in ('CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'):
        return True

    for prefix in ('COM', 'LPT'):
        if base.startswith(prefix) and base[len(prefix):] in ('1', '2', '3', '4', '5', '6', '7', '8', '9', u'\u00b9',
                                                              u'\u00b2', u'\u00b3'):
            return True
    return False


def validate_path_component(name):
    """Raise TrzszError if name is not exactly one path component."""
    if (not isinstance(name, string_types) or not name or name in ('.', '..') or '/' in name or '\\' in name
            or '\x00' in name or os.path.isabs(name) or os.path.splitdrive(name)[0]):
        raise utils.TrzszError('Invalid path component %r' % (name, ), trace=False)

    if utils.IS_RUNNING_ON_WINDOWS:
        validate_windows_path_component(name)


def _same_file_mode(info, mode):
    current = info.st_mode & 0o777
    if utils.IS_RUNNING_ON_WINDOWS:
        # Windows os.chmod() only uses the owner-write bit to control the
        # read-only attribute. Other POSIX permission bits have no effect.
        return (current & 0o200) == (mode & 0o200)
    return current == mode


def _get_file_mode(perm, default_mode, minimum_mode):
    if perm is None:
        return default_mode
    if isinstance(perm, bool) or not isinstance(perm, integer_types) or perm < 0:
        raise utils.TrzszError('Invalid file permissions', trace=False)
    return (perm & 0o777) | minimum_mode


def _lstat_path(path):
    try:
        return os.lstat(path)
    except (IOError, OSError) as ex:
        if ex.errno == errno.ENOENT:
            return None
        raise utils.TrzszError('Lstat path [%s] failed: %s' % (path, ex), trace=False)


def _is_unsupported_reparse_point(path, info):
    """Detect Windows reparse points other than ordinary symbolic links."""
    if not utils.IS_RUNNING_ON_WINDOWS or stat.S_ISLNK(info.st_mode):
        return False

    # Python 3.5+ exposes the Windows file attributes in stat_result.
    attributes = getattr(info, 'st_file_attributes', None)
    if attributes is not None:
        return bool(attributes & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT

    # Python 2.7 does not expose st_file_attributes. Check the attribute
    # directly so junctions and unknown reparse points are not followed.
    try:
        import ctypes

        try:
            unicode_type = unicode
        except NameError:  # Python 3
            unicode_type = str
        if not isinstance(path, unicode_type):
            encoding = sys.getfilesystemencoding() or 'mbcs'
            path = path.decode(encoding)

        get_attributes = ctypes.windll.kernel32.GetFileAttributesW
        get_attributes.argtypes = [ctypes.c_wchar_p]
        get_attributes.restype = ctypes.c_uint32
        attributes = get_attributes(path)
        if attributes == 0xFFFFFFFF:
            # If an existing path cannot be inspected, fail closed.
            return True
        return bool(attributes & 0x400)
    except Exception:
        return True


def _remove_symlink(path):
    try:
        os.unlink(path)
    except (IOError, OSError) as unlink_error:
        if utils.IS_RUNNING_ON_WINDOWS:
            # Windows removes directory symlinks with RemoveDirectory.
            try:
                os.rmdir(path)
                return
            except (IOError, OSError):
                pass
        raise utils.TrzszError(
            'Remove symlink [%s] failed: %s' % (path, unlink_error),
            trace=False,
        )


def _check_create_path(path, root_path, local_name):
    validate_path_component(local_name)
    local_path = os.path.join(root_path, local_name)
    if (not is_path_within_dir(local_path, root_path, False) or not is_path_within_dir(path, local_path, True)):
        raise utils.TrzszError('Invalid destination path: %s' % path, trace=False)


def get_new_name(root_path, name):
    validate_path_component(name)

    path = os.path.join(root_path, name)
    if _lstat_path(path) is None:
        return name

    for i in range(1000):
        new_name = '%s.%d' % (name, i)
        if _lstat_path(os.path.join(root_path, new_name)) is None:
            return new_name
    raise utils.TrzszError('Fail to assign new file name', trace=False)


def do_create_file(path, root_path, local_name, perm=None):
    _check_create_path(path, root_path, local_name)

    info = _lstat_path(path)
    if info is not None:
        if stat.S_ISLNK(info.st_mode):
            _remove_symlink(path)
        elif _is_unsupported_reparse_point(path, info):
            raise utils.TrzszError('Not a regular file: %s' % path, trace=False)
        elif not stat.S_ISREG(info.st_mode):
            raise utils.TrzszError('Not a regular file: %s' % path, trace=False)
        elif perm is not None:
            file_mode = _get_file_mode(perm, 0o644, 0o600)
            if not _same_file_mode(info, file_mode):
                try:
                    os.chmod(path, file_mode)
                except (IOError, OSError) as ex:
                    raise utils.TrzszError('Chmod path [%s] failed: %s' % (path, ex), trace=False)

    file_mode = _get_file_mode(perm, 0o644, 0o600)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, 'O_BINARY'):
        flags |= os.O_BINARY

    fd = None
    try:
        fd = os.open(path, flags, file_mode)
        file_obj = os.fdopen(fd, 'wb')  # pylint: disable=consider-using-with
        fd = None
        utils.add_created_files(path)
        return file_obj
    except (IOError, OSError) as ex:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if ex.errno == getattr(errno, 'EISDIR', -1) or (utils.IS_RUNNING_ON_WINDOWS and os.path.isdir(path)):
            err_msg = 'Is a directory: %s' % path
        elif ex.errno in (errno.EACCES, errno.EPERM):
            err_msg = 'No permission to write: %s' % path
        else:
            err_msg = str(ex)
        raise utils.TrzszError(err_msg, trace=False)


def do_create_directory(path, root_path, local_name, perm=None):
    _check_create_path(path, root_path, local_name)

    info = _lstat_path(path)
    if info is not None:
        if stat.S_ISLNK(info.st_mode):
            _remove_symlink(path)
        elif _is_unsupported_reparse_point(path, info):
            raise utils.TrzszError('Not a directory: %s' % path, trace=False)
        else:
            if not stat.S_ISDIR(info.st_mode):
                raise utils.TrzszError('Not a directory: %s' % path, trace=False)
            if perm is not None:
                dir_mode = _get_file_mode(perm, 0o755, 0o700)
                if not _same_file_mode(info, dir_mode):
                    try:
                        os.chmod(path, dir_mode)
                    except (IOError, OSError) as ex:
                        raise utils.TrzszError('Chmod path [%s] failed: %s' % (path, ex), trace=False)
            return

    dir_mode = _get_file_mode(perm, 0o755, 0o700)
    try:
        os.mkdir(path, dir_mode)
    except (IOError, OSError) as ex:
        raise utils.TrzszError('Fail to create directory: %s: %s' % (path, ex), trace=False)
    utils.add_created_files(path)


def create_file(root_path, file_name):
    validate_path_component(file_name)
    if utils.CONFIG.overwrite:
        local_name = file_name
    else:
        local_name = get_new_name(root_path, file_name)
    path = os.path.join(root_path, local_name)
    file_obj = do_create_file(path, root_path, local_name)
    return file_obj, local_name


# Each transfer runs in a separate process, and recv_files() is called only once.
# The mapping is discarded when the process exits.
file_name_map = {}


def create_dir_or_file(root_path, file_info):
    if not isinstance(file_info, dict):
        raise utils.TrzszError('Invalid file metadata', trace=False)
    if ('path_name' not in file_info or 'path_id' not in file_info or 'is_dir' not in file_info):
        raise utils.TrzszError('Invalid file metadata', trace=False)

    path_name = file_info['path_name']
    path_id = file_info['path_id']
    is_dir = file_info['is_dir']
    perm = file_info.get('perm')
    if not isinstance(path_name, list) or not path_name:
        raise utils.TrzszError('Invalid file metadata', trace=False)
    if isinstance(path_id, bool) or not isinstance(path_id, integer_types) or path_id < 0:
        raise utils.TrzszError('Invalid file metadata', trace=False)
    if not isinstance(is_dir, bool):
        raise utils.TrzszError('Invalid file metadata', trace=False)
    if perm is not None and (isinstance(perm, bool) or not isinstance(perm, integer_types) or perm < 0):
        raise utils.TrzszError('Invalid file metadata', trace=False)

    for component in path_name:
        validate_path_component(component)

    remote_root_name = path_name[0]
    file_name = path_name[-1]
    if utils.CONFIG.overwrite:
        local_name = remote_root_name
    elif path_id in file_name_map:
        local_name = file_name_map[path_id]
    else:
        local_name = get_new_name(root_path, remote_root_name)
        file_name_map[path_id] = local_name

    path = os.path.join(root_path, local_name)
    if len(path_name) > 1:
        # Check and create each parent component separately. Lstat in
        # do_create_directory() must see each symlink before it can be followed
        # as an intermediate component of a deeper path.
        do_create_directory(path, root_path, local_name)
        for component in path_name[1:-1]:
            path = os.path.join(path, component)
            do_create_directory(path, root_path, local_name)
        full_path = os.path.join(path, file_name)
    else:
        full_path = path

    if is_dir:
        do_create_directory(full_path, root_path, local_name, perm)
        return None, local_name, file_name

    file_obj = do_create_file(full_path, root_path, local_name, perm)
    return file_obj, local_name, file_name


def recv_file_name(root_path, callback):
    if utils.CONFIG.directory:
        json_name = utils.recv_json('NAME')
        file_obj, local_name, file_name = create_dir_or_file(root_path, json_name)
    else:
        file_name = utils.recv_string('NAME')
        file_obj, local_name = create_file(root_path, file_name)
    try:
        utils.send_string('SUCC', local_name)
        if callback:
            callback.on_name(file_name)
    except Exception:
        if file_obj is not None:
            try:
                file_obj.close()
            except Exception:
                pass
        raise
    return file_obj, local_name


def recv_file_size(callback):
    file_size = utils.recv_integer('SIZE')
    if file_size < 0:
        raise utils.TrzszError('Invalid file size: %s' % file_size, trace=False)
    utils.send_integer('SUCC', file_size)
    if callback:
        callback.on_size(file_size)
    return file_size


def recv_file_data(file_obj, size, callback):
    step = 0
    if callback:
        callback.on_step(step)
    md5 = hashlib.md5()
    while step < size:
        begin_time = time.time()
        data = utils.recv_data()
        file_obj.write(data)
        step += len(data)
        if callback:
            callback.on_step(step)
        utils.send_integer('SUCC', len(data))
        md5.update(data)
        chunk_time = time.time() - begin_time
        if chunk_time > utils.GLOBAL.max_chunk_time:
            utils.GLOBAL.max_chunk_time = chunk_time
    return md5.digest()


def recv_file_md5(digest, callback):
    expect_digest = utils.recv_binary('MD5')
    if digest != expect_digest:
        raise utils.TrzszError('Check MD5 failed', trace=False)
    utils.send_binary('SUCC', digest)
    if callback:
        callback.on_done()


def recv_files(dest_path, callback=None):
    try:
        root_path = os.path.abspath(dest_path)
    except (OSError, TypeError, ValueError, AttributeError) as ex:
        raise utils.TrzszError('Invalid destination directory [%s]: %s' % (dest_path, ex), trace=False)

    num = recv_file_num(callback)

    local_list = []
    for _ in range(num):
        file_obj, local_name = recv_file_name(root_path, callback)

        if local_name not in local_list:
            local_list.append(local_name)

        if file_obj is None:
            continue

        with file_obj:
            size = recv_file_size(callback)
            md5 = recv_file_data(file_obj, size, callback)

        recv_file_md5(md5, callback)

    return local_list
