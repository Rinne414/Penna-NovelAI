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
        seen.append(body)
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
         'PENNA_LANG': 'zh', 'PYTHONIOENCODING': 'utf-8'})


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
    assert got == {'text': 'Anlas 10,500 · Opus · 这张免费', 'warn': False}, got
    assert status(21, steps=29)['text'].endswith('这张约 20 Anlas'), status(21, steps=29)
    assert status(22, model='V5 Full')['text'] == 'Anlas 10,500 · Opus · 这张免费 · V5 用量 42%'
    SUB['usage']['isNegative'] = True
    assert '这张约 26 Anlas' in status(23, model='V5 Full')['text']
    SUB['tier'] = 1
    assert status(24)['text'] == 'Anlas 10,500 · Tablet · 这张约 17 Anlas'
    assert status(25, ref_image='x.png')['text'].endswith('这张约 22 Anlas')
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
    assert (params['width'], params['height'], params['steps'], params['ucPreset']) == (1216, 832, 28, 0)
    assert params['v4_prompt']['caption']['base_caption'] == '1girl, very aesthetic, masterpiece, no text'
    assert 'worst quality' in params['v4_negative_prompt']['caption']['base_caption']
    assert params['params_version'] == 3 and 'noise_schedule' not in params

    # 面板上的模型名换成接口名;固定前后缀接在两头、质量词之前。
    generate(11, prompt='1girl', settings={'token': 'pst-good', 'model': 'V5 Curated', 'prefix': 'artist:abc',
                                           'suffix': 'flat color'})
    assert seen[-1]['model'] == 'nai-diffusion-5-curated'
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
    except ImportError:
        print('没装 Pillow,跳过精准参考', file=sys.stderr)

    failed, text = generate(5, prompt='x', settings={'token': 'pst-bad'})
    assert failed and '令牌' in text, text
    failed, text = generate(6, prompt='x', settings={})
    assert failed and 'Token' in text, text
    print('ok')
finally:
    proc.kill()
    server.shutdown()
