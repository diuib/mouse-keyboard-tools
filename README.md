# K855 + M590 原生键鼠联动

[下载两个脚本](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/mouse-keyboard-tools-windows.zip) · [native.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/native.py) · [mxswitch.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/mxswitch.py)

键盘和鼠标都通过蓝牙配对，① 对应 Windows，② 对应 Mac。单按①或②时鼠标跟随键盘，③只切键盘到手机。两台电脑无需互通。

两台电脑各放一份 `native.py` 和 `mxswitch.py`，放在同一文件夹。在该文件夹打开终端，只运行 `native.py`。

**Windows**（Python 3.9+）

升级时先在旧窗口按 Ctrl+C 退出，再替换 `native.py`。在脚本目录按需运行以下命令。

| 操作 | 命令 |
| --- | --- |
| 后台启动 | `python native.py` |
| 查看状态 | `python native.py status` |
| 停止联动 | `python native.py stop` |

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
