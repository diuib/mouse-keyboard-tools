# K855 + M590 原生键鼠联动

[下载两个脚本](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/mouse-keyboard-tools-windows.zip) · [native.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/native.py) · [mxswitch.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/mxswitch.py)

键盘和鼠标都通过蓝牙配对，① 对应 Windows，② 对应 Mac。单按①或②时鼠标跟随键盘，③只切键盘到手机。两台电脑无需互通。

两台电脑各放一份 `native.py` 和 `mxswitch.py`，放在同一文件夹。在该文件夹打开终端，只运行 `native.py`。

**Windows**（Python 3.9+）

升级时只需替换 `native.py`。在脚本目录打开 CMD，运行一次 `python native.py auto`，即可立即启动并在以后登录 Windows 时静默运行。

仅设置当前用户的启动项 `K855 M590 Native`，通常无需管理员权限。单位策略可能限制自启。移动脚本或更换 Python 后，请重新运行一次 `auto`。

| 操作 | 命令 |
| --- | --- |
| 查看运行状态和自启登记情况 | `python native.py status` |
| 临时退出，保留登录自启 | `python native.py stop` |
| 取消登录自启，当前进程不受影响 | `python native.py noauto` |
| 手动启动 | `python native.py` |

启动后可以关闭 CMD，任务栏和系统托盘都没有图标。重复启动只运行一份。停止可能需要几秒。

如果连启动时也不想看到窗口，按 Win+R，输入 `pythonw "D:\mouseplus\native.py"`。退出时输入 `pythonw "D:\mouseplus\native.py" stop`。请换成实际路径。排查问题可先停止联动，再运行 `python native.py --foreground`。

**Mac**（仅首次需要安装 hidapi）

```sh
python3 -m pip install hidapi==0.15.0
python3 native.py
```

Mac 端保持终端运行，按 Ctrl+C 退出。

长时间空闲后若鼠标未跟随，可短按鼠标实体键同步。

[上游 mxswitch](https://github.com/marcocosta97/mxswitch) 的 MIT 许可已保留在 `mxswitch.py` 内。
