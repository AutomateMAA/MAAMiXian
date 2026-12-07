# MaaMiXian · 物华弥新

基于 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 的独立游戏资源项目。包含启动游戏、通识外勤、器者征集、饮茶、派遣公司收取、体力刷取和日常领取。器者征集支持可选的一键加速循环，默认关闭加速。详细设置见 [执行节奏、超时与加速说明](docs/acceleration.md)。

## 当前任务

顶部的「各种小游戏」配置提供 [山河有灵 · 垦荒拓野](docs/reclaim.md)，可选刷次数或高分模式。

[智能均衡刷材料（活动）](docs/balanced.md)：扫描 12 种蓝、金材料库存，优先刷数量最少的材料。每次任务只扫描一次。当前适配山河有灵 → 持正护法 → 兴波 04–09。

[启动游戏](docs/startup.md)：放在队列首位，启动应用并处理公告、进入和签到，确认主页后完成。支持签到奖励和连续推广弹窗的关闭。配套“关闭游戏”任务放在队列末尾，通过MaaFramework结束游戏应用进程。

[体力刷取（基础训练）](docs/farming.md)：九种材料、对应难度、指定总次数或刷到体力不足、保留体力、好感满时一键调整。

[派遣公司收取](docs/company.md)：收取资源、获取感应、博行易物机三个独立开关，默认开启；易物机投币一次。

[邮件、任务奖励、免费商店与行会签到](docs/daily.md)：四个独立任务。商店仅覆盖录屏中的免费每日补贴。

[饮茶](docs/tea.md)：默认第一种茶叶，可选1至7次；按红心数字选人，对话优先红心、否则选末项。

[器者征集流程及测试说明](docs/recruitment.md)，支持领取结果、跳过动画、按库存选择1~4次征集、可选加速循环并返回主页。

以下为通识外勤：

游戏主页 → 演训 → 通识课程外勤 → 一键领取（有已完成外勤时）→ 外勤成功弹窗点击领取 → 识别并关闭奖励提示 → 统一外勤 → 确认 → 等待 2 秒 → 左上角小房子 → 验证主页。

- 环境：MuMu，1600×900，平板模式，横屏。
- 通识外勤支持从主页、演训页、通识外勤页或确认弹窗开始。
- 保留游戏当前的外勤时长和队伍，不点击时长选项。示例截图显示 20 小时。
- 每一步识别成功后才点击；单个阶段等待上限 5 秒。识别超时会尝试返回主页并跳过本任务；恢复主页失败才使任务失败。
- 已完成外勤通过OCR识别“一键领取”并领取，然后继续派遣；外勤仍在进行时的“统一召回”保持等待单步超时后返回主页，继续下一任务。
- 当前完成判断为“提交确认并返回主页”；尚无派遣成功状态截图，不能独立证明所有外勤都已派出，需首次实测核对。

## 安装

在 [GitHub Releases](https://github.com/AutomateMAA/MAAMiXian/releases/latest) 的 **Assets** 下下载 `MaaMiXian-v版本-win-x64-MFAA.zip`。完整解压后，双击根目录的 `MFAAvalonia.exe`。首次在客户端选择模拟器并配置任务。GitHub 自动生成的 **Source code** 压缩包仅包含源码。安装和发版步骤见 [安装与发布](docs/release.md)。


## 文件说明

- `interface.json`：控制器、资源包和任务入口。
- `resource/pipeline/general_training.json`：识别与点击流程。
- `resource/image/general_training/`：720p 识别模板。
- `docs/templates.json`：模板来源、归一化尺寸和裁剪区域。
- `tools/validate.ps1`：PowerShell 7 下执行 JSON Schema 和引用检查。由于 PowerShell 校验器无法解析官方 Schema 的 int128 极值，校验时在内存中将这些未用到的边界收窄为 Decimal 范围，并内联自定义 Schema；磁盘上的官方快照保持不变。
- `schema/`：下载自 MaaFramework 官方 main 的 Schema，作为本次验证的快照。

附件原始尺寸为 1601×900，已归一化为 1280×720 后裁剪；实际 MuMu 1600×900 的截图会由控制器缩放到 1280×720。该 1 像素差异和缩放算法差异需在实测中确认。模板不包含账号头像、昵称或主界面立绘。

## 参考

- [Pipeline 协议](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/3.1-任务流水线协议.md)
- [Project Interface V2](https://github.com/MaaXYZ/MaaFramework/blob/main/docs/zh_cn/3.3-ProjectInterfaceV2协议.md)

依赖许可和游戏识别模板说明见 [第三方项目和素材说明](THIRD_PARTY_NOTICES.md)。

新任务可按 [任务提供模板](docs/task-spec.md) 整理录屏、分支和结束条件。
