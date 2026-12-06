# 第三方项目和素材说明

- [MaaFramework](https://github.com/MaaXYZ/MaaFramework)（LGPL-3.0）提供图像识别、设备控制和 Python 接口。仓库的 `schema/` 是上游的 JSON Schema 快照，许可证见 `schema/LICENSE.md`。便携包使用官方 MFAAvalonia 发行版所带的引擎和 PyPI 提供的 SDK。
- [MFAAvalonia](https://github.com/MaaXYZ/MFAAvalonia)（GPL-3.0）提供图形界面。便携包从官方 Release 获取客户端，随包提供许可与源码链接。
- [MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets/tree/main/OCR/ppocr_v6/small)（仓库许可 MIT）提供转换后的 PP-OCRv6 small 文件，其原始来源为 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)（Apache-2.0）。打包脚本从上游获取对应文件并校验 SHA-256。
- Python 依赖及版本见 `requirements.txt`，由 PyPI 安装，随各自的分发包保留上游许可证。
- [MaaPracticeBoilerplate](https://github.com/MaaXYZ/MaaPracticeBoilerplate)、[M9A](https://github.com/MAA1999/M9A) 和 [MaaTOT](https://github.com/Coxwtwo/MaaTOT) 是项目结构、任务组织和发布流程的参考。M9A 仓库采用 AGPL-3.0，均衡刷取根据物华弥新界面独立实现。
- `resource/image/` 是从《物华弥新》画面裁剪的识别模板，图像权利归相应权利人所有。项目代码许可的范围不包括这些图像，公开仓库和 ZIP 前需确认其再分发条件。
- `Assets/logo.png` 与 `Assets/logo.ico` 基于用户提供的截图抠图处理，原图权利不由项目代码许可证授予。
