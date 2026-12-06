# 安装与发布

## 在 Windows x64 安装

1. 从 MaaMiXian Release 下载 `MaaMiXian-v版本-project.zip` 并解压。从 [MFAAvalonia 官方 Release](https://github.com/MaaXYZ/MFAAvalonia/releases/tag/v2.16.3-beta.1) 下载 Windows x64 包，并解压到另一个新目录。本项目开发时使用该客户端版本，所需桌面运行时以官方 Release 为准。
2. 安装 [64 位 Python 3.13](https://www.python.org/downloads/windows/)（保留 Windows `py` 启动器）和 PowerShell 7。在项目包解压目录运行：

   ```powershell
   pwsh -File ./tools/install.ps1 -ClientPath "D:/Apps/MaaMiXian"
   ```

   把路径换成含有 `MFAAvalonia.exe` 的目录。脚本在该目录创建专用 Python 环境，安装依赖并获取经 SHA-256 校验的 OCR 模型。已有同版本 OCR 文件时，可传入 `-OcrPath <含 det.onnx、rec.onnx、keys.txt 的目录>`。
3. 打开 MuMu，启用 ADB，再运行安装目录的 `MFAAvalonia.exe`。选择当前 MuMu 设备，先单独试跑一项任务。升级时建议在新目录安装和验证。

GitHub 自动生成的 Source code ZIP 用于查看源码。日常安装请下载 Release 的 `-project.zip` 资产。Release 也会附上 `.zip.sha256`，可用 `Get-FileHash` 核对。

## 首次上传 GitHub

先确定自有代码的开源许可证（例如 MIT），在仓库根目录保存带实际权利人署名的 `LICENSE`。确认识别模板的公开再分发条件，并检查 [第三方项目和素材说明](../THIRD_PARTY_NOTICES.md)。需要先验证流程时，可先使用私有仓库，等审核完毕再决定公开范围。

在 GitHub 创建空仓库。在 MaaMiXian 项目根目录打开终端，检查准备提交的文件：

```powershell
git status --short --untracked-files=all
git add .
git diff --cached --stat
git diff --cached --check
git commit -m "Prepare MaaMiXian for GitHub releases"
git branch -M main
git remote add origin https://github.com/你的用户名/MaaMiXian.git
git push -u origin main
```

已经绑定 `origin` 时，先用 `git remote -v` 核对地址。确认 Actions 已启用。推送 main 后，`Build MaaMiXian` 自动校验、测试并生成试装 ZIP，可在该次运行的 **Artifacts** 下载。也可从 Actions 手动运行同一工作流。

## 发版

试装通过后，核对 `interface.json` 的 `version`，提交并推送，再给同一提交打标签。当前版本的命令如下：

```powershell
git tag -a v1.0.0 -m "MaaMiXian 1.0.0"
git push origin v1.0.0
```

工作流用标签和项目版本交叉校验，随后把 ZIP 和 SHA-256 上传到 Release 草稿。打开 **Releases**，检查资产和发布说明，点击 **Publish release**。如果仓库或组织限制 `GITHUB_TOKEN` 写权限，可从 Actions 下载产物，再在 Releases 手动创建草稿并附上两个文件。

## 本地打包

```powershell
pwsh -File ./tools/validate.ps1
py -3.13 -m pip install -r requirements.txt
py -3.13 -X utf8 -m unittest discover -s tests
py -3.13 tools/package.py --tag v1.0.0
```

产物在 `dist/`。打包脚本按清单收集源码、流程、识别模板和活动配置。Windows 客户端、DLL、本机配置、日志、录屏以及 OCR 二进制由安装流程或开发环境单独管理。活动配置的有效期、掉落和入口更新见 [均衡刷取](balanced.md)。
