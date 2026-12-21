# QSV to MP4 桌面转换器（GUI）

一个带图形交互界面的 `.qsv → .mp4` 转换工具。基于流拷贝（`-c copy`）封装，
不重编码、不二次压缩，转换过程不改动原始音视频码流。

> ⚠️ **用途与法律提示（请先阅读）**
> 本仓库**仅用于技术学习与研究**，不授予任何实际使用、商业用途或再分发权利；
> 不得用于破解、绕过版权保护措施或传播未授权内容。使用者须确保对所处理文件
> 拥有合法权利，并自行承担一切法律责任。详见 [LICENSE](./LICENSE) 第三部分免责声明。

## 功能

- 选择单个/多个 QSV 文件，或选择整个文件夹批量转换（可选递归扫描子目录）
- 自定义输出目录；可选“跳过已存在的 MP4”
- 文件列表实时显示状态（待转换 / 转换中 / 成功 / 失败）与大小
- 进度条 + 成功/失败计数 + 实时日志区
- 后台线程执行转换，界面不卡死

## 下载安装（macOS）

在 [Releases](../../releases) 下载 `QSV2MP4-macos.dmg`：

1. 挂载 dmg，把 `QSV2MP4.app` 拖入「应用程序（Applications）」；
2. 首次打开若提示“无法验证开发者 / 已损坏”，请在 `QSV2MP4.app` 上**右键 → 打开**，
   或在终端执行：
   ```bash
   xattr -dr com.apple.quarantine /Applications/QSV2MP4.app
   ```
3. 应用已**内嵌 `ffmpeg` / `ffprobe`**，无需单独安装。

> 说明：当前安装包构建于 **Apple Silicon（arm64）macOS**；内嵌的 ffmpeg 为 x86_64
> 静态构建，经 **Rosetta 2** 运行。首次启动若系统提示安装 Rosetta，请同意安装。
> 应用未做 Apple 开发者签名与公证，仅建议在本人设备上学习研究使用。

## 运行环境（源码）

- 操作系统：当前仅提供 **macOS** 安装包；Windows / Android 暂不可用（见文末矩阵）
- 运行依赖：内嵌静态 `ffmpeg` / `ffprobe`；源码开发态可使用系统 ffmpeg（`brew install ffmpeg`）
- GUI 基于 Python 标准库 `tkinter`，**运行期无第三方 Python 依赖**

## 从源码运行

```bash
# 需先具备 ffmpeg / ffprobe（开发态）
python3 app.py
```

## 打包为 macOS App

```bash
python3 -m venv .venv
.venv/bin/pip install pyinstaller
# 将静态 ffmpeg / ffprobe 放入 vendor/ 后随包打入
.venv/bin/pyinstaller --windowed --noconfirm --name QSV2MP4 \
    --add-binary "vendor/ffmpeg:bin" \
    --add-binary "vendor/ffprobe:bin" \
    --collect-submodules qsv_engine app.py
# 产物：dist/QSV2MP4.app；再用 hdiutil 打包为 .dmg
```

## 目录结构

```
qsv2mp4-app/
├── app.py          # tkinter 图形界面（本仓库新增部分）
├── qsv_engine.py   # QSV 解析 / 解包 / ffmpeg 封装引擎（改编自上游）
├── LICENSE         # 原始 MIT 许可 + 衍生附加条款 + 免责声明
└── README.md
```

## 来源与致谢

底层 QSV 解析与转换引擎改编自上游开源项目：

- **上游仓库**：[Rock3Yu/qsv2mp4](https://github.com/Rock3Yu/qsv2mp4)
- **原作者**：Rock YU（Copyright © 2026）
- **原始许可**：MIT License

由衷感谢原作者逆向整理出的容器解析与解包思路。本仓库保留其原始版权
与 MIT 许可声明；GUI 封装部分按“仅供学习研究”的附加条款发布。

## 许可与使用限制

- 原始引擎代码：遵循上游 **MIT License**，版权归 Rock YU 所有。
- 本仓库新增的 GUI 与文档：**仅限学习研究**，禁止实际使用、商业用途、
  公开或二次分发，禁止用于绕过版权保护措施。

完整条款与免责声明见 [LICENSE](./LICENSE)。

## 三端现状与后续

| 端 | 状态 | 说明 |
|---|---|---|
| macOS | ✅ 已提供 dmg 安装包 | PyInstaller 打包 `.app` + hdiutil 生成 dmg，内嵌静态 ffmpeg |
| Windows | ❌ 暂不可用 | PyInstaller 不支持 macOS→Windows 交叉编译；需在 Windows 环境（或 Wine）中用同一源码打包 exe |
| Android | ❌ 暂不可用 | 当前界面为 Python tkinter，无法编译为 APK；需改用 Kotlin 原生或 Flutter 等框架重写界面（含屏幕适配），并配套安卓 ffmpeg 方案与 JDK/SDK/NDK 构建环境 |

## 免责声明摘要

本工具按“现状（AS IS）”提供，不提供任何明示或默示担保。发布者不鼓励、
不协助、不纵容侵犯著作权或绕过 DRM/版权保护的行为；因使用本仓库引发的
任何索赔、损失或法律责任，由使用者自行承担。
