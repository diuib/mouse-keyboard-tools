# 鼠标切换与键鼠联动工具

用罗技 K855 原生 Easy-Switch 键切换电脑，让 M590 鼠标跟过去。也可以单独切换鼠标，或在 Windows 上把鼠标移到屏幕边缘触发切换。

**[下载 Windows 完整包](https://github.com/diuib/mouse-keyboard-tools/releases/latest/download/mouse-keyboard-tools-windows.zip)** · [只下载 native.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/native.py) · [下载 mxswitch.py](https://raw.githubusercontent.com/diuib/mouse-keyboard-tools/main/mxswitch.py) · [所有版本](https://github.com/diuib/mouse-keyboard-tools/releases)

## Windows 快速开始

已有本项目配套的 `mxswitch.py` 时，将 `native.py` 放在同一目录。打开 CMD，进入该目录后运行以下命令。

```bat
python native.py
```

第一次使用可直接解压 Windows 完整包，双击 **Start.cmd**。需要 Python 3.9 或更高版本。原生联动只用 Python 标准库，不需要 AutoHotkey。若浏览器显示源码，可按 Ctrl+S，保存时确认文件后缀为 `.py`。

## 原生键鼠联动

两台电脑都用蓝牙配对键盘和鼠标。脚本按 K855（产品编号 B372）和 M585/M590（B01B）筛选。本版按下表配置频道。

| 短按 K855 | 键盘目标 | 鼠标动作 |
|---|---|---|
| ① | Windows | 从 Mac 切到 Windows |
| ② | Mac | 从 Windows 切到 Mac |
| ③ | 手机 | 保持在原电脑 |

在两台电脑各启动一个实例，保持窗口打开。等当前电脑显示 `READY` 后再按切换键。另一台电脑会等待键盘连接。按 Ctrl+C 退出。不要同时运行旧版按键拦截、断连联动、贴边切换或其他自动切换程序。

键盘自行切换。程序仅在读到目标频道通知后才向鼠标发送切换指令，不改 Fn 模式，不拦截 F1–F3，不使用两台电脑之间的网络连接。关机、休眠或蓝牙掉线不会触发鼠标切换。

从手机回来时，建议先回到鼠标所在电脑。手机没有运行程序，不能通知另一台电脑切走鼠标。若键鼠分开，短按鼠标实体键手动同步。

### 省电与漏切

| 启动方式 | 使用中的主动查询间隔 |
|---|---|
| `python native.py` 或 Start | 5 秒 |
| `python native.py --steady` 或 Steady | 0.8 秒 |

两档都会等待键盘通知。系统空闲 8 秒后暂停主动查询，再次操作后恢复。按键通知可在查询间隔内立即处理。可用 `python native.py --preview` 只观察识别结果，键盘仍会执行实体按键动作，程序不会切鼠标。

蓝牙断开前的通知可能丢失，尤其是长时间空闲后的第一次切换。若经常漏切，试试 Steady。短时测试中，5 秒档和 0.8 秒档都收到过原生①通知，也有其他间隔漏报的情况。未验证长期成功率或电池续航。Mac 到 Windows 的原生联动已在实机上跑通，反向联动与 Windows 贴边脚本仍需实机验证。

### macOS

下载[项目源码](https://github.com/diuib/mouse-keyboard-tools/archive/refs/heads/main.zip)并解压，在项目目录打开终端。首次运行需要安装 Python 3 和 hidapi。

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements-mac.txt
.venv/bin/python3 native.py
```

后续可使用 `./Start.command` 或 `./Steady.command`。若无法访问设备，请检查启动终端的输入监控权限。公开仓库只提供源码和依赖清单。

## 单独切换鼠标

Windows 可双击 **1-Check.cmd**。核对设备名称和频道数后按 Y 切换，按 N 退出。也可在 Windows 的 CMD 中分步执行。

```bat
python mxswitch.py --config mouse.ini --info
python mxswitch.py --config mouse.ini --toggle
```

第一条只查询，第二条在频道 1 和 2 之间切换匹配的鼠标。找不到设备时，先唤醒鼠标，再执行 `python mxswitch.py --list`。命令只能从鼠标当前连接的电脑发起。

## Windows 屏幕边缘切换

先用 1-Check.cmd 测通，再用 AutoHotkey v1 运行 **2-Edge.ahk**。默认停在最右边缘 300 毫秒触发，按住鼠标键时不触发。切回后先向屏幕内移动至少 20 像素，再贴边。Ctrl+Alt+F9 可暂停或恢复。

将 `side = R` 改为 `side = L` 可切换到左边缘，`delayMs` 控制停留时间。触控板移动系统指针也可能触发。脚本针对 AutoHotkey Basic 1.0.48.05 和 v1.1 的语法编写。

## 来源与测试

`mxswitch.py` 来自 [Marco Costa 的 mxswitch](https://github.com/marcocosta97/mxswitch)，保留其 [MIT 许可](LICENSE.mxswitch)。本项目补充了 Windows 蓝牙设备名为空时按产品编号识别 M585/M590 的逻辑。

在项目目录运行 `python -m unittest discover -s tests` 可执行模拟测试，不连接硬件。
