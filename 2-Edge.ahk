; AutoHotkey Basic 1.0.48.05 / v1.1. Keep all files together.
#SingleInstance Force
#Persistent
SetWorkingDir, %A_ScriptDir%
CoordMode, Mouse, Screen
side = R
delayMs = 300
pythonExe = python.exe

IfNotExist, mxswitch.py
{
    MsgBox, 16, M590, Extract the ZIP first. Missing mxswitch.py.
    ExitApp
}
IfNotExist, mouse.ini
{
    MsgBox, 16, M590, Missing mouse.ini. Extract all files into one folder.
    ExitApp
}
armed = 0
started = 0
enabled = 1
SetTimer, WatchEdge, 30
TrayTip, M590, Edge switching ON. Ctrl+Alt+F9 pauses or resumes., 4
return

^!F9::
enabled := 1 - enabled
armed = 0
started = 0
if (enabled)
    TrayTip, M590, Edge switching ON, 3
else
    TrayTip, M590, Edge switching OFF, 3
return

WatchEdge:
if (!enabled)
    return
MouseGetPos, x, y
SysGet, vx, 76
SysGet, vw, 78
if side = L
    distance := x - vx
else
    distance := vx + vw - 1 - x

; Rearm only after moving back inside. Do not fire on start or return.
if (distance >= 20)
    armed = 1
if (distance != 0 || !armed)
{
    started = 0
    return
}
GetKeyState, leftDown, LButton
GetKeyState, rightDown, RButton
GetKeyState, middleDown, MButton
GetKeyState, backDown, XButton1
GetKeyState, forwardDown, XButton2
if (leftDown = "D" || rightDown = "D" || middleDown = "D" || backDown = "D" || forwardDown = "D")
{
    armed = 0
    started = 0
    return
}
if (!started)
    started := A_TickCount
if (A_TickCount - started < delayMs)
    return
armed = 0
started = 0
RunWait, "%pythonExe%" mxswitch.py --config mouse.ini --toggle, %A_ScriptDir%, Hide UseErrorLevel
if (ErrorLevel != 0)
{
    enabled = 0
    MsgBox, 48, M590, Switch failed (%ErrorLevel%). Edge switching paused. Run 1-Check.cmd for details. Ctrl+Alt+F9 resumes.
}
return
