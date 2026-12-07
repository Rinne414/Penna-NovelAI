# Penna 插件:NovelAI 出图(规范见 Penna 的 docs/plugin-spec.md「出图后端」)。
# 在右侧栏的 NovelAI 面板里打开「用 NovelAI 出图」后,Penna 出图时调这里的 hook_generate。
# 出图只用 Python 标准库;用到参考图、底图时要 Pillow,没装的话第一次用时自动装进插件自己的数据文件夹。
# 请求的写法参考了 DesmondFox/novelai-mcp(MIT)。
import base64
import hashlib
import io
import json
import math
import os
import random
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile

# stdout 只给 MCP 用,别的输出都进插件日志。
_mcp_out, sys.stdout = sys.stdout, sys.stderr

# 测试时换成假的服务器(server/check.py)。
BASE = os.environ.get('NAI_BASE_URL', 'https://image.novelai.net').rstrip('/')
LANG = os.environ.get('PENNA_LANG', 'zh')
EN = LANG in ('en', 'ja')
HANT = LANG == 'zh-Hant'
DATA = os.environ.get('PENNA_DATA_DIR') or os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(DATA, 'out')
LIB = os.path.join(DATA, 'lib')                     # 自动装的 Pillow 放这里,不动用户的 Python 环境

# 不想要的内容预设和质量词每个模型一套(照 NovelAI 网页版;整理自 Aaalice233/Aaalice_NAI_Launcher 的对照表)。
# 请求里另带预设的名字(ucPresetId)和编号提示(tag_hint_uc_preset),文字接在负面提示词后面。
UC_ID = {'strong': 'heavy', 'light': 'light', 'furry_focus': 'furryFocus', 'human_focus': 'humanFocus', 'none': 'none'}
UC_HINT = {'none': 0, 'strong': 2, 'light': 3, 'human_focus': 4, 'furry_focus': 5}
_FURRY_45 = ('{worst quality}, distracting watermark, unfinished, bad quality, {widescreen}, upscale, {sequence}, '
             '{{grandfathered content}}, blurred foreground, chromatic aberration, sketch, everyone, '
             '[sketch background], simple, [flat colors], ych (character), outline, multiple scenes, '
             '[[horror (theme)]], comic')
_FURRY_4 = ('{{worst quality}}, [displeasing], {unusual pupils}, guide lines, {{unfinished}}, {bad}, url, artist name, '
            '{{tall image}}, mosaic, {sketch page}, comic panel, impact (font), [dated], {logo}, ych, {what}, '
            '{where is your god now}, {distorted text}, repeated text, {floating head}, {1994}, {widescreen}, '
            'absolutely everyone, sequence, {compression artifacts}, hard translated, {cropped}, {commissioner name}, '
            'unknown text, high contrast')
_STRONG_45 = ('lowres, artistic error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, '
              'very displeasing, chromatic aberration, dithering, halftone, screentone, multiple views, logo, '
              'too many watermarks, negative space, blank page')
_HUMAN_45 = _STRONG_45 + ', @_@, mismatched pupils, glowing eyes, bad anatomy'
UC_TAGS = {
    'nai-diffusion-5': {
        'strong': _STRONG_45,
        'light': 'lowres, bad hands, bad anatomy, artistic error, sepia, white haze, worst quality, '
                 'very displeasing, jpeg artifacts, 0::ai-generated::',
        'furry_focus': _FURRY_45,
        'human_focus': _HUMAN_45,
    },
    'nai-diffusion-4-5-full': {
        'strong': _STRONG_45,
        'light': 'lowres, artistic error, scan artifacts, worst quality, bad quality, jpeg artifacts, '
                 'multiple views, very displeasing, too many watermarks, negative space, blank page',
        'furry_focus': _FURRY_45,
        'human_focus': _HUMAN_45,
    },
    'nai-diffusion-4-5-curated': {
        'strong': 'blurry, lowres, upscaled, artistic error, film grain, scan artifacts, worst quality, bad quality, '
                  'jpeg artifacts, very displeasing, chromatic aberration, halftone, multiple views, logo, '
                  'too many watermarks, negative space, blank page',
        'light': 'blurry, lowres, upscaled, artistic error, scan artifacts, jpeg artifacts, logo, '
                 'too many watermarks, negative space, blank page',
        'furry_focus': _FURRY_45,
        'human_focus': 'blurry, lowres, upscaled, artistic error, film grain, scan artifacts, bad anatomy, bad hands, '
                       'worst quality, bad quality, jpeg artifacts, very displeasing, chromatic aberration, halftone, '
                       'multiple views, logo, too many watermarks, @_@, mismatched pupils, glowing eyes, '
                       'negative space, blank page',
    },
    'nai-diffusion-4-full': {
        'strong': 'blurry, lowres, error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, '
                  'very displeasing, chromatic aberration, multiple views, logo, too many watermarks',
        'light': 'blurry, lowres, error, worst quality, bad quality, jpeg artifacts, very displeasing',
        'furry_focus': _FURRY_4,
        'human_focus': 'blurry, lowres, error, film grain, scan artifacts, worst quality, bad quality, '
                       'jpeg artifacts, very displeasing, chromatic aberration, multiple views, logo, '
                       'too many watermarks, bad anatomy, bad hands',
    },
    'nai-diffusion-4-curated': {
        'strong': 'blurry, lowres, error, film grain, scan artifacts, worst quality, bad quality, jpeg artifacts, '
                  'very displeasing, chromatic aberration, logo, dated, signature, multiple views, gigantic breasts',
        'light': 'blurry, lowres, error, worst quality, bad quality, jpeg artifacts, very displeasing, logo, dated, '
                 'signature',
        'furry_focus': _FURRY_4,
        'human_focus': 'blurry, lowres, error, film grain, scan artifacts, worst quality, bad quality, '
                       'jpeg artifacts, very displeasing, chromatic aberration, logo, dated, signature, '
                       'multiple views, gigantic breasts, bad anatomy, bad hands',
    },
}
QUALITY = {
    'nai-diffusion-5': 'very aesthetic, masterpiece, no text',
    'nai-diffusion-4-5-full': 'location, very aesthetic, masterpiece, no text',
    'nai-diffusion-4-5-curated': 'location, masterpiece, no text, -0.8::feet::, rating:general',
    'nai-diffusion-4-full': 'no text, best quality, very aesthetic, absurdres',
    'nai-diffusion-4-curated': 'rating:general, amazing quality, very aesthetic, absurdres',
}


def per_model(table, model):
    """按模型取那一套:键是接口模型名的开头,长的先比(4-5 在 4 前面);认不出的按 V4.5 Full。"""
    for key in sorted(table, key=len, reverse=True):
        if model.startswith(key):
            return table[key]
    return table['nai-diffusion-4-5-full']


# 面板上的模型名 → 接口的模型名;旧设置里存的接口名照样认。
MODELS = {
    'V5 Full': 'nai-diffusion-5-full',
    'V5 Curated': 'nai-diffusion-5-curated',
    'V4.5 Full': 'nai-diffusion-4-5-full',
    'V4.5 Curated': 'nai-diffusion-4-5-curated',
    'V4 Full': 'nai-diffusion-4-full',
    'V4 Curated': 'nai-diffusion-4-curated',
}

# 面板上的负面预设、采样器写 NovelAI 网页上的名字;旧设置里存的接口名照样认。
UC_NAMES = {'Light': 'light', 'Heavy': 'strong', 'Human Focus': 'human_focus', 'Furry Focus': 'furry_focus',
            'None': 'none'}
SAMPLERS = {
    'Euler Ancestral': 'k_euler_ancestral',
    'Euler': 'k_euler',
    'DPM++ 2M': 'k_dpmpp_2m',
    'DPM++ 2M SDE': 'k_dpmpp_2m_sde',
    'DPM++ 2S Ancestral': 'k_dpmpp_2s_ancestral',
    'DPM++ SDE': 'k_dpmpp_sde',
}

# 同一个账号同时只能出一张(多了回 429),一张一张来。
_one = threading.Lock()


def say(zh, en, hant=None):
    """照 Penna 的界面语言挑一句:英文、日文用英文,繁体中文用 hant(没写用简体)。"""
    return en if EN else (hant or zh) if HANT else zh


def join(*parts):
    return ', '.join(p.strip().strip(',').strip() for p in parts if p and p.strip().strip(','))


def number(value, default, lo, hi):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    return min(max(n, lo), hi)


def size_of(width, height, s):
    """Penna 给了尺寸(区域控制按画板)就用它,取 64 的倍数;没给用设置里选的。"""
    if width and height:
        return max(64, int(width) // 64 * 64), max(64, int(height) // 64 * 64)
    m = re.match(r'(\d+)\s*[x×]\s*(\d+)', str(s.get('size') or '832x1216'))
    return (int(m[1]), int(m[2])) if m else (832, 1216)


GRID = 'ABCDE'
# 成稿里人物段的标注:【角色·名字】(Agent 照清单 backend.prompt 这样写),也认【人物·…】。
CHAR_LABEL = re.compile(r'^(角色|人物|character)\s*[·・:：\-]?', re.I)
SECTION = re.compile(r'^【([^】]*)】(.*)$')


def clean(text):
    """Penna 的提示词里可能带着 ComfyUI 的 LoRA 写法,NovelAI 不认。"""
    return re.sub(r'<lora:[^>]*>', '', str(text or '')).strip().strip(',').strip()


def on(s, key, default=True):
    return str(setting(s, key, default)).lower() != 'false'


def cell(pos):
    """位置格子(A1–E5)换成画面上的点;「AI 决定」是 None。"""
    m = re.fullmatch(r'([A-E])([1-5])', str(pos or ''))
    if not m:
        return None
    return {'x': round(GRID.index(m[1]) * 0.2 + 0.1, 1), 'y': round((int(m[2]) - 1) * 0.2 + 0.1, 1)}


def split_draft(draft):
    """带标注的成稿:【角色·…】的段是角色提示词,其余的段拼成整体。没有角色段返回 None。"""
    parts, cur = [], None
    for line in str(draft or '').splitlines():
        if line.strip().startswith('〔译〕'):
            continue                                # Penna 的中文对照行,不是提示词
        m = SECTION.match(line.strip())
        if m:
            cur = {'char': bool(CHAR_LABEL.match(m[1].strip())), 'lines': [m[2]]}
            parts.append(cur)
        elif cur is not None:
            cur['lines'].append(line)
        elif line.strip():
            parts.append({'char': False, 'lines': [line]})
    text = lambda p: ' '.join(x.strip() for x in p['lines'] if x.strip())  # noqa: E731
    chars = [{'prompt': text(p)} for p in parts if p['char'] and text(p)]
    if not chars:
        return None
    return join(*[text(p) for p in parts if not p['char']]), chars


def split_layout(prompt, width, height):
    """区域控制交来的布局 JSON:人物框是角色提示词(框的中心是位置),别的块拼进整体。不是布局返回 None。"""
    try:
        j = json.loads(prompt)
    except ValueError:
        return None
    if not isinstance(j, dict) or not isinstance(j.get('items'), list):
        return None
    base, chars = [str((j.get('summary') or {}).get('caption') or '')], []
    for it in j['items']:
        if not isinstance(it, dict):
            continue
        cap = str(it.get('caption') or '').strip()
        if it.get('label') == 'text' and it.get('text'):
            cap = join(cap, f'text: "{it["text"]}"')
        if it.get('label') != 'character':
            base.append(cap)
            continue
        c = {'prompt': cap}
        bb = it.get('bbox')
        # 官方格式:[y_min, x_min, y_max, x_max],以画布中心为原点。
        if width and height and isinstance(bb, list) and len(bb) == 4:
            top, left, bottom, right = (float(v) for v in bb)
            c['center'] = {'x': round(min(max(((left + right) / 2 + width / 2) / width, 0), 1), 3),
                           'y': round(min(max(((top + bottom) / 2 + height / 2) / height, 0), 1), 3)}
        chars.append(c)
    return join(*base), chars


# ---------------------------------------------------------------- 参考图、底图(要 Pillow)

# 图都交给另起的一个 Python 处理(python main.py --prep):插件的主线程一直等着读 stdin,
# 这时在工具的子线程里第一次 import Pillow,Windows 上会卡死;另起一个就没有这回事,
# 刚自动装好的 Pillow 也马上能用。
BUCKETS = [(256, h) for h in range(4096, 3264, -64)] + [(320, h) for h in range(3264, 2688, -64)] + \
          [(384, h) for h in range(2688, 2304, -64)] + [(448, h) for h in range(2304, 2048, -64)] + \
          [(512, h) for h in range(2048, 1792, -64)] + [(576, 1792), (576, 1728), (576, 1664), (640, 1600), (640, 1536),
                                                        (704, 1472), (704, 1408), (768, 1344), (768, 1280), (832, 1216),
                                                        (896, 1152), (960, 1088), (1024, 1024)]
BUCKETS += [(h, w) for w, h in reversed(BUCKETS[:-1])]
NO_PILLOW = 3                                       # --prep 的退出码:没有 Pillow


def _prep_main():
    """python main.py --prep:stdin 进一行 JSON(一组 {path, how, width, height}),stdout 出一组 base64 的 PNG。"""
    try:
        from PIL import Image
    except ImportError:
        sys.exit(NO_PILLOW)
    out = []
    for job in json.loads(sys.stdin.buffer.read()):
        img = Image.open(job['path']).convert('RGB')
        w, h = img.size
        if job['how'] == 'bucket':                  # V5 的参考图:裁成比例最接近的一档(先放大到盖满,再从正中裁)
            ratio = math.log(max(w, 1) / max(h, 1))
            bw, bh = min(BUCKETS, key=lambda b: abs(ratio - math.log(b[0] / b[1])))
            if (w, h) != (bw, bh):
                k = max(bw / w, bh / h)
                rw, rh = max(math.floor(w * k + 0.5), bw), max(math.floor(h * k + 0.5), bh)
                left, top = (rw - bw) // 2, (rh - bh) // 2
                img = img.resize((rw, rh), Image.LANCZOS).crop((left, top, left + bw, top + bh))
        elif job['how'] == 'pad':                   # V4.5 的参考图:按比例缩放、补黑边成三种画布之一
            canvas = (1024, 1536) if h > w else (1536, 1024) if w > h else (1472, 1472)
            k = min(canvas[0] / w, canvas[1] / h)
            img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
            board = Image.new('RGB', canvas, (0, 0, 0))
            board.paste(img, ((canvas[0] - img.width) // 2, (canvas[1] - img.height) // 2))
            img = board
        elif job['how'] == 'cover':                 # 图生图的底图:盖满出图尺寸,多的从正中裁掉
            tw, th = job['width'], job['height']
            k = max(tw / w, th / h)
            rw, rh = max(round(w * k), tw), max(round(h * k), th)
            left, top = (rw - tw) // 2, (rh - th) // 2
            img = img.resize((rw, rh), Image.LANCZOS).crop((left, top, left + tw, top + th))
        elif max(w, h) > 1536:                      # 'fit'(氛图):只转成 PNG,太大的缩到长边 1536
            k = 1536 / max(w, h)
            img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, 'PNG')
        out.append(base64.b64encode(buf.getvalue()).decode())
    sys.stdout.write(json.dumps(out))


def _run_prep(jobs):
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(filter(None, [LIB, os.environ.get('PYTHONPATH')])),
           'PYTHONIOENCODING': 'utf-8'}
    return subprocess.run([sys.executable, os.path.abspath(__file__), '--prep'], input=json.dumps(jobs).encode(),
                          capture_output=True, env=env, timeout=120,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def prep(jobs):
    """把图处理成 NovelAI 要的样子,返回 base64 的 PNG;没有 Pillow 就先装进插件的数据文件夹(只装一次)。"""
    for j in jobs:
        if not os.path.isfile(j['path']):
            raise RuntimeError(say('图找不到:', 'Image not found: ', '找不到圖:') + j['path'])
    r = _run_prep(jobs)
    if r.returncode == NO_PILLOW:
        print('没有 Pillow,装进', LIB, file=sys.stderr)
        pip = subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input',
                              '--target', LIB, 'pillow'], stdin=subprocess.DEVNULL, capture_output=True, timeout=300,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if pip.returncode != 0:
            print(pip.stderr.decode('utf-8', 'replace')[-800:], file=sys.stderr)
            raise RuntimeError(say('用参考图要 Pillow,自动安装没成功;请在命令行运行 pip install pillow 后重启插件',
                                   'Reference images need Pillow and the automatic install failed; '
                                   'run "pip install pillow", then restart the plugin',
                                   '用參考圖要 Pillow,自動安裝沒成功;請在命令列執行 pip install pillow 後重啟外掛'))
        r = _run_prep(jobs)
    if r.returncode != 0:
        print(r.stderr.decode('utf-8', 'replace')[-800:], file=sys.stderr)
        raise RuntimeError(say('读不了这张图:', 'Cannot read this image: ', '讀不了這張圖:')
                           + ', '.join(os.path.basename(j['path']) for j in jobs))
    return json.loads(r.stdout)


def items_of(s, key):
    """列表设置里开着、选了图的那几项。"""
    return [x for x in s.get(key) or [] if isinstance(x, dict) and x.get('_on') is not False
            and str(x.get('image') or '').strip()]


# 精准参考(照 NovelAI 网页版的做法):
# - 参考内容:character、style、character&style,V5 另有 costume(服装)。V5 上「服装也照着」关掉时,
#   character&style 写成 character&style_anyoutfit;开着时 character 写成 character_mainoutfit。
# - V4.5 把参考图按比例缩放、补黑边成三种画布之一,强度 0–1,有贴合度。
# - V5 把参考图裁成比例最接近的一档(BUCKETS),强度 0–5,没有贴合度。
REF_TYPES = {'character', 'style', 'character&style', 'costume'}


def can_reference(model):
    """这个模型有没有精准参考(V4.5 和 V5 有)。"""
    return 'diffusion-5' in model or 'diffusion-4-5' in model


def can_vibe(model):
    """这个模型有没有氛图转移(V4、V4.5 有;V5 没有,用「风格」的精准参考)。"""
    return 'diffusion-4' in model


def ref_kind(r, model):
    """请求里写的参考内容;这个模型不支持这一种(V4.5 没有服装)返回 None。"""
    kind = str(r.get('type') or 'character')
    kind = kind if kind in REF_TYPES else 'character'
    if 'diffusion-5' not in model:
        return None if kind == 'costume' else kind
    same = str(r.get('same_outfit', True)).lower() != 'false'
    if kind == 'character':
        return 'character_mainoutfit' if same else 'character'
    if kind == 'character&style':
        return 'character&style' if same else 'character&style_anyoutfit'
    return kind


def refs_of(s, model):
    """这一张用得上的参考图,和这个模型用不了、跳过的张数。"""
    refs = items_of(s, 'refs')
    if not refs and str(setting(s, 'ref_image', '')).strip():
        # 旧版只有一张参考图时存的几项。
        refs = [{'image': s['ref_image'], 'type': s.get('ref_type'), 'same_outfit': s.get('ref_same_outfit', True),
                 'strength': s.get('ref_strength'), 'strength5': s.get('ref_strength'),
                 'fidelity': s.get('ref_fidelity')}]
    ok = [r for r in refs if can_reference(model) and ref_kind(r, model)]
    return ok, len(refs) - len(ok)


def reference(s, model):
    """精准参考写成请求里的字段;没有用得上的参考图时是空的。"""
    refs, _ = refs_of(s, model)
    if not refs:
        return {}
    v5 = 'diffusion-5' in model
    images = prep([{'path': str(r['image']).strip(), 'how': 'bucket' if v5 else 'pad'} for r in refs])
    strength = [number(r.get('strength5'), 1, 0, 5) if v5 else number(r.get('strength'), 1, 0, 1) for r in refs]
    fidelity = [1 if v5 else number(r.get('fidelity'), 1, 0, 1) for r in refs]
    return {
        'director_reference_images': images,
        'director_reference_descriptions': [{'caption': {'base_caption': ref_kind(r, model), 'char_captions': []},
                                             'legacy_uc': False} for r in refs],
        'director_reference_information_extracted': [1] * len(refs),
        'director_reference_strength_values': strength,
        'director_reference_secondary_strength_values': [round(1 - f, 3) for f in fidelity],
    }


# 氛图转移(V4 / V4.5):参考图先交给 /ai/encode-vibe 编码(每张 2 Anlas),编码存在插件的数据文件夹里,
# 同一张图、同一个模型、同一个「信息提取」只编一次;出图请求里放编码和强度。
VIBES = os.path.join(DATA, 'vibes')
VIBE_COST = 2


def vibe_key(v, model):
    path = str(v['image']).strip()
    info = number(v.get('info'), 0.7, 0, 1)
    try:
        st = os.stat(path)
        stamp = f'{st.st_size}:{st.st_mtime_ns}'
    except OSError:
        stamp = ''
    name = hashlib.sha256(f'{path}|{stamp}|{model}|{info}'.encode()).hexdigest()[:32]
    return os.path.join(VIBES, name + '.bin'), info


def vibes_of(s, model):
    """这一张用得上的氛图,和其中还没编码过的张数;V5 没有氛图转移,都是空的。
    NovelAI 不许氛图和精准参考同时用(400: cannot mix reference and director_reference),有精准参考时不用氛图。"""
    vibes = items_of(s, 'vibes') if can_vibe(model) and not refs_of(s, model)[0] else []
    return vibes, sum(1 for v in vibes if not os.path.isfile(vibe_key(v, model)[0]))


def vibe(s, model, token):
    """氛图转移写成请求里的字段。"""
    vibes, _ = vibes_of(s, model)
    if not vibes:
        return {}
    codes = []
    for v in vibes:
        cache, info = vibe_key(v, model)
        if not os.path.isfile(cache):
            image = prep([{'path': str(v['image']).strip(), 'how': 'fit'}])[0]
            data = post('/ai/encode-vibe', {'image': image, 'information_extracted': info, 'model': model}, token, 120)
            os.makedirs(VIBES, exist_ok=True)
            with open(cache, 'wb') as f:
                f.write(data)
        with open(cache, 'rb') as f:
            codes.append(base64.b64encode(f.read()).decode())
    return {'reference_image_multiple': codes,
            'reference_strength_multiple': [number(v.get('strength'), 0.6, 0, 1) for v in vibes]}


def img2img(s, w, h, seed):
    """图生图:选了底图时,请求改成 img2img,底图裁成出图的尺寸。没选是 None。"""
    path = str(setting(s, 'i2i_image', '')).strip()
    if not path:
        return None
    return {'image': prep([{'path': path, 'how': 'cover', 'width': w, 'height': h}])[0],
            'strength': i2i_strength(s),
            'noise': number(setting(s, 'i2i_noise', 0), 0, 0, 0.99),
            'extra_noise_seed': max(seed - 1, 0),
            'color_correct': False}


def i2i_strength(s):
    return number(setting(s, 'i2i_strength', 0.7), 0.7, 0.01, 0.99)


def characters(prompt, width, height, s, draft, limit):
    """整体提示词和角色提示词:侧栏里手动加的在前,再是从布局或成稿里拆出来的。"""
    base, auto = clean(prompt), []
    layout = split_layout(prompt, width, height)
    if layout:
        base, auto = layout
    elif draft and on(s, 'auto_characters'):
        split = split_draft(draft)
        if split:
            base, auto = split
    if layout and not on(s, 'auto_characters'):
        base, auto = join(base, *[c['prompt'] for c in auto]), []
    manual = []
    for c in s.get('characters') or []:
        # 卡片标题行的开关关掉的不用(值里写着 "_on": false)。
        if isinstance(c, dict) and c.get('_on') is not False and clean(c.get('prompt')):
            manual.append({'prompt': c.get('prompt'), 'negative': c.get('negative') or '',
                           'center': cell(c.get('position'))})
    chars = [{**c, 'prompt': clean(c['prompt'])} for c in manual + auto]
    if len(chars) > limit:
        print(f'角色超过 {limit} 个,只用前 {limit} 个', file=sys.stderr)
    return clean(base), chars[:limit]


def setting(s, key, default=''):
    v = s.get(key)
    return default if v is None or v == '' else v


def payload(prompt, width, height, s, draft=None, token=''):
    """出图请求,字段照 NovelAI 网页版现在发的写(对照 Aaalice233/Aaalice_NAI_Launcher 的请求)。
    [token] 只在要给氛图编码时用到。"""
    model = str(setting(s, 'model', 'V4.5 Full'))
    model = MODELS.get(model, model)
    v5 = 'diffusion-5' in model
    w, h = size_of(width, height, s)
    seed = int(number(setting(s, 'seed', 0), 0, 0, 4294967295)) or random.randint(1, 2 ** 32 - 1)
    preset = str(setting(s, 'uc_preset', 'light'))
    preset = UC_NAMES.get(preset, preset)
    preset = preset if preset in UC_ID else 'light'
    quality = on(s, 'quality')
    text, chars = characters(prompt, width, height, s, draft, 32 if v5 else 6)
    # 固定前后缀:每次出图都接上(画风、画师串这类)。
    text = join(clean(setting(s, 'prefix', '')), text, clean(setting(s, 'suffix', '')))
    if quality:
        text = join(text, per_model(QUALITY, model))
    negative = join(str(setting(s, 'uc', '')), per_model(UC_TAGS, model).get(preset, ''))
    coords = any(c.get('center') for c in chars)
    # 每个角色都要有一个位置:没指定的放画面正中(use_coords 关着时 NovelAI 不看它,但不能空着)。
    centers = [c.get('center') or {'x': 0.5, 'y': 0.5} for c in chars]
    sampler = str(setting(s, 'sampler', 'k_euler_ancestral'))
    sampler = SAMPLERS.get(sampler, sampler)

    def captions(key):
        return [{'char_caption': c.get(key) or '', 'centers': [at]} for c, at in zip(chars, centers)]

    params = {
        'params_version': 4,
        'width': w,
        'height': h,
        'scale': number(setting(s, 'scale', 5), 5, 0, 10),
        'sampler': sampler,
        'steps': int(number(setting(s, 'steps', 23), 23, 1, 50)),
        'seed': seed,
        'n_samples': 1,
        'ucPresetId': UC_ID[preset],
        'qualityPresetId': 'standard' if quality else 'none',
        'autoSmea': False,
        'dynamic_thresholding': False,
        'controlnet_strength': 1,
        'legacy': False,
        'add_original_image': True,
        'cfg_rescale': number(setting(s, 'cfg_rescale', 0), 0, 0, 1),
        'noise_schedule': 'karras',
        'legacy_v3_extend': False,
        'skip_cfg_above_sigma': None,
        'use_coords': coords,
        'normalize_reference_strength_multiple': True,
        'inpaintImg2ImgStrength': 1,
        'v4_prompt': {'caption': {'base_caption': text, 'char_captions': captions('prompt')},
                      'use_coords': coords, 'use_order': True},
        'v4_negative_prompt': {'caption': {'base_caption': negative, 'char_captions': captions('negative')},
                               'legacy_uc': False},
        'legacy_uc': False,
        'characterPrompts': [{'prompt': c['prompt'], 'uc': c.get('negative') or '', 'center': at, 'enabled': True}
                             for c, at in zip(chars, centers)],
        'tag_hint_qt': 1 if quality else 0,
        'tag_hint_uc_preset': UC_HINT[preset],
    }
    params.update(reference(s, model))
    params.update(vibe(s, model, token))
    base = img2img(s, w, h, seed)
    if base:
        params.update(base)
    params['negative_prompt' if negative else 'uc'] = negative
    if sampler == 'k_euler_ancestral':
        params['deliberate_euler_ancestral_bug'] = False
        params['prefer_brownian'] = True
    params['image_format'] = 'png'
    return {'input': text, 'model': model, 'action': 'img2img' if base else 'generate', 'parameters': params}


def why(code, body):
    """NovelAI 的错误换成人话:是什么事、该怎么办;后面带上它的原文(截短)。"""
    try:
        message = json.loads(body).get('message') or body
    except (ValueError, AttributeError):
        message = body
    message = ' '.join(str(message).split())[:160]
    tail = f'({code}: {message})' if message else f'({code})'
    known = {
        400: say('NovelAI 不接受这份设置,检查尺寸、步数和参考图', 'NovelAI rejected these settings; check size, steps and reference images',
                 'NovelAI 不接受這份設定,檢查尺寸、步數和參考圖'),
        401: say('NovelAI 不认这个令牌:在「设置 → 实验性功能 → 插件」重新填 Persistent API Token',
                 'NovelAI rejected the token: enter the Persistent API Token again under Settings → Experimental → Plugins',
                 'NovelAI 不認這個令牌:在「設定 → 實驗性功能 → 外掛」重新填 Persistent API Token'),
        402: say('Anlas 不够,或这个功能要订阅', 'Not enough Anlas, or this needs a subscription', 'Anlas 不夠,或這個功能要訂閱'),
        409: say('NovelAI 说这个账号有冲突,稍后再试', 'NovelAI reports an account conflict; try again shortly',
                 'NovelAI 說這個帳號有衝突,稍後再試'),
        429: say('这个账号正在别处出图(NovelAI 同时只能出一张),等它出完再试',
                 'This account is generating elsewhere (NovelAI allows one image at a time); try again when it finishes',
                 '這個帳號正在別處出圖(NovelAI 同時只能出一張),等它出完再試'),
        500: say('NovelAI 出错了:多半是请求里有它不认的内容(换个模型或关掉参考图试试),也可能是它暂时有问题',
                 'NovelAI failed: usually something in the request it does not accept (try another model or turn '
                 'reference images off), or a temporary problem on its side',
                 'NovelAI 出錯了:多半是請求裡有它不認的內容(換個模型或關掉參考圖試試),也可能是它暫時有問題'),
    }
    busy = say('NovelAI 现在忙不过来,过一会儿再试', 'NovelAI is overloaded right now; try again in a moment',
               'NovelAI 現在忙不過來,過一會兒再試')
    return (known.get(code) or (busy if code in (502, 503, 504) else 'NovelAI')) + ' ' + tail


RETRY_WAIT = float(os.environ.get('NAI_RETRY_WAIT', '5'))


def post(path, body, token, timeout):
    """POST 给 NovelAI,返回回来的原始内容。429(这个账号正在出另一张)和 502–504 等一下再试,最多再试两次。"""
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method='POST', headers={
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'application/json',
        'User-Agent': 'Penna-NovelAI/1.0',
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            text = e.read().decode('utf-8', 'replace')
            if e.code in (429, 502, 503, 504) and attempt < 2:
                print(f'NovelAI {e.code},{RETRY_WAIT} 秒后再试', file=sys.stderr)
                time.sleep(RETRY_WAIT)
                continue
            raise RuntimeError(why(e.code, text)) from None
        except (socket.timeout, TimeoutError):
            raise RuntimeError(say('NovelAI 太久没回应,这张没出成', 'NovelAI took too long to answer; no image was made',
                                   'NovelAI 太久沒回應,這張沒出成')) from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise RuntimeError(say('NovelAI 太久没回应,这张没出成',
                                       'NovelAI took too long to answer; no image was made',
                                       'NovelAI 太久沒回應,這張沒出成')) from None
            raise RuntimeError(say('连不上 NovelAI,检查网络或代理:', 'Cannot reach NovelAI; check the network or proxy: ',
                                   '連不上 NovelAI,檢查網路或代理:') + str(e.reason)) from None


# ---------------------------------------------------------------- Anlas

# 一张图的价钱照 NovelAI 网页的算法(公式参考 LlmKira/novelai-python 的 _cost.py,Apache-2.0):
# V4 / V4.5 / V5 是 ⌈2.951823e-6 × 像素 + 5.753298e-7 × 像素 × 步数⌉,V5 再乘 1.5,最少 2;
# 一张超过 140 NovelAI 不接。Opus 会员像素 ≤ 1024×1024、步数 ≤ 28 时这张不要钱
# (V5 还要看用量条:到了负数就不免费)。精准参考每张参考图另加 5,免费的那张也加;
# 氛图头一次用要编码,每张 2;图生图按重绘幅度打折(乘上它,最少 2)。
OPUS_FREE_PIXELS = 1024 * 1024
OPUS_FREE_STEPS = 28
ANLAS_MAX = 140
TIERS = {0: 'Paper', 1: 'Tablet', 2: 'Scroll', 3: 'Opus'}


def cost(model, w, h, steps, refs, opus, v5_blocked, strength=1, encodes=0):
    """一张图要多少 Anlas;超过 NovelAI 的上限返回 None。[strength] 是图生图的重绘幅度,[encodes] 是要编码的氛图张数。"""
    v5 = 'diffusion-5' in model
    px = w * h
    base = math.ceil(2.951823174884865e-6 * px + 5.753298233447344e-7 * px * steps)
    each = max(math.ceil(base * (1.5 if v5 else 1) * strength), 2)
    if each > ANLAS_MAX:
        return None
    free = opus and px <= OPUS_FREE_PIXELS and steps <= OPUS_FREE_STEPS and not (v5 and v5_blocked)
    return (0 if free else each) + 5 * refs + VIBE_COST * encodes


def subscription(token):
    req = urllib.request.Request(BASE + '/user/subscription', headers={
        'Authorization': 'Bearer ' + token, 'User-Agent': 'Penna-NovelAI/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(why(e.code, e.read().decode('utf-8', 'replace'))) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
        raise RuntimeError(say('连不上 NovelAI,检查网络或代理:', 'Cannot reach NovelAI; check the network or proxy: ',
                               '連不上 NovelAI,檢查網路或代理:') + str(getattr(e, 'reason', e))) from None


def hook_backend_status(settings=None, **_):
    """Penna 右侧栏 NovelAI 面板顶上的一行:Anlas 余额、会员等级、按眼前的设置这张预计花多少。"""
    s = settings or {}
    token = str(setting(s, 'token', os.environ.get('PENNA_SETTING_TOKEN', ''))).strip()
    if not token:
        return {'text': say('先在设置页 NovelAI 卡片里填令牌', 'Enter the token in the NovelAI card in Settings first',
                            '先在設定頁 NovelAI 卡片裡填令牌'),
                'warn': True}
    sub = subscription(token)
    left = sub.get('trainingStepsLeft') or {}
    anlas = int(left.get('fixedTrainingStepsLeft') or 0) + int(left.get('purchasedTrainingSteps') or 0)
    tier = int(sub.get('tier') or 0)
    opus = tier >= 3 and bool(sub.get('active'))
    usage = sub.get('usage') if isinstance(sub.get('usage'), dict) else None
    model = str(setting(s, 'model', 'V4.5 Full'))
    model = MODELS.get(model, model)
    w, h = size_of(None, None, s)
    steps = int(number(setting(s, 'steps', 23), 23, 1, 50))
    v5 = 'diffusion-5' in model
    refs, skipped = refs_of(s, model)
    _, encodes = vibes_of(s, model)
    i2i = bool(str(setting(s, 'i2i_image', '')).strip())
    price = cost(model, w, h, steps, len(refs), opus, bool(usage and usage.get('isNegative')),
                 i2i_strength(s) if i2i else 1, encodes)
    # 一项一颗小标签(items);text 是同样的内容连成一句,给还不认 items 的 Penna。
    # tone:good 是绿的(这张免费),warn 是红的(不够、不接、不支持)。
    items = [(f'Anlas {anlas:,}', ''),
             (TIERS.get(tier, '?') if sub.get('active') else say('未订阅', 'No plan', '未訂閱'), '')]
    if price is None:
        items.append((say('这张超过 140 Anlas,NovelAI 不接', 'Over 140 Anlas; NovelAI refuses it',
                          '這張超過 140 Anlas,NovelAI 不接'), 'warn'))
    elif price == 0:
        items.append((say('这张免费', 'This image is free', '這張免費'), 'good'))
    else:
        items.append((say(f'这张约 {price} Anlas', f'About {price} Anlas per image', f'這張約 {price} Anlas'),
                      'warn' if price > anlas else ''))
    if usage and v5:
        # usage.percent 是 Opus 的 V5 免费额度还剩百分之几(随时间回充);透支了(isNegative)这张照价扣 Anlas。
        left = max(0, round(number(usage.get('percent'), 0, -1000, 1000)))
        items.append((say('V5 免费额度用完了', 'V5 free quota used up', 'V5 免費額度用完了'), 'warn')
                     if usage.get('isNegative')
                     else (say(f'V5 免费额度剩 {left}%', f'V5 free quota {left}% left', f'V5 免費額度剩 {left}%'), ''))
    if i2i:
        items.append((say('图生图', 'Image to image', '圖生圖'), ''))
    if refs and can_vibe(model) and items_of(s, 'vibes'):
        items.append((say('氛图和精准参考不能同时用,这张只用精准参考', 'Vibe and precise reference cannot be combined; '
                          'only precise reference is used', '氛圖和精準參考不能同時用,這張只用精準參考'), 'warn'))
    if skipped:
        items.append((say(f'{skipped} 张参考图这个模型用不了', f'{skipped} reference image(s) not usable on this model',
                          f'{skipped} 張參考圖這個模型用不了'), 'warn'))
    return {'text': ' · '.join(t for t, _ in items), 'warn': price is None or price > anlas,
            'items': [{'text': t, 'tone': tone} for t, tone in items]}


def hook_generate(prompt='', width=None, height=None, settings=None, draft=None, **_):
    s = settings or {}
    token = str(setting(s, 'token', os.environ.get('PENNA_SETTING_TOKEN', ''))).strip()
    if not token:
        raise RuntimeError(say('在「设置 → 实验性功能 → 插件」的 NovelAI 卡片里填 Persistent API Token',
                               'Enter the Persistent API Token in the NovelAI card under Settings → Experimental → Plugins',
                               '在「設定 → 實驗性功能 → 外掛」的 NovelAI 卡片裡填 Persistent API Token'))
    body = payload(prompt, width, height, s, draft, token)
    with _one:
        data = post('/ai/generate-image', body, token, 240)
    # 回来的是一个 zip,里面是 image_0.png。
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = [n for n in z.namelist() if n.lower().endswith(('.png', '.webp', '.jpg'))]
            images = [z.read(n) for n in names]
    except zipfile.BadZipFile:
        raise RuntimeError(say('NovelAI 返回的不是图片', 'NovelAI did not return an image', 'NovelAI 傳回的不是圖片')) from None
    os.makedirs(OUT, exist_ok=True)
    paths = []
    for i, img in enumerate(images):
        # 文件名带种子:想照着某一张只改一项参数再比较时,把它填进「种子」。
        path = os.path.join(OUT, f'novelai-{time.strftime("%Y%m%d-%H%M%S")}-s{body["parameters"]["seed"]}-{i}.png')
        with open(path, 'wb') as f:
            f.write(img)
        paths.append(path)
    return {'images': paths}


TOOLS = {
    'hook_backend_status': (hook_backend_status, '侧栏面板顶上的余额和预计花费(Penna 调用,Agent 看不到)。', {
        'settings': {'type': 'object'},
    }),
    'hook_generate': (hook_generate, '替 Penna 出图(Penna 调用,Agent 看不到)。', {
        'prompt': {'type': 'string'}, 'width': {'type': 'integer'}, 'height': {'type': 'integer'},
        'settings': {'type': 'object'}, 'draft': {'type': 'string'},
    }),
}


# ---------------------------------------------------------------- MCP(stdio,一行一条 JSON-RPC)

_out = threading.Lock()


def send(msg):
    with _out:
        _mcp_out.write(json.dumps(msg, ensure_ascii=False) + '\n')
        _mcp_out.flush()


def call(mid, params):
    try:
        fn = TOOLS[params.get('name')][0]
        text, failed = json.dumps(fn(**(params.get('arguments') or {})), ensure_ascii=False), False
    except Exception as e:
        if not isinstance(e, RuntimeError):
            traceback.print_exc()
        text, failed = str(e)[:300] or type(e).__name__, True
    send({'jsonrpc': '2.0', 'id': mid,
          'result': {'content': [{'type': 'text', 'text': text}], 'isError': failed}})


def handle(msg):
    method, mid = msg.get('method'), msg.get('id')
    if mid is None:
        return                                      # 通知(initialized、cancelled)不用回
    if method == 'tools/call':
        threading.Thread(target=call, args=(mid, msg.get('params') or {}), daemon=True).start()
        return
    if method == 'initialize':
        result = {'protocolVersion': (msg.get('params') or {}).get('protocolVersion', '2025-06-18'),
                  'capabilities': {'tools': {}}, 'serverInfo': {'name': 'novelai', 'version': '1.0.0'}}
    elif method == 'tools/list':
        result = {'tools': [{'name': n, 'description': d, 'inputSchema': {'type': 'object', 'properties': props}}
                            for n, (_, d, props) in TOOLS.items()]}
    elif method == 'ping':
        result = {}
    else:
        send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': f'unknown method {method}'}})
        return
    send({'jsonrpc': '2.0', 'id': mid, 'result': result})


def main():
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            handle(json.loads(line))
        except Exception:
            traceback.print_exc()


if __name__ == '__main__':
    if sys.argv[1:] == ['--prep']:
        sys.stdout = _mcp_out
        _prep_main()
    else:
        main()
