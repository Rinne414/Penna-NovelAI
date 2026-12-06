<hr>

<div align="center">

<img src="https://raw.githubusercontent.com/storyAura/Penna/main/assets/avatar.png" width="96" alt="Penna">

<h1 align="center">Penna-NovelAI</h1>

</div>

<pre align="center">A plugin that lets Penna generate images with NovelAI</pre>

[简体中文](README.md) | English

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![Penna](https://img.shields.io/badge/Penna-1.0.5--261206--13--dev-F26D7D)](https://github.com/storyAura/Penna) [![NovelAI](https://img.shields.io/badge/NovelAI-V4%20%7C%20V4.5%20%7C%20V5-7C3AED)](https://novelai.net) [![SLIM](https://img.shields.io/badge/Best%20Practices%20from-SLIM-blue)](https://nasa-ammos.github.io/slim/)

An image backend plugin for [Penna](https://github.com/storyAura/Penna), a text-to-image prompt workbench that normally uses ComfyUI. With this plugin installed, a NovelAI panel appears under ComfyUI in the right sidebar. Switch on **Generate with NovelAI**, and the workspace generate buttons, Agent generation and the SillyTavern bridge all generate with NovelAI, while the queue, the **Generate** tab and the archive work as usual.

[Penna](https://github.com/storyAura/Penna) | [Penna plugin spec](https://github.com/storyAura/Penna/blob/dev/docs/plugin-spec.md) (Chinese) | [Issues](https://github.com/storyAura/Penna-NovelAI/issues)

## Community

Penna feedback and discussion group on QQ (Chinese): **1136061419**

## Features

* **Anlas and estimated cost**: the top of the panel shows your Anlas balance, plan, and the estimated cost of one image with the current settings. Opus images up to 1024×1024 and 28 steps show as free; V5 also shows how much of the Opus free quota is left.
* **Models and sizes**: V5 / V4.5 / V4, Full and Curated, with common sizes; canvas sizes from Regional Control and Comic Storyboard take priority.
* **Negative prompt**: a negative preset plus your own negative prompt.
* **Fixed prefix & suffix**: added around every prompt, handy for style or artist tags.
* **Character prompts**: add characters by hand with a position (**AI's choice** or a 5×5 grid) and a switch to disable them for now; 【角色·Name】 sections in Agent drafts and character boxes in Regional Control become character prompts automatically.
* **Precise reference** (V4.5, V5): several reference images, each with its own use (Character, Style, Character & Style, Outfit) and strength; drop images in or paste with Ctrl+V. Outfit and **Prefer same outfit** are V5 only; fidelity is V4.5 only.
* **Vibe transfer** (V4, V4.5): several vibe images, each with strength and information extracted. An image is encoded the first time it is used (2 Anlas) and free afterwards. V5 has no vibe transfer; use a Style precise reference there. Vibe and precise reference cannot be combined.
* **Image to image**: pick a source image and set strength and noise.
* **Sampling**: steps, prompt guidance, sampler, seed and CFG rescale.
* **Encrypted token**: the Persistent API Token is stored in Penna's encrypted keys.dat.

## Contents

* [Quick Start](#quick-start)
* [Changelog](#changelog)
* [FAQ](#frequently-asked-questions-faq)
* [Contributing Guide](#contributing)
* [License](#license)
* [Support](#support)

## Quick Start

### Requirements

* [Penna](https://github.com/storyAura/Penna) 1.0.5-261206-13-dev or later
* Python 3 (`python` runs from the command line). Reference, vibe and source images need Pillow: if it is missing, the plugin downloads it from PyPI on first use (about 7 MB) into its own data folder and leaves your Python environment alone
* A NovelAI Persistent API Token: novelai.net → User Settings → Account → Get Persistent API Token

### Setup Instructions

1. In Penna, switch on **Plugins** under **Settings → Experimental**.
2. Click **Install from GitHub** and enter:
   ```
   https://github.com/storyAura/Penna-NovelAI
   ```
   Alternatively, download `novelai.zip` from [Releases](https://github.com/storyAura/Penna-NovelAI/releases) and drop it onto the plugin area.
3. Expand the NovelAI card with the arrow on its title row and enter the Persistent API Token.

### Run Instructions

1. Click the NovelAI icon under ComfyUI in the right sidebar and switch on **Generate with NovelAI**; the icon shows a green dot.
2. Generate from the workspace or ask the Agent as usual. Images appear in the **Generate** tab and in the chat.
3. Switch it off to go back to ComfyUI.

### Usage Examples

* See what an image costs: the estimate at the top of the panel follows size, steps and model
* Keep a fixed style: put artist tags in the prefix under **Fixed prefix & suffix**
* Two-character compositions: add two characters under **Character prompts** and pick left and right cells
* Draw after a character sheet: drop it into **Precise reference** and pick Character & Style
* Change the outfit: on V5, drop in an outfit image as well and pick Outfit
* Rework an image: choose it as the source under **Image to image**; lower strength stays closer to it

### Test Instructions

```
python server/check.py
```

Runs against a fake NovelAI server, checking requests, prices and responses, and prints `ok` when everything passes.

## Changelog

See [Releases](https://github.com/storyAura/Penna-NovelAI/releases). Plugins installed from GitHub update from **Check for updates** on their card in Penna.

## Frequently Asked Questions (FAQ)

1. The panel says to enter the token in the NovelAI card
   - The token lives only in the NovelAI card under **Settings → Experimental → Plugins**; the sidebar panel does not hold it.
2. The plugin card says it cannot start
   - `python` must run on this PC; on Windows, tick **Add python.exe to PATH** when installing Python.
3. "Reference images need Pillow and the automatic install failed"
   - Usually PyPI is unreachable. Run `pip install pillow` in a terminal, then click restart on the plugin card.
4. Why does Opus still spend Anlas?
   - Images over 1024×1024 pixels or 28 steps, precise reference (5 per reference image), the first encoding of a vibe image (2 each), and V5 once the free quota is used up all cost Anlas.
5. Vibe transfer, fidelity or the outfit switch is missing from the panel
   - They only show on models that have them: vibe transfer on V4 and V4.5, fidelity on V4.5, the outfit switch on V5.
6. A generation fails
   - The error is shown on that job: what happened and what to do, with NovelAI's own words in brackets. When the account is generating on the website (429), the plugin waits a few seconds and retries twice.

## Contributing

1. Open an [issue](https://github.com/storyAura/Penna-NovelAI/issues) describing the change
2. [Fork](https://github.com/storyAura/Penna-NovelAI/fork) this repository, work on a branch and run `python server/check.py`
3. Open a pull request

See the **出图后端** (image backend) section of the [Penna plugin spec](https://github.com/storyAura/Penna/blob/dev/docs/plugin-spec.md) for how plugins work.

## License

[MIT](LICENSE). Request format based on [DesmondFox/novelai-mcp](https://github.com/DesmondFox/novelai-mcp) (MIT); the Anlas formula follows [LlmKira/novelai-python](https://github.com/LlmKira/novelai-python) (Apache-2.0).

## Support

Report problems in [Issues](https://github.com/storyAura/Penna-NovelAI/issues), or join the Penna feedback group · QQ group 1136061419. Maintainer: [storyAura](https://github.com/storyAura)
