# 罗技鼠标增强plus+

用 Logitech K855 的 Easy-Switch 键切换电脑，M590 鼠标跟随。键鼠都通过蓝牙配对，① 对应 Windows，② 对应 Mac。③ 只切键盘到手机。两台电脑各自运行，无需互通。

| 平台 | 下载 | 源码 |
| --- | --- | --- |
| Mac 1.6.1 · Apple 芯片 | [罗技鼠标增强plus+ 安装包](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/logitech-mouse-plus-macos.dmg) | [应用内的 native.py](macos/native.py) |
| Windows 1.7.8 | [native.py](https://github.com/diuib/mouse-keyboard-tools/releases/download/v1.7.8/native.py) · [mouse_buttons.py](https://github.com/diuib/mouse-keyboard-tools/releases/download/v1.7.8/mouse_buttons.py) · [mxswitch.py](https://github.com/diuib/mouse-keyboard-tools/releases/download/v1.7.8/mxswitch.py) · [CMD 命令清单](https://github.com/diuib/mouse-keyboard-tools/releases/download/v1.7.8/windows-cmd.txt) | [native.py](native.py) · [mouse_buttons.py](mouse_buttons.py) · [mxswitch.py](mxswitch.py) |

## Mac

打开 DMG，将「罗技鼠标增强plus+」拖入「应用程序」。打开应用，在「系统设置 → 隐私与安全 → 输入监控」中允许这个应用，再点击「启用联动」。键盘连上②并显示「监听就绪」后即可切换。关闭窗口后联动继续运行。可在应用内暂停、恢复、设置登录自启或卸载。

当前安装包适用于 Apple 芯片、macOS 14 及以上，需要本机的 Xcode 或命令行工具提供 Python 3.9，已内置对应的 hidapi。应用为本地签名，未经 Apple 公证。更新后若提示缺少权限，请重新确认输入监控授权。

## Windows CMD

需要 Python 3.9 或更高版本。下载上表的三个 Windows 脚本，放在同一文件夹。无需额外安装 Python 包。在该文件夹打开 CMD。首次启用并设置当前用户登录自启，运行一次即可。

```bat
python native.py auto
```

**升级到 1.7.8**　先在原目录执行 `python native.py stop`，等程序退出后再覆盖文件。

- 从 1.7.6 或 1.7.7 升级只需替换 `native.py`，保留原有的 `mouse_buttons.py` 和 `mxswitch.py`。
- 从 1.7.5 或更早版本升级，请同时更新 `native.py` 和 `mouse_buttons.py`。

然后依次运行以下两条命令。原有自启设置会保留。

```bat
python native.py
python native.py status
```

`status` 显示当前目录的脚本版本。确认输出中有「鼠标增强已启用」。如果仍显示「未检测到鼠标增强」，请确认脚本文件名没有被浏览器加上 `(1)` 或 `.txt`。单独重复运行 `auto` 不会替换正在运行的旧进程。

| 操作 | 命令 |
| --- | --- |
| 手动后台启动 | `python native.py` |
| 查看鼠标增强、键盘监听和自启状态 | `python native.py status` |
| 临时退出，保留登录自启 | `python native.py stop` |
| 取消登录自启，当前进程不受影响 | `python native.py noauto` |
| 停止后台后，在前台排查问题 | `python native.py --foreground` |

启动后可以关闭 CMD，无任务栏或托盘图标。只设置当前用户的启动项，通常无需管理员权限。移动脚本或更换 Python 后，重新运行 `python native.py auto` 即可。

如需从「运行」窗口静默启动，按 Win+R 输入 `pythonw "D:\mouseplus\native.py"`。退出时输入 `pythonw "D:\mouseplus\native.py" stop`。请换成实际路径。

### Windows 鼠标按键

| 按键 | 短按 | 双击 | 长按 |
|---|---|---|---|
| 前侧键（靠鼠标头） | 前进 | 两次前进 | 200 毫秒，切到上一个桌面（左） |
| 后侧键（靠手腕） | 后退 | 两次后退 | 200 毫秒，切到下一个桌面（右） |
| 滚轮中键 | 原生中键 | Ctrl+W | 200 毫秒，打开任务视图 |

- 中键第一次松开后等待 300 毫秒。期间在同一前台窗口、相近位置再次按下并短按松开，只发送一次 Ctrl+W。关闭标签页还是窗口由应用决定。单击浏览器标签栏时，浏览器自身仍可能用原生中键关闭标签页。
- 长按到时只触发一次，松开不补发短按。按住中键移动超过 6 像素进入拖动。可在 `mouse_buttons.py` 顶部调整侧键长按 `SIDE_HOLD_MS`、中键长按 `MIDDLE_HOLD_MS` 和中键双击 `DOUBLE_MS`，保存后停止并重新启动。
- 作用范围是当前 Windows 桌面中上报标准中键和侧键的鼠标。已有改键软件可能拦截或重复处理这些按钮。高权限窗口可能拒绝接收快捷键。
- 鼠标增强使用 Windows 事件，不轮询键鼠，不修改硬件配置。键盘离线时仍可用。只需键鼠联动时，停止程序，将 `mouse_buttons.py` 移出该目录后重新启动。
- 验证时先用空白标签页和两个虚拟桌面。若按键无反应，先停止后台，再运行 `python native.py --foreground` 查看具体错误。

### 检查桌面切换

如果短按正常、长按没有反应，先用 Win+Tab 确认有两个以上的虚拟桌面。从最左边的桌面长按后侧键向右切换，再长按前侧键向左返回。到达最左或最右的桌面后，继续向同方向切换没有效果。

若键盘 Win+Ctrl+左右方向键可以往返，但鼠标仍不能，运行 `python native.py stop`，然后在原目录执行 `python native.py --foreground`。分别按住后侧键和前侧键约 1 秒，查看「原生」或「模拟」和收到的按压时长。若实际按住 1 秒，程序却只收到几十毫秒的点击，就无法从这对事件还原长按。可以临时退出改键软件后对照。出现「Windows 接收 6/6 个按键事件」说明快捷键序列已提交，仍需观察桌面是否切换。前台诊断结束后按 Ctrl+C，再运行 `python native.py`。

## 版本说明

Windows 1.7.8 减少按②切到 Mac 时的等待。首次切换会查询 M590 的切换功能。之后在同一进程里，接口匹配时省去这次查询，仍会实时核对鼠标频道。若监听键盘时已找到鼠标且设备列表未变化，也会省去重复扫描。缓存只放在内存中，不保持鼠标连接，不增加定时查询。设备变化时重新核对接口，读取失败时重新探测，切换指令只发送一次。

如需对比耗时，停止后台后运行 `python native.py --foreground`，在同一个窗口连续往返两次。查看「完整查询」和「复用接口」后的毫秒数。计时从 Windows 开始处理鼠标切换到写入指令返回，不含 Mac 蓝牙重连和光标恢复。按 Ctrl+C 结束后运行 `python native.py` 恢复后台。

Windows 1.7.7 优化快速切回 Mac 时的鼠标跟随。重连时只为②启用通知，初始化期间也会处理有效的切换事件。收到设备到达通知后立即尝试连接。鼠标增强模块仍为 1.7.6，按键和省电设置不变。

若连按①②时键盘还没连上或尚未发出频道通知，两台电脑都可能无法识别去向。为避免误切手机，程序不会因断线自动切鼠标。快速折返时可等键盘能输入后再切，已经错位时按一下 M590 实体切换键即可同步。

Mac 1.6.1 优化了切回 Mac 后立即按①的联动。连接时只配置①的通知，初始化期间收到的切换通知会在确认设备和频道后处理。②和③保留原生行为。键盘尚未连上 Mac 或未发出通知时，程序无法判断目标频道，仍不会根据断线猜测切换。日常保活频率不变。

1.7.6 对调了 1.7.5 的侧键长按方向。前侧键（短按前进）切到上一个桌面，后侧键（短按后退）切到下一个桌面。长按阈值和中键手势保持不变。

1.7.5 中键长按 200 毫秒打开任务视图。两个侧键的长按方向与 1.7.4 对调，后退向左，前进向右。中键双击间隔仍为 300 毫秒。

1.7.4 将两个侧键的长按时间从 400 毫秒缩短到 200 毫秒，并对调桌面切换方向。短按导航和中键手势不变。

1.7.3 支持其他软件转发的模拟侧键。此功能也会处理其他应用发出的同类事件，无法按设备或应用区分。程序自身的按键回放、较低权限进程模拟的侧键和模拟中键均不参与手势判断。前台诊断会显示按压时长。键鼠联动、中键操作和保活策略不变。

1.7.2 允许在没有活动窗口或焦点变化时切换桌面，并修复漏收侧键松开事件后再次长按失效的问题。中键双击关闭仍检查前台窗口。

1.7.1 修复了 Windows 1.7.0 中键鼠联动运行正常但鼠标增强未启动的问题。`status` 分别显示鼠标增强和 K855 监听状态。Mac 仍为 1.6，无需重装。两端沿用相同的默认保活策略。使用中每 5 秒查询一次键盘，空闲 8 秒后暂停主动查询，恢复操作时不额外加速。收到原生切换通知时立即处理，无需等待下次查询。

Mac 应用内的 [native.py](macos/native.py) 使用 macOS 文件锁显示监听就绪状态。Windows 请使用根目录的 [native.py](native.py)，两端共用 [mxswitch.py](mxswitch.py)。长时间空闲后若鼠标未跟随，可短按鼠标实体键同步。

[上游 mxswitch](https://github.com/marcocosta97/mxswitch) 的 MIT 许可已保留在 `mxswitch.py` 内。
