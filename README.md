# MaaMiXian · 物华弥新

MaaMiXian 是《物华弥新》的自动化小助手，支持日常任务、体力刷取和部分活动玩法。项目使用 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 进行图像识别、OCR 和模拟器控制，使用 [MFAAvalonia](https://github.com/MaaXYZ/MFAAvalonia) 提供任务配置和运行界面。

**[下载最新版 Windows 便携包](https://github.com/AutomateMAA/MAAMiXian/releases/latest)**

## 下载与安装

1. 打开 [GitHub Releases](https://github.com/AutomateMAA/MAAMiXian/releases/latest)，展开 **Assets**，下载 `MaaMiXian-v版本-win-x64-MFAA.zip`。GitHub 自动生成的 **Source code** 压缩包仅供查看源码。
2. 将 ZIP 完整解压到可写目录，双击根目录的 `MaaMiXian.exe`。便携包已包含客户端、Python Agent、OCR 模型和任务资源。
3. 启动 MuMu 模拟器，开启 ADB 调试，使用横屏平板模式。测试分辨率为 **1600×900**。
4. 首次打开时，在客户端选择 **MuMu 安卓模拟器** 并连接。按需添加「日常任务」和「各种小游戏」配置中的任务。使用「启动游戏」任务时，选择与账号一致的官服或 B 服。

升级时可解压到新目录。需要沿用设置时，先备份旧目录的 `config/`，再迁移到新目录。运行库提示、校验文件和打包说明见仓库内的 [安装与发布](docs/release.md)。

## 当前任务

顶部的「各种小游戏」配置提供 [山河有灵 · 垦荒拓野](docs/reclaim.md)，可选刷次数或高分模式。

[智能均衡刷材料（活动）](docs/balanced.md)：扫描 12 种蓝、金材料库存，优先刷数量最少的材料。每次任务只扫描一次。当前适配刹那春秋 → 垂落芳影 → 欲跨彩云 → 历程回顾 → 寻仙 05–12。

[启动游戏](docs/startup.md)：放在队列首位，启动应用并处理公告、进入和签到，确认主页后完成。支持签到奖励和连续推广弹窗的关闭。配套“关闭游戏”任务放在队列末尾，通过MaaFramework结束游戏应用进程。

[体力刷取（基础训练）](docs/farming.md)：九种材料、对应难度、指定总次数或刷到体力不足、保留体力、好感满时一键调整。

[派遣公司收取](docs/company.md)：收取资源、获取感应、博行易物机三个独立开关，默认开启；易物机投币一次。

[邮件、任务奖励、免费商店与行会签到](docs/daily.md)：四个独立任务。商店仅覆盖录屏中的免费每日补贴。

[饮茶](docs/tea.md)：默认第一种茶叶，可选1至7次；按红心数字选人，对话优先红心、否则选末项。

[器者征集流程及测试说明](docs/recruitment.md)，支持领取结果、跳过动画、按库存选择1~4次征集、可选加速循环并返回主页。加速默认关闭，详见 [执行节奏、超时与加速说明](docs/acceleration.md)。

以下为通识外勤：

游戏主页 → 演训 → 通识课程外勤 → 一键领取（有已完成外勤时）→ 外勤成功弹窗点击领取 → 识别并关闭奖励提示 → 统一外勤 → 确认 → 等待 2 秒 → 左上角小房子 → 验证主页。

- 环境：MuMu，1600×900，平板模式，横屏。
- 通识外勤支持从主页、演训页、通识外勤页或确认弹窗开始。
- 保留游戏当前的外勤时长和队伍，不点击时长选项。示例截图显示 20 小时。
- 每一步识别成功后才点击；单个阶段等待上限 5 秒。识别超时会尝试返回主页并跳过本任务；恢复主页失败才使任务失败。
- 已完成外勤通过OCR识别“一键领取”并领取，然后继续派遣；外勤仍在进行时的“统一召回”保持等待单步超时后返回主页，继续下一任务。
- 当前完成判断为“提交确认并返回主页”；尚无派遣成功状态截图，不能独立证明所有外勤都已派出，需首次实测核对。

## 文件说明

- `interface.json`：控制器、资源包和任务入口。
- `resource/pipeline/general_training.json`：识别与点击流程。
- `resource/image/general_training/`：720p 识别模板。
- `docs/templates.json`：模板来源、归一化尺寸和裁剪区域。
- `tools/validate.ps1`：PowerShell 7 下执行 JSON Schema 和引用检查。由于 PowerShell 校验器无法解析官方 Schema 的 int128 极值，校验时在内存中将这些未用到的边界收窄为 Decimal 范围，并内联自定义 Schema；磁盘上的官方快照保持不变。
- `schema/`：下载自 MaaFramework 官方 main 的 Schema，作为本次验证的快照。

附件原始尺寸为 1601×900，已归一化为 1280×720 后裁剪；实际 MuMu 1600×900 的截图会由控制器缩放到 1280×720。该 1 像素差异和缩放算法差异需在实测中确认。模板不包含账号头像、昵称或主界面立绘。

## 框架与协议

任务入口和控制器定义在 `interface.json`，遵循 Project Interface V2。识别、点击和页面流转由 MaaFramework 的 Pipeline 执行。MFAAvalonia 读取这些配置，供用户选择设备、设置选项和运行任务。

- [MaaFramework Pipeline 协议](https://maafw.com/docs/3.1-PipelineProtocol/)
- [MaaFramework Project Interface V2 协议](https://maafw.com/docs/3.3-ProjectInterfaceV2/)

新任务可按 [任务提供模板](docs/task-spec.md) 整理录屏、分支和结束条件。

## 致谢

- 感谢提供自动化引擎、Python 接口与客户端的开发者。[MaaFramework](https://github.com/MaaXYZ/MaaFramework) · [MFAAvalonia](https://github.com/MaaXYZ/MFAAvalonia)
- 感谢提供 OCR 模型和推理资源的项目。[MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets) · [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)
- 项目结构、任务组织和发布流程参考了其他 Maa 项目，README 的下载说明参考了 MaaPetit。[MaaPracticeBoilerplate](https://github.com/MaaXYZ/MaaPracticeBoilerplate) · [M9A](https://github.com/MAA1999/M9A) · [MaaTOT](https://github.com/Coxwtwo/MaaTOT) · [MaaPetit](https://github.com/architect9331/MaaPetit)

项目代码采用 [MIT 许可证](LICENSE)。第三方依赖与游戏素材的权利说明见 [第三方项目和素材说明](THIRD_PARTY_NOTICES.md)。
