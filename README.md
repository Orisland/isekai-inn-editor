# 异世界旅馆编辑器

Isekai Inn Editor。Windows 上用来处理《异世界 NTR 旅馆》存档的小工具。

发行版只有一个程序：[isekai-inn-editor.exe](https://github.com/Orisland/isekai-inn-editor/releases/tag/v1.0.0)。下载后双击即可，不需要安装 Python，也不附带 bat。打开后窗口标题是「存档工具」。

## 使用

1. 先打开游戏，至少进入一次，让游戏生成存档。
2. 双击 `isekai-inn-editor.exe`。
3. 存档目录按当前用户自动识别：`%APPDATA%\IsekaiNTRInn\save`。
4. 属性编辑默认读取 `save0`（系统自动存档）。跳到周五晚上默认读取编号最大的存档，也可以改成 `save0`。
5. 生成结果会写成下一个空编号，例如已有 `save4.json` 时写出 `save5.json`。原来的存档不会被覆盖。

还没有任何 `save数字.json` 时，窗口会提示先去游戏里生成一份存档。

## 从源码运行

仓库里的 bat 只给本机从源码启动或打包用，不进入发行版。需要已安装 Python 3.13，以及窗口库自带的 tkinter。打包命令在 `打包编辑存档.bat` 里，产物仍是单个 `存档工具.exe`。
