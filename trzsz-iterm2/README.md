## trzsz-iterm2 – Enable Native trzsz File Transfer Integration in iTerm2

[![MIT License](https://img.shields.io/badge/license-MIT-green.svg?style=flat)](https://choosealicense.com/licenses/mit/)
[![PyPI trzsz-iterm2](https://img.shields.io/pypi/v/trzsz-iterm2?style=flat)](https://pypi.python.org/pypi/trzsz-iterm2/)
[![WebSite](https://img.shields.io/badge/WebSite-https%3A%2F%2Ftrzsz.github.io%2Fiterm2-blue?style=flat)](https://trzsz.github.io/iterm2)
[![中文文档](https://img.shields.io/badge/%E4%B8%AD%E6%96%87%E6%96%87%E6%A1%A3-https%3A%2F%2Ftrzsz.github.io%2Fcn%2Fiterm2-blue?style=flat)](https://trzsz.github.io/cn/iterm2)

**trzsz-iterm2** is a client integration tool that enables native trzsz (trz / tsz) file transfer support in iTerm2.

### Installation

- Install with Python3

  ```
  sudo python3 -m pip install --upgrade trzsz-iterm2
  ```

- Install with Homebrew
  ```
  brew update
  brew install trzsz
  ```

### Configuration

- Find out the absolute path where `trzsz-iterm2` is installed.

  ```sh
  which trzsz-iterm2
  ```

  Change the `/usr/local/bin/trzsz-iterm2` below to the real absolute path of `trzsz-iterm2`.

- Open `iTerm2 -> Preferences... / Settings... -> Profiles -> (select a profile on the left) -> Advanced -> Triggers -> Edit -> [+]`

  | Name               | Value                                        | Note                                                           |
  | ------------------ | -------------------------------------------- | -------------------------------------------------------------- |
  | Regular Expression | `:(:TRZSZ:TRANSFER:[SRD]:\d+\.\d+\.\d+:\d+)` | <!-- avoid triple click copy a newline --> No space at the end |
  | Action             | `Run Silent Coprocess...`                    |                                                                |
  | Parameters         | `/usr/local/bin/trzsz-iterm2 \1`             | <!-- avoid triple click copy a newline --> No space at the end |
  | Enabled            | ✅                                           | Checked                                                        |

  - Don't check the `Use interpolated strings for parameters` at the bottom.

  - The `/usr/local/bin/trzsz-iterm2` should be changed to the real absolute path of `trzsz-iterm2`.

  - Note that the `Triggers` should be configured for each `Profile` in use.

  - `Triggers` allows multiple lines, but only shows one line. Make sure don't copy a newline into it.

  ![iTerm2 Trigger configuration](https://trzsz.github.io/images/config.jpg)

- Open `iTerm2 -> Preferences... / Settings... -> General -> Magic`, check `Enable Python API`.

  ![iTerm2 Enable Python API](https://trzsz.github.io/images/PythonAPI.png)

- Set `ITERM2_COOKIE` environment variable for faster startup.

  Open `iTerm2 -> Preferences... / Settings... -> Advanced`, filter by `COOKIE`, select `Yes`.

  ![iTerm2 Enable ITERM2_COOKIE](https://trzsz.github.io/images/iterm2_cookie.png)

### Progress Bar

#### Option 1: The cooler text progress bar

- Screenshot of text progress bar
  ![using trzsz in iTerm2 with text progress bar](https://trzsz.github.io/images/iterm2_text.gif)

- Upgrade iTerm2 to `Build 3.5.20220503-nightly` or higher.

- Add `-p text` to the parameters of iTerm2 `Trigger`.
  ```
  /usr/local/bin/trzsz-iterm2 -p text \1
  ```
  Don't forget to change `/usr/local/bin/trzsz-iterm2` to the real absolute path of `trzsz-iterm2`.

#### Option 2: The [zenity](https://github.com/ncruces/zenity) progress bar

- Screenshot of zenity progress bar
  ![using trzsz in iTerm2 with zenity progress bar](https://trzsz.github.io/images/iterm2_zenity.gif)

- Install `zenity`

  ```sh
  brew install ncruces/tap/zenity
  ```

- If `Mac M1` install fails, try to install it with `go`:

  ```sh
  brew install go
  go install 'github.com/ncruces/zenity/cmd/zenity@latest'
  sudo cp ~/go/bin/zenity /usr/local/bin/zenity
  ```

- `ls -l /usr/local/bin/zenity` should shows the `zenity` executable file or link. If not, create a soft link:

  ```sh
  sudo ln -sv $(which zenity) /usr/local/bin/zenity
  ```

- If the progress dialog doesn't pop up in front, try upgrade [zenity](https://github.com/ncruces/zenity), and don't check `iTerm2 -> Secure Keyboard Entry`.

### Default save path

> ⚠️ **Security Warning:** Avoid configuring a default download directory when connecting to untrusted servers. If a server is compromised, an attacker could initiate file transfers and have files written directly to the configured directory without prompting you to choose a destination. Existing files could also be overwritten if the attacker knows their names. Downloaded files are not executed automatically, but they could still pose a security risk if you accidentally open or run them later.
>
> Leaving the default download directory unset preserves the destination prompt for every incoming transfer. When a server initiates a file transfer, a dialog will appear asking you where to save the files. This gives you an opportunity to notice an unexpected transfer and cancel it before any files are downloaded. Only configure a default download directory for trusted servers.

If you want to automatically download files to the specified directory instead of asking each time.

e.g.: Automatically download files to `/Users/xxxxx/Downloads`

- Using text progress bar, change `/usr/local/bin/trzsz-iterm2 -p text \1` to:

  ```
  /usr/local/bin/trzsz-iterm2 -p text -d '/Users/xxxxx/Downloads' \1
  ```

- Using zenity progress bar, change `/usr/local/bin/trzsz-iterm2 \1` to:
  ```
  /usr/local/bin/trzsz-iterm2 -p zenity -d '/Users/xxxxx/Downloads' \1
  ```

Don't forget to change `/usr/local/bin/trzsz-iterm2` to the real absolute path of `trzsz-iterm2`.

### Dragging files and directories to upload

- Upgrade iTerm2 to `Build 3.5.20220806-nightly` or higher.

- Open `iTerm2 -> Preferences... / Settings... -> Advanced`, filter by `files are dropped into`, configure as:

  ```
  /usr/local/bin/trzsz-iterm2 -p text dragfiles \(filenames)
  ```

  ![iTerm2 enable drag files](https://trzsz.github.io/images/drag_config.png)

Don't forget to change `/usr/local/bin/trzsz-iterm2` to the real absolute path of `trzsz-iterm2`.
