# 安装与发布

## 在 Windows x64 安装

1. 从 Release 下载 Windows x64 的 `MaaMiXian-v版本-win-x64-MFAA.zip`，完整解压到可写目录。
2. 启动模拟器并开启 ADB，双击 `MFAAvalonia.exe`。首次选择设备、连接并添加所需任务。客户端启动提示缺少 Windows 运行库时，按 MFAAvalonia 的说明安装 .NET 10 Desktop Runtime 或 VC++ x64 运行库。
3. 先单独试跑一项任务。升级时建议解压到新目录，需要沿用设置时备份并迁移自己的 `config/`。

便携包内已包含 MFAAvalonia、Python Agent、OCR 和任务配置。Release 的 `-project.zip` 可用于手动集成，GitHub 自动生成的 Source code ZIP 用于查看源码。每个打包附件旁都有 `.zip.sha256`，可用 `Get-FileHash` 核对。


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

试装通过后，先在 `interface.json` 更新 `version` 并合入 `main`。在已同步的 `main` 上，用该版本生成标签：

```powershell
$version = (Get-Content -Raw interface.json | ConvertFrom-Json).version
$tag = "v$version"
git tag -a $tag -m "填写本次更新说明"
git push origin $tag
```

工作流用标签和项目版本交叉校验，随后把 ZIP 和 SHA-256 上传到 Release 草稿。在 **Assets** 看到 `-win-x64-MFAA.zip` 及对应的 `.sha256` 后，再点 **Publish release**。如果需要手动上传，从当次 Actions 的 **Artifacts** 下载并解开 `MaaMiXian-packages`，把里面的便携 ZIP 和校验文件添加到 Release。

## 本地打包

```powershell
pwsh -File ./tools/validate.ps1
py -3.13 -m pip install -r requirements.txt
py -3.13 -X utf8 -m unittest discover -s tests
py -3.13 tools/package.py
pwsh -File ./tools/package-portable.ps1
```

产物在 `dist/`。打包脚本按清单收集源码、流程、识别模板和活动配置。便携包步骤从官方发行源获取 Windows 客户端、Python 和 OCR。工作区已有的客户端、本机配置、日志及录屏不进入发布包。活动配置的有效期、掉落和入口更新见 [均衡刷取](balanced.md)。
