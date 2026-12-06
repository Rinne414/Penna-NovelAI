# 自检:起一个假的 NovelAI 服务器,像 Penna 一样经 stdio 调 main.py 的 hook_generate。
# 不联网、不用真令牌。运行:python server/check.py,最后打印 ok。
import base64
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import zipfile

# 1×1 的 PNG。
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
seen = []
encoded = []


SUB = {'tier': 3, 'active': True, 'trainingStepsLeft': {'fixedTrainingStepsLeft': 10000, 'purchasedTrainingSteps': 500},
       'usage': {'percent': 42, 'isNegative': False}}


class FakeNai(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.headers.get('Authorization') == 'Bearer pst-good'
        self.send_response(200 if ok else 401)
        self.end_headers()
        self.wfile.write(json.dumps(SUB if ok else {'message': 'Unauthorized'}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path == '/ai/encode-vibe':
            encoded.append(body)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'VIBE' + str(body['information_extracted']).encode())
            return
        seen.append(body)
        # 提示词是 busy 的头两次回 429(这个账号正在出另一张),是 broken 的回 500。
        if body.get('input') == 'busy' and sum(1 for b in seen if b.get('input') == 'busy') < 3:
            self.send_response(429)
            self.end_headers()
            self.wfile.write(b'{"statusCode":429,"message":"Concurrent generation is locked"}')
            return
        if body.get('input') == 'broken':
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"statusCode":500,"message":"Internal Server Error"}')
            return
        if self.headers.get('Authorization') != 'Bearer pst-good':
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"message":"Unauthorized"}')
            return
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('image_0.png', PNG)
        self.send_response(200)
        self.send_header('Content-Type', 'application/x-zip-compressed')
        self.end_headers()
        self.wfile.write(buf.getvalue())

    def log_message(self, *_):
        pass


server = http.server.HTTPServer(('127.0.0.1', 0), FakeNai)
threading.Thread(target=server.serve_forever, daemon=True).start()
data = tempfile.mkdtemp()
here = os.path.dirname(os.path.abspath(__file__))
proc = subprocess.Popen(
    [sys.executable, os.path.join(here, 'main.py')],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    env={**os.environ, 'NAI_BASE_URL': f'http://127.0.0.1:{server.server_port}', 'PENNA_DATA_DIR': data,
         'PENNA_LANG': 'zh', 'PYTHONIOENCODING': 'utf-8', 'NAI_RETRY_WAIT': '0'})


def rpc(mid, method, params=None):
    proc.stdin.write((json.dumps({'jsonrpc': '2.0', 'id': mid, 'method': method, 'params': params or {}}) + '\n').encode())
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())['result']


def generate(mid, **args):
    r = rpc(mid, 'tools/call', {'name': 'hook_generate', 'arguments': args})
    return r['isError'], r['content'][0]['text']


try:
    rpc(1, 'initialize')
    assert sorted(t['name'] for t in rpc(2, 'tools/list')['tools']) == ['hook_backend_status', 'hook_generate']

    def status(mid, **s):
        r = rpc(mid, 'tools/call', {'name': 'hook_backend_status', 'arguments': {'settings': {'token': 'pst-good', **s}}})
        return json.loads(r['content'][0]['text'])

    # Anlas:Opus 出 832×1216、23 步不要钱;超过 28 步要钱(832×1216、29 步 = 20);
    # V5 乘 1.5;用量条到负数后 V5 也要钱;精准参考加 5。
    got = status(20)
    assert (got['text'], got['warn']) == ('Anlas 10,500 · Opus · 这张免费', False), got
    assert got['items'] == [{'text': 'Anlas 10,500', 'tone': ''}, {'text': 'Opus', 'tone': ''},
                            {'text': '这张免费', 'tone': 'good'}], got
    assert status(21, steps=29)['text'].endswith('这张约 20 Anlas'), status(21, steps=29)
    assert status(22, model='V5 Full')['text'] == 'Anlas 10,500 · Opus · 这张免费 · V5 免费额度剩 42%'
    SUB['usage']['isNegative'] = True
    assert '这张约 26 Anlas' in status(23, model='V5 Full')['text']
    SUB['tier'] = 1
    assert status(24)['text'] == 'Anlas 10,500 · Tablet · 这张约 17 Anlas'
    assert status(25, ref_image='x.png')['text'].endswith('这张约 22 Anlas')
    # V5 也有精准参考:额度用完后 26 + 参考图 5;V4.5 没有服装参考、V4 没有精准参考,不算那 5 点并说明。
    assert status(28, ref_image='x.png', model='V5 Full')['text'].endswith('这张约 31 Anlas · V5 免费额度用完了')
    assert status(29, ref_image='x.png', ref_type='costume')['text'].endswith('这张约 17 Anlas · 1 张参考图这个模型用不了')
    assert status(30, ref_image='x.png', model='V4 Full')['text'].endswith('这张约 17 Anlas · 1 张参考图这个模型用不了')
    # 几张参考图各算 5(关掉的不算);没编码过的氛图每张 2;图生图按重绘幅度打折(17 × 0.5 → 9)。
    two = [{'image': 'a.png'}, {'image': 'b.png', 'type': 'style'}, {'image': 'c.png', '_on': False}]
    assert status(34, refs=two)['text'].endswith('这张约 27 Anlas')
    assert status(35, vibes=[{'image': 'a.png'}, {'image': 'b.png'}])['text'].endswith('这张约 21 Anlas')
    assert status(36, vibes=[{'image': 'a.png'}], model='V5 Full')['text'].endswith('这张约 26 Anlas · V5 免费额度用完了')
    assert status(37, i2i_image='a.png', i2i_strength=0.5)['text'].endswith('这张约 9 Anlas · 图生图')
    SUB['trainingStepsLeft'] = {'fixedTrainingStepsLeft': 3, 'purchasedTrainingSteps': 0}
    assert status(26)['warn'] is True
    r = rpc(27, 'tools/call', {'name': 'hook_backend_status', 'arguments': {'settings': {'token': 'pst-bad'}}})
    assert r['isError'] and '令牌' in r['content'][0]['text']

    failed, text = generate(3, prompt='1girl', settings={'token': 'pst-good', 'model': 'nai-diffusion-4-5-full',
                                                          'size': '1216x832', 'steps': 28, 'uc_preset': 'strong'})
    assert not failed, text
    path = json.loads(text)['images'][0]
    assert open(path, 'rb').read() == PNG and path.startswith(data)
    params = seen[-1]['parameters']
    assert seen[-1]['model'] == 'nai-diffusion-4-5-full' and seen[-1]['action'] == 'generate'
    assert (params['width'], params['height'], params['steps'], params['ucPresetId']) == (1216, 832, 28, 'heavy')
    # 质量词和负面预设每个模型一套:V4.5 Full 的质量词带 location。
    assert params['v4_prompt']['caption']['base_caption'] == '1girl, location, very aesthetic, masterpiece, no text'
    negative = params['v4_negative_prompt']
    assert 'dithering' in negative['caption']['base_caption'] and params['negative_prompt'] == negative['caption']['base_caption']
    # 字段照网页版:负面那一块只带 legacy_uc;Euler Ancestral 不带那个旧 bug。
    assert negative['legacy_uc'] is False and 'use_coords' not in negative and 'use_order' not in negative
    assert params['params_version'] == 4 and params['noise_schedule'] == 'karras'
    assert params['deliberate_euler_ancestral_bug'] is False and params['prefer_brownian'] is True
    assert (params['qualityPresetId'], params['tag_hint_qt'], params['tag_hint_uc_preset']) == ('standard', 1, 2)
    assert 'ucPreset' not in params and 'qualityToggle' not in params and params['characterPrompts'] == []

    # V4 Full 的轻量负面预设和 V4.5 不是同一套;别的采样器不带 Euler Ancestral 那两项;负面空着发 uc。
    generate(12, prompt='1girl', settings={'token': 'pst-good', 'model': 'V4 Full', 'sampler': 'Euler',
                                           'uc_preset': 'none', 'quality': False})
    params = seen[-1]['parameters']
    assert params['uc'] == '' and 'negative_prompt' not in params and 'prefer_brownian' not in params
    assert (params['qualityPresetId'], params['tag_hint_qt'], params['tag_hint_uc_preset']) == ('none', 0, 0)
    generate(13, prompt='1girl', settings={'token': 'pst-good', 'model': 'V4 Full', 'uc_preset': 'Light',
                                           'sampler': 'DPM++ 2M'})
    params = seen[-1]['parameters']
    assert params['negative_prompt'] == 'blurry, lowres, error, worst quality, bad quality, jpeg artifacts, very displeasing'
    assert params['sampler'] == 'k_dpmpp_2m' and params['ucPresetId'] == 'light'
    assert params['v4_prompt']['caption']['base_caption'] == '1girl, no text, best quality, very aesthetic, absurdres'

    # 面板上的模型名换成接口名;固定前后缀接在两头、质量词之前。
    generate(11, prompt='1girl', settings={'token': 'pst-good', 'model': 'V5 Curated', 'prefix': 'artist:abc',
                                           'suffix': 'flat color'})
    assert seen[-1]['model'] == 'nai-diffusion-5-curated'
    assert seen[-1]['parameters']['negative_prompt'].endswith('jpeg artifacts, 0::ai-generated::')
    assert seen[-1]['parameters']['v4_prompt']['caption']['base_caption'] ==         'artist:abc, 1girl, flat color, very aesthetic, masterpiece, no text'

    # Penna 给的尺寸(区域控制按画板)取 64 的倍数;LoRA 写法去掉;V5 带 karras。
    generate(4, prompt='a cat <lora:x:0.8>', width=900, height=1300,
             settings={'token': 'pst-good', 'model': 'nai-diffusion-5-full', 'quality': False})
    params = seen[-1]['parameters']
    assert (params['width'], params['height']) == (896, 1280)
    assert params['v4_prompt']['caption']['base_caption'] == 'a cat'
    assert params['params_version'] == 4 and params['noise_schedule'] == 'karras'

    # 侧栏手动加的角色:位置格子换成点;成稿里【角色·…】的段拆成角色提示词,手动的排在前面。
    generate(7, prompt='ignored', draft='【画面】classroom, sunset\n【角色·Alice】1girl, blonde\n〔译〕x\n【角色·Bob】1boy',
             settings={'token': 'pst-good', 'quality': False,
                       'characters': [{'_id': '1', 'prompt': 'cat girl', 'negative': 'tail', 'position': 'A5'},
                                      {'_id': '2', '_on': False, 'prompt': 'switched off'}]})
    v4 = seen[-1]['parameters']['v4_prompt']
    assert v4['caption']['base_caption'] == 'classroom, sunset', v4
    assert [c['char_caption'] for c in v4['caption']['char_captions']] == ['cat girl', '1girl, blonde', '1boy']
    assert v4['caption']['char_captions'][0]['centers'] == [{'x': 0.1, 'y': 0.9}] and v4['use_coords']
    neg = seen[-1]['parameters']['v4_negative_prompt']['caption']['char_captions']
    assert [c['char_caption'] for c in neg] == ['tail', '', '']
    # 没指定位置的角色也带一个位置(画面正中);空着 NovelAI 不接。
    mid = [{'x': 0.5, 'y': 0.5}]
    assert [c['centers'] for c in v4['caption']['char_captions'][1:]] == [mid, mid]
    assert [c['centers'] for c in neg] == [[{'x': 0.1, 'y': 0.9}], mid, mid]
    assert seen[-1]['parameters']['characterPrompts'][0] == {
        'prompt': 'cat girl', 'uc': 'tail', 'center': {'x': 0.1, 'y': 0.9}, 'enabled': True}
    assert seen[-1]['parameters']['use_coords'] is True

    # 全是自动拆出来的角色(没人指定位置):use_coords 关着,位置照样有。
    generate(14, prompt='ignored', draft='【画面】classroom\n【角色·Alice】1girl', settings={'token': 'pst-good', 'model': 'V5 Full'})
    v4 = seen[-1]['parameters']['v4_prompt']
    assert v4['use_coords'] is False and v4['caption']['char_captions'][0]['centers'] == mid

    # 区域控制的布局 JSON:人物框是角色、框中心是位置;关掉自动拆时人物描述并进整体,不发 JSON。
    layout = json.dumps({'summary': {'caption': 'a park'}, 'items': [
        {'label': 'character', 'caption': 'girl on the left', 'bbox': [-300, -400, 300, -200]},
        {'label': 'object', 'caption': 'a bench', 'bbox': [0, 0, 10, 10]}]})
    generate(8, prompt=layout, width=1024, height=1024, settings={'token': 'pst-good', 'quality': False})
    v4 = seen[-1]['parameters']['v4_prompt']
    assert v4['caption']['base_caption'] == 'a park, a bench'
    assert v4['caption']['char_captions'] == [{'char_caption': 'girl on the left', 'centers': [{'x': 0.207, 'y': 0.5}]}]
    generate(9, prompt=layout, width=1024, height=1024,
             settings={'token': 'pst-good', 'quality': False, 'auto_characters': False})
    v4 = seen[-1]['parameters']['v4_prompt']
    assert v4['caption']['base_caption'] == 'a park, a bench, girl on the left' and not v4['caption']['char_captions']

    # 精准参考:竖图补边成 1024×1536;贴合度 0.8 → 次强度 0.2。
    try:
        from PIL import Image
        ref = os.path.join(data, 'ref.png')
        Image.new('RGB', (300, 600), (255, 0, 0)).save(ref)
        generate(10, prompt='x', settings={'token': 'pst-good', 'ref_image': ref, 'ref_type': 'character&style',
                                           'ref_fidelity': 0.8})
        params = seen[-1]['parameters']
        board = Image.open(io.BytesIO(base64.b64decode(params['director_reference_images'][0])))
        assert board.size == (1024, 1536)
        assert params['director_reference_descriptions'][0]['caption']['base_caption'] == 'character&style'
        assert params['director_reference_secondary_strength_values'] == [0.2]
        assert params['director_reference_descriptions'][0] == {
            'caption': {'base_caption': 'character&style', 'char_captions': []}, 'legacy_uc': False}

        # V5:参考图裁成比例最接近的一档(300×600 → 704×1408),强度到 5,没有贴合度;
        # 「服装也照着」开着时角色写成 character_mainoutfit,关掉时角色+风格写成 …_anyoutfit;服装是 costume。
        def v5(mid, **more):
            generate(mid, prompt='x', settings={'token': 'pst-good', 'model': 'V5 Full', 'ref_image': ref, **more})
            p = seen[-1]['parameters']
            return p, p['director_reference_descriptions'][0]['caption']['base_caption']

        params, kind = v5(15, ref_strength=3, ref_fidelity=0.2)
        assert Image.open(io.BytesIO(base64.b64decode(params['director_reference_images'][0]))).size == (704, 1408)
        assert kind == 'character_mainoutfit' and params['director_reference_strength_values'] == [3]
        assert params['director_reference_secondary_strength_values'] == [0]
        assert v5(16, ref_same_outfit=False)[1] == 'character'
        assert v5(17, ref_type='character&style')[1] == 'character&style'
        assert v5(18, ref_type='character&style', ref_same_outfit=False)[1] == 'character&style_anyoutfit'
        assert v5(19, ref_type='style')[1] == 'style' and v5(31, ref_type='costume')[1] == 'costume'
        # V4.5 强度最多 1,没有服装参考(不带参考图照常出);V4 没有精准参考。
        generate(32, prompt='x', settings={'token': 'pst-good', 'ref_image': ref, 'ref_strength': 3})
        assert seen[-1]['parameters']['director_reference_strength_values'] == [1]
        for more in ({'ref_type': 'costume'}, {'model': 'V4 Full'}):
            generate(33, prompt='x', settings={'token': 'pst-good', 'ref_image': ref, **more})
            assert not [k for k in seen[-1]['parameters'] if k.startswith('director_')]

        # 几张参考图:开着的按顺序各一项,各有各的参考内容和强度;V5 用 strength5,V4.5 用 strength。
        refs = [{'image': ref, 'type': 'character', 'strength5': 2, 'strength': 0.4},
                {'image': ref, 'type': 'costume', 'strength5': 0.5, 'strength': 0.9, '_on': False},
                {'image': ref, 'type': 'style', 'same_outfit': False, 'fidelity': 0.5}]
        generate(40, prompt='x', settings={'token': 'pst-good', 'model': 'V5 Full', 'refs': refs})
        params = seen[-1]['parameters']
        assert [d['caption']['base_caption'] for d in params['director_reference_descriptions']] == \
            ['character_mainoutfit', 'style']
        assert params['director_reference_strength_values'] == [2, 1] and len(params['director_reference_images']) == 2
        generate(41, prompt='x', settings={'token': 'pst-good', 'refs': refs})
        params = seen[-1]['parameters']
        assert params['director_reference_strength_values'] == [0.4, 1]
        assert params['director_reference_secondary_strength_values'] == [0, 0.5]

        # 氛图转移(V4.5):头一次先编码,编码记下来,同一张图第二次不再编;V5 没有,不带。
        vibes = [{'image': ref, 'strength': 0.4, 'info': 0.8}]
        generate(42, prompt='x', settings={'token': 'pst-good', 'vibes': vibes})
        params = seen[-1]['parameters']
        assert len(encoded) == 1 and encoded[0]['model'] == 'nai-diffusion-4-5-full'
        assert encoded[0]['information_extracted'] == 0.8
        assert params['reference_image_multiple'] == [base64.b64encode(b'VIBE0.8').decode()]
        assert params['reference_strength_multiple'] == [0.4]
        generate(43, prompt='x', settings={'token': 'pst-good', 'vibes': vibes})
        assert len(encoded) == 1
        assert status(44, vibes=vibes)['text'].endswith('这张约 17 Anlas')      # 编过了,不再算那 2 点
        generate(45, prompt='x', settings={'token': 'pst-good', 'model': 'V5 Full', 'vibes': vibes})
        assert 'reference_image_multiple' not in seen[-1]['parameters']
        # NovelAI 不许氛图和精准参考同时用:有精准参考时只用它,状态里说明。
        generate(48, prompt='x', settings={'token': 'pst-good', 'vibes': vibes, 'refs': refs})
        params = seen[-1]['parameters']
        assert 'reference_image_multiple' not in params and len(params['director_reference_images']) == 2
        assert status(49, vibes=vibes, refs=refs)['text'].endswith('氛图和精准参考不能同时用,这张只用精准参考')

        # 图生图:底图裁成出图的尺寸,请求是 img2img,加噪种子是种子减一。
        failed, text = generate(46, prompt='x', settings={'token': 'pst-good', 'size': '640x640', 'seed': 77,
                                                           'i2i_image': ref, 'i2i_strength': 0.5, 'i2i_noise': 0.1})
        assert not failed, text
        params = seen[-1]['parameters']
        assert seen[-1]['action'] == 'img2img'
        assert Image.open(io.BytesIO(base64.b64decode(params['image']))).size == (640, 640)
        assert (params['strength'], params['noise'], params['extra_noise_seed']) == (0.5, 0.1, 76)
        failed, text = generate(47, prompt='x', settings={'token': 'pst-good', 'i2i_image': ref + '.nope'})
        assert failed and '图找不到' in text, text
    except ImportError:
        print('没装 Pillow,跳过精准参考', file=sys.stderr)

    # 这个账号正在出另一张(429):等一下自己再试,第三次成了;一直不行的错误说清楚是什么事、带上原文。
    failed, text = generate(50, prompt='busy', settings={'token': 'pst-good', 'quality': False})
    assert not failed and sum(1 for b in seen if b.get('input') == 'busy') == 3, text
    failed, text = generate(51, prompt='broken', settings={'token': 'pst-good', 'quality': False})
    assert failed and text.startswith('NovelAI 出错了') and '(500: Internal Server Error)' in text, text

    failed, text = generate(5, prompt='x', settings={'token': 'pst-bad'})
    assert failed and '令牌' in text, text
    failed, text = generate(6, prompt='x', settings={})
    assert failed and 'Token' in text, text
    print('ok')
finally:
    proc.kill()
    server.shutdown()
