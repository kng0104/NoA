# 노아 목소리: 말 대신 글자 하나마다 귀여운 물방울 소리를 낸다 (인터넷·API 필요 없음)
# 소리: 글자 모음(아·에·이·오·우)에 따라 색깔이 바뀌는 '재잘재잘' + '톡' 하고 올라가는 물방울 시작
# speak(text, mood) → (소리 숫자 배열, 글자별 시작 시각 목록)
#   글자별 시각은 화면에 글자를 한 자씩 띄울 때 쓴다 (띄어쓰기는 빼고 센다)
import zlib

import numpy as np

# 손글씨 폰트에 없는 기호는 화면에서 바꿔 그리므로, 소리도 바꾼 글자 기준으로 맞춘다
REPLACE = (("…", "..."), ("‥", ".."), ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("～", "~"))


def clean(text):
    for a, b in REPLACE:
        text = text.replace(a, b)
    return text


# 글자 높낮이에 쓰는 음계(반음). 5음 음계라 아무렇게나 섞여도 듣기 좋다
SCALE = {
    "SAD": [0, 2, 4, 7, 9],
    "HAPPY": [0, 2, 4, 7, 9, 12, 14],
    "SERIOUS": [0, 2, 4, 7],
}
# 기본 높이(Hz), 글자 하나 길이(초), 소리 크기
MOOD = {
    "SAD":     {"base": 456, "step": 0.115, "vol": 0.32},   # 위로: 낮고 느리게
    "HAPPY":   {"base": 665, "step": 0.078, "vol": 0.40},   # 축하: 높고 통통 튀게
    "SERIOUS": {"base": 420, "step": 0.125, "vol": 0.28},   # 무거운 이야기: 더 낮고 조용하게
}
PUNCT = ".,!?~"

# 한글 모음 번호(0~20) → 입 모양 소리(포먼트, Hz)
_V = {}
for _ids, _f in (((0, 2, 9), (950, 1500)), ((1, 3, 5, 7, 10, 11, 15), (650, 2200)),
                 ((4, 6, 14), (720, 1250)), ((8, 12), (560, 1050)), ((13, 17), (420, 1100)),
                 ((18, 19), (430, 1700)), ((16, 20), (380, 2800))):
    for _i in _ids:
        _V[_i] = _f


def _vowel(c):
    code = ord(c) - 0xAC00
    return _V[(code // 28) % 21] if 0 <= code < 11172 else _V[0]


def _blip(c, freq, dur, vol, rate):
    n = int(rate * dur)
    t = np.arange(n) / rate
    f1, f2 = _vowel(c)
    f = freq * (1 + 0.45 * (1 - np.exp(-t / 0.012)))   # '톡' 하고 올라가는 시작
    phase = 2 * np.pi * np.cumsum(f) / rate
    wave = np.zeros(n)
    k = 1
    while k * freq < 7000:
        h = k * freq
        amp = (np.exp(-((h - f1) / 260) ** 2) + 0.8 * np.exp(-((h - f2) / 320) ** 2) + 0.06 / k)
        wave += amp * np.sin(k * phase)
        k += 1
    wave /= max(np.abs(wave).max(), 1e-6)
    wave = (wave + 0.35 * np.sin(phase)) / 1.35          # 동그란 물방울 느낌
    env = np.minimum(t / 0.002, 1) * np.exp(-t / (dur * 0.4))
    return wave * env * vol


def speak(text, mood="SAD", rate=44100):
    """text를 소리로 바꾼다. (−1~1 숫자 배열, 띄어쓰기를 뺀 글자마다 화면에 나타날 시각(초))"""
    text = clean(text)
    m, scale = MOOD.get(mood, MOOD["SAD"]), SCALE.get(mood, SCALE["SAD"])
    rng = np.random.default_rng(zlib.crc32(text.encode("utf-8")))
    parts, times, pos = [], [], 0
    quiet = 0          # 괄호 안( "(끄덕끄덕)" 같은 몸짓 )은 소리 없이 바로 보여 준다
    count = 0

    def add(arr):
        nonlocal pos
        parts.append(arr)
        pos += len(arr)

    for i, c in enumerate(text):
        if c.isspace():
            add(np.zeros(int(rate * m["step"] * 0.4)))
            continue
        times.append(pos / rate)
        if c == "(":
            quiet += 1
        if quiet or c == ")":
            quiet = max(0, quiet - (c == ")"))
            continue
        if c in PUNCT or c in "\"'":
            add(np.zeros(int(rate * {",": 0.16, '"': 0.0, "'": 0.0}.get(c, 0.28))))
            continue
        count += 1
        semi = scale[(ord(c) * 7) % len(scale)]           # 같은 글자는 늘 같은 높이
        nxt = text[i + 1] if i + 1 < len(text) else "."
        if nxt == "?":
            semi += 5                                     # 물을 때는 끝을 올림
        elif nxt == "!":
            semi += 7                                     # 신날 때는 더 올림
        elif nxt == "." and mood != "HAPPY":
            semi -= 3                                     # 차분하게 끝맺을 때는 살짝 내림
        if mood == "HAPPY" and count % 2 == 0:
            semi += 2                                     # 축하할 때는 통통 튀게
        freq = m["base"] * 2 ** (semi / 12)
        step = m["step"] * (0.9 + 0.2 * rng.random())
        add(_blip(c, freq, step * 0.7, m["vol"], rate))
        add(np.zeros(int(rate * step * 0.3)))

    if not parts:
        return np.zeros(1), times
    out = np.concatenate(parts + [np.zeros(int(rate * 0.3))])
    for delay, gain in ((0.055, 0.28), (0.11, 0.12)):    # 물속 울림
        d = int(rate * delay)
        out[d:] += out[:-d] * gain
    return np.clip(out, -1, 1), times
