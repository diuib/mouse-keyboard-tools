# 罗技鼠标增强plus+

用 Logitech K855 的 Easy-Switch 键切换电脑，M590 鼠标跟随。键鼠都通过蓝牙配对，① 对应 Windows，② 对应 Mac。③ 只切键盘到手机。两台电脑各自运行，无需互通。

| 平台 | 下载 | 源码 |
| --- | --- | --- |
| Mac · Apple 芯片 | [罗技鼠标增强plus+ 安装包](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/logitech-mouse-plus-macos.dmg) | [应用内的 native.py](macos/native.py) |
| Windows | [native.py](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/native.py) · [mxswitch.py](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/mxswitch.py) · [CMD 命令清单](https://github.com/diuib/mouse-keyboard-tools/releases/download/v1.6.0/windows-cmd.txt?rev=0854f87) | [native.py](native.py) · [mxswitch.py](mxswitch.py) |

## Mac

打开 DMG，将「罗技鼠标增强plus+」拖入「应用程序」。打开应用，在「系统设置 → 隐私与安全 → 输入监控」中允许这个应用，再点击「启用联动」。键盘连上②并显示「监听就绪」后即可切换。关闭窗口后联动继续运行。可在应用内暂停、恢复、设置登录自启或卸载。

当前安装包适用于 Apple 芯片、macOS 14 及以上，需要本机的 Xcode 或命令行工具提供 Python 3.9，已内置对应的 hidapi。应用为本地签名，未经 Apple 公证。更新后若提示缺少权限，请重新确认输入监控授权。

## Windows CMD

需要 Python 3.9 或更高版本。将 `native.py` 和 `mxswitch.py` 下载到同一文件夹，在该文件夹打开 CMD。首次启用并设置当前用户登录自启，运行一次即可。

```bat
python native.py auto
```

| 操作 | 命令 |
| --- | --- |
| 手动后台启动 | `python native.py` |
| 查看运行和自启状态 | `python native.py status` |
| 临时退出，保留登录自启 | `python native.py stop` |
| 取消登录自启，当前进程不受影响 | `python native.py noauto` |
| 停止后台后，在前台排查问题 | `python native.py --foreground` |

启动后可以关闭 CMD，无任务栏或托盘图标。只设置当前用户的启动项，通常无需管理员权限。移动脚本或更换 Python 后，重新运行 `python native.py auto` 即可。

如需从「运行」窗口静默启动，按 Win+R 输入 `pythonw "D:\mouseplus\native.py"`。退出时输入 `pythonw "D:\mouseplus\native.py" stop`。请换成实际路径。

## 版本说明

Mac 版 1.6 与 Windows 使用相同的默认保活策略。使用中每 5 秒查询一次键盘，空闲 8 秒后暂停主动查询，恢复操作时不额外加速。收到原生切换通知时立即处理，无需等待下次查询。

Mac 应用内的 [native.py](macos/native.py) 使用 macOS 文件锁显示监听就绪状态。Windows 请使用根目录的 [native.py](native.py)，两端共用 [mxswitch.py](mxswitch.py)。长时间空闲后若鼠标未跟随，可短按鼠标实体键同步。

[上游 mxswitch](https://github.com/marcocosta97/mxswitch) 的 MIT 许可已保留在 `mxswitch.py` 内。
