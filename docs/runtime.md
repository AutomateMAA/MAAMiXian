# 本地开发环境

在工作区已有本机调试客户端时，可关闭客户端后运行 `pwsh -File tools/start.ps1 -RuntimePath <调试客户端目录>`，将当前项目配置、识别资源和 Agent 同步到客户端。该脚本需要调试目录内保留原来的 `MaaMiXian.exe` 和运行库。首次安装和发布包用户请按 [安装与发布](release.md) 操作。

开发时使用 MuMu 平板模式、横屏 1600×900。项目按 720p 识别。模拟器 ADB 地址由实例配置决定，在客户端选择实际设备即可。

应用日志位于客户端目录的 `logs/`，MaaFramework 日志位于 `debug/maafw.log`，自定义任务日志位于 `debug/agent/workflow.log`。分享日志或错误截图前，请检查其中的账号信息和本地路径。
