# K855 + M590 原生键鼠联动

[下载两个脚本](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/mouse-keyboard-tools-windows.zip) · [native.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/native.py) · [mxswitch.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/mxswitch.py)

键盘和鼠标都通过蓝牙配对，① 对应 Windows，② 对应 Mac。单按①或②时鼠标跟随键盘，③只切键盘到手机。两台电脑无需互通。

两台电脑各放一份 `native.py` 和 `mxswitch.py`，放在同一文件夹。在该文件夹打开终端，只运行 `native.py`。

**Windows**（Python 3.9+）

```bat
python native.py
```

**Mac**（仅首次需要安装 hidapi）

```sh
python3 -m pip install hidapi==0.15.0
python3 native.py
```

保持两个终端运行。当前电脑显示 `READY` 后即可切换，另一台显示等待。按 Ctrl+C 退出。长时间空闲后若鼠标未跟随，可短按鼠标实体键同步。

[上游 mxswitch](https://github.com/marcocosta97/mxswitch) 的 MIT 许可已保留在 `mxswitch.py` 内。
