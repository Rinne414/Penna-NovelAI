<hr>

<div align="center">

<img src="https://raw.githubusercontent.com/storyAura/Penna/main/assets/avatar.png" width="96" alt="Penna">

<h1 align="center">Penna-NovelAI</h1>

</div>

<pre align="center">让 Penna 用 NovelAI 出图的插件</pre>

简体中文 | [English](README.en.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![Penna](https://img.shields.io/badge/Penna-1.0.5--261206--13--dev-F26D7D)](https://github.com/storyAura/Penna) [![NovelAI](https://img.shields.io/badge/NovelAI-V4%20%7C%20V4.5%20%7C%20V5-7C3AED)](https://novelai.net) [![SLIM](https://img.shields.io/badge/Best%20Practices%20from-SLIM-blue)](https://nasa-ammos.github.io/slim/)

[Penna 羽毛笔](https://github.com/storyAura/Penna) 的出图插件。Penna 是文生图提示词工作台,平时以 ComfyUI 为出图后端;装上这个插件后,右侧栏 ComfyUI 下面多一个 NovelAI 面板,打开「用 NovelAI 出图」,工作台的出图按钮、Agent 出图、SillyTavern 联动都改由 NovelAI 出图,出图队列、「出图」页签和档案库照常使用。

[Penna](https://github.com/storyAura/Penna) | [Penna 插件规范](https://github.com/storyAura/Penna/blob/dev/docs/plugin-spec.md) | [问题反馈](https://github.com/storyAura/Penna-NovelAI/issues)

## 交流群

Penna 反馈交流群(QQ 群):**1136061419**

## Features

* **Anlas 与预计花费**:面板顶上显示 Anlas 余额、会员等级,以及按眼前设置出一张的预计花费;Opus 会员出 1024×1024 以内、28 步以内的图显示「这张免费」,V5 另显示 Opus 免费额度还剩多少。
* **模型与尺寸**:V5 / V4.5 / V4 的 Full 与 Curated,常用尺寸;区域控制、漫画分镜的画板尺寸优先。
* **负面提示词**:负面预设和自己写的负面提示词。
* **固定前后缀**:每次出图都接在提示词两头,适合画风、画师串。
* **角色提示词**:手动加角色,位置选「AI 决定」或 5×5 格子,卡片上的开关可暂时停用;Agent 成稿里【角色·名字】的段、区域控制的人物框自动变成角色提示词。
* **精准参考**(V4.5、V5):可以放几张参考图,每张选参考内容(角色、风格、角色+风格、服装)和强度;图可以拖进来或 Ctrl+V 粘贴。服装参考、「服装也照着」只有 V5 有,贴合度只有 V4.5 有。
* **氛图转移**(V4、V4.5):几张氛图各调强度和信息提取。每张图头一次用要编码(2 Anlas),之后不再花。V5 没有氛图转移,用「风格」的精准参考;氛图和精准参考不能同时用。
* **图生图**:选一张底图,调重绘幅度和噪点。
* **采样**:步数、提示词相关度、采样器、种子、CFG 回调。
* **令牌加密保存**:Persistent API Token 存进 Penna 加密的 keys.dat。

## Contents

* [Quick Start](#quick-start)
* [Changelog](#changelog)
* [FAQ](#frequently-asked-questions-faq)
* [Contributing Guide](#contributing)
* [License](#license)
* [Support](#support)

## Quick Start

### Requirements

* [Penna](https://github.com/storyAura/Penna) 1.0.5-261206-13-dev 或更新版本
* Python 3(命令行里能运行 `python`)。用到参考图、氛图、底图时要 Pillow:没装的话第一次用时自动从 PyPI 下载(约 7 MB),装进插件自己的数据文件夹,不动电脑上的 Python 环境
* NovelAI 的 Persistent API Token:登录 novelai.net → User Settings → Account → Get Persistent API Token

### Setup Instructions

1. Penna「设置 → 实验性功能」打开「插件」。
2. 点「从 GitHub 安装」,填入:
   ```
   https://github.com/storyAura/Penna-NovelAI
   ```
   也可以从 [Releases](https://github.com/storyAura/Penna-NovelAI/releases) 下载 `novelai.zip`,拖进插件那一块。
3. 点 NovelAI 卡片标题行的箭头,填 Persistent API Token。

### Run Instructions

1. 点右侧栏 ComfyUI 下面的 NovelAI 图标,打开「用 NovelAI 出图」,图标右下角亮绿点。
2. 照常在工作台出图,或让 Agent 出图。图出现在「出图」页签和对话里。
3. 关掉开关回到 ComfyUI。

### Usage Examples

* 看这张要花多少:改尺寸、步数、模型时,面板顶上的预计花费跟着变
* 固定画风:在「固定前后缀」的前缀里写画师串
* 双人构图:「角色提示词」加两个角色,位置分别点左右两格
* 照着一张立绘画:把立绘拖进「精准参考」,参考内容选「角色+风格」
* 换一套衣服:V5 下再拖进一张服装图,参考内容选「服装」
* 在一张图上改:「图生图」选那张图当底图,重绘幅度越小越像原图

### Test Instructions

```
python server/check.py
```

起一个假的 NovelAI 服务器检查请求、价钱和返回,打印 `ok` 即通过。

## Changelog

版本记录见 [Releases](https://github.com/storyAura/Penna-NovelAI/releases)。Penna 里从 GitHub 装的插件,在卡片上点「检查更新」即可更新。

## Frequently Asked Questions (FAQ)

1. 面板顶上提示「先在设置页 NovelAI 卡片里填令牌」
   - 令牌只在「设置 → 实验性功能 → 插件」的 NovelAI 卡片里填,侧栏面板里没有这一项。
2. 插件卡片上显示启动不了
   - 电脑上要能运行 `python`;Windows 上装 Python 时勾选「Add python.exe to PATH」。
3. 提示「用参考图要 Pillow,自动安装没成功」
   - 多半是连不上 PyPI。在命令行运行 `pip install pillow`,再在插件卡片上点重启。
4. Opus 会员为什么还要花 Anlas
   - 超过 1024×1024 像素或 28 步、用了精准参考(每张参考图 5 点)、氛图头一次编码(每张 2 点),或 V5 的免费额度用完了,都会花 Anlas。
5. 面板上找不到氛图转移、贴合度、服装参考
   - 这几项只在有它的模型下显示:氛图转移是 V4、V4.5,贴合度是 V4.5,服装参考的开关是 V5。
6. 出图报错
   - 错误写在那一单出图上,先说是什么事、该怎么办,括号里是 NovelAI 的原话。这个账号正在网页上出图时(429),插件会等几秒自己再试两次。

## Contributing

1. 提一个 [Issue](https://github.com/storyAura/Penna-NovelAI/issues) 说明要改什么
2. [Fork](https://github.com/storyAura/Penna-NovelAI/fork) 本仓库并在自己的分支上修改,改完跑一遍 `python server/check.py`
3. 提交 Pull Request

插件的写法见 [Penna 插件规范](https://github.com/storyAura/Penna/blob/dev/docs/plugin-spec.md)「出图后端」一节。

## License

[MIT](LICENSE)。请求写法参考了 [DesmondFox/novelai-mcp](https://github.com/DesmondFox/novelai-mcp)(MIT),Anlas 的算法参考了 [LlmKira/novelai-python](https://github.com/LlmKira/novelai-python)(Apache-2.0)。

## Support

在 [Issues](https://github.com/storyAura/Penna-NovelAI/issues) 反馈问题,或加入 Penna 反馈交流群 · QQ 群 1136061419。维护者:[storyAura](https://github.com/storyAura)
