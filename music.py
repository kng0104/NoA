"""노아 음악 만들기 (2판): 대화에 맞춘 27초짜리 '노래'를 그 자리에서 만든다.
numpy만 쓴다. 인터넷도 Gemini도 쓰지 않고 노트북에서 1초 안팎으로 만든다.

1판과 달라진 점
- 멜로디가 생김: 대화마다 새 멜로디를 짓는다 (A-A'-B-A 구조라 귀에 남고, 끝은 으뜸음으로 끝맺음)
- 악기 소리를 다시 만듦: 오르골(노아 물방울 목소리와 어울리는 맑은 소리), 일렉 피아노, 하프, 마림바, 부드러운 패드
- 진짜 공간 같은 울림(잔향)을 넣음: 소리가 싸 보이던 가장 큰 이유가 '마른 소리'였음
- 축하 곡에는 가벼운 박자(킥·셰이커·박수)를 넣어 흥이 나게 함
- 같은 설정이어도 대화 내용(seed)에 따라 조, 화음 진행, 멜로디, 리듬이 달라짐

make(plan, seed, path)  → path에 wav 파일을 만든다
plan = {"preset": "잔잔한비", "tempo": 60, "major": False, "sounds": ["빗소리", "따뜻한화음"]}
"""
import wave

import numpy as np

SR = 32000       # 1초에 소리를 몇 번 기록하는지
DUR = 27.0       # 길이 (수조 연출 25초 + 여유)
N = int(SR * DUR)

# 프리셋: Gemini가 소리를 안 골랐을 때 쓰는 기본 조합 (이름은 emotion.py와 맞춰야 함)
PRESET_DEFAULT = {
    "잔잔한비":   {"tempo": 66,  "major": False, "sounds": ["빗소리", "따뜻한화음", "물방울"]},
    "따뜻한포옹": {"tempo": 72,  "major": True,  "sounds": ["따뜻한화음", "물방울"]},
    "멍하니쉬기": {"tempo": 60,  "major": True,  "sounds": ["파도", "따뜻한화음"]},
    "통통튀는":   {"tempo": 118, "major": True,  "sounds": ["종소리", "반짝임"]},
    "벅찬":       {"tempo": 106, "major": True,  "sounds": ["따뜻한화음", "종소리", "반짝임"]},
    "설레는":     {"tempo": 108, "major": True,  "sounds": ["종소리", "물방울", "반짝임"]},
}
# 프리셋마다 악기 편성: (멜로디, 반주, 베이스, 박자)
ARRANGE = {
    "잔잔한비":   ("musicbox", "rhodes", "soft",    None),
    "따뜻한포옹": ("musicbox", "harp",   "soft",    None),
    "멍하니쉬기": ("harp",     "pad",    "soft",    None),
    "통통튀는":   ("musicbox", "marimba", "marimba", "bouncy"),
    "벅찬":       ("musicbox", "anthem", "pump",    "anthem"),
    "설레는":     ("musicbox", "harp",   "marimba", "light"),
}
# 안전장치 음악 파일 이름 (윈도우에서 한글 파일명 문제를 피하려고 영어로)
PRESET_FILE = {"잔잔한비": "rain", "따뜻한포옹": "hug", "멍하니쉬기": "drift",
               "통통튀는": "bounce", "벅찬": "swell", "설레는": "flutter"}

MAJOR_SCALE = [0, 2, 4, 5, 7, 9, 11]
# 화음 진행 (음계의 몇 번째 음 위에 화음을 쌓는지, 0 = 으뜸음). 대화마다 하나를 고른다
PROG_WARM = [[0, 5, 3, 4], [3, 4, 2, 5], [0, 3, 5, 4], [0, 2, 3, 4]]       # 따뜻한 위로
PROG_BLUE = [[5, 3, 0, 4], [5, 1, 4, 0], [3, 4, 5, 5], [5, 3, 4, 0]]       # 쓸쓸하지만 포근한 위로
PROG_JOY = [[0, 4, 5, 3], [3, 4, 2, 5], [0, 5, 3, 4], [0, 3, 4, 4]]        # 축하
PROG_BIG = [[0, 4, 5, 3], [3, 4, 0, 0], [0, 3, 4, 4], [3, 4, 5, 4]]        # 벅찬 축하: 밝은 화음 위주로 힘차게

# 한 마디(4박) 리듬 모음 (박 단위 길이)
RHYTHM_CALM = [[1.5, 0.5, 2], [1, 1, 2], [2, 1, 1], [0.5, 0.5, 1, 2], [1, 0.5, 0.5, 2], [3, 1]]
RHYTHM_JOY = [[0.5, 0.5, 0.5, 0.5, 1, 1], [0.75, 0.75, 0.5, 1, 1], [0.5, 1, 0.5, 1, 1],
              [1, 0.5, 0.5, 0.5, 0.5, 1], [0.5, 0.5, 1, 0.5, 1.5]]


# ---------- 기본 도구 ----------
def hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def secs(d):
    return np.arange(int(SR * d)) / SR


def add(buf, x, start):
    s = int(SR * start)
    if s >= len(buf) or s < 0:
        return
    e = min(len(buf), s + len(x))
    buf[s:e] += x[:e - s]


def band(x, lo, hi):
    """lo~hi Hz 소리만 남긴다 (FFT로 걸러서 빠르게)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    mask = 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * mask, len(x))


def env_adsr(n, a, d, s, r, length):
    """a초 동안 올라가고, d초 동안 s까지 내려가고, length초에 놓으면 r초 동안 사라진다."""
    t = np.arange(n) / SR
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    e = np.where(t > length, e * np.exp(-(t - length) / max(r, 1e-4)), e)
    return e


# ---------- 악기 ----------
def musicbox(f, d, amp):
    """오르골: 맑게 '띵' 하고 서서히 사라지는 소리. 노아 물방울 목소리와 같은 계열."""
    t = secs(max(d, 1.8))
    x = np.zeros(len(t))
    for m, g, dec in ((1, 1, 1.6), (2.0, 0.28, 3.2), (3.0, 0.1, 5), (4.07, 0.06, 8), (6.2, 0.03, 12)):
        if f * m < SR / 2.2:
            x += g * np.sin(2 * np.pi * f * m * t) * np.exp(-t * dec)
    click = np.random.randn(len(t)) * np.exp(-t / 0.002) * 0.05
    return (x + click) * np.minimum(1, t / 0.002) * amp


def celesta(f, d, amp):
    """첼레스타: 오르골보다 더 높고 반짝이는 소리 (멜로디 한 옥타브 위에 겹칠 때)."""
    t = secs(1.2)
    x = np.sin(2 * np.pi * f * t) * np.exp(-t * 3) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 9)
    return x * np.minimum(1, t / 0.002) * amp


def rhodes(f, d, amp):
    """일렉 피아노: 따뜻하고 둥근 화음 소리 (FM 방식)."""
    n = int(SR * (d + 1.0))
    t = np.arange(n) / SR
    index = 1.6 * np.exp(-t * 3) + 0.25
    x = np.sin(2 * np.pi * f * t + index * np.sin(2 * np.pi * f * t))
    x += 0.15 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 2)
    trem = 1 + 0.06 * np.sin(2 * np.pi * 4.5 * t)
    return x * trem * env_adsr(n, 0.004, 1.4, 0.35, 0.35, d) * amp


def harp(f, d, amp):
    """하프: 손가락으로 튕긴 줄 소리. 높은 배음일수록 빨리 사라진다."""
    t = secs(max(d, 1.6) + 0.6)
    x = np.zeros(len(t))
    for k in range(1, 9):
        if f * k > SR / 2.2:
            break
        x += (1 / k ** 1.3) * np.sin(2 * np.pi * f * k * t + k) * np.exp(-t * (1.1 + 0.9 * k))
    burst = np.random.randn(len(t)) * np.exp(-t / 0.004)
    pick = np.diff(burst, prepend=0) * 0.05                          # 튕기는 순간의 '틱' (높은 소리만)
    return (x + pick) * np.minimum(1, t / 0.0015) * amp


def piano(f, d, amp):
    """밝은 피아노: 화음을 '쾅쾅' 힘 있게 찍을 때."""
    t = secs(d + 0.35)
    x = np.zeros(len(t))
    for k in range(1, 9):
        if f * k > SR / 2.2:
            break
        x += (1 / k) * np.sin(2 * np.pi * f * k * (1 + 0.0004 * k * k) * t) * np.exp(-t * (1.0 + 0.5 * k))
    return x * np.minimum(1, t / 0.002) * np.minimum(1, np.maximum(0, (d + 0.3 - t) / 0.3)) * amp


def crash(amp):
    """심벌: 멜로디가 시작할 때 '촤아' 하고 열어 준다."""
    t = secs(2.0)
    return band(np.random.randn(len(t)), 3500, 12000) * np.exp(-t * 2.2) * amp


def swoosh(d, amp):
    """'쉬이익' 하고 점점 커지는 소리: 다음 부분으로 넘어가기 직전."""
    t = secs(d)
    return band(np.random.randn(len(t)), 1500, 9000) * (t / d) ** 2 * amp


def marimba(f, d, amp):
    """마림바: 통통 튀는 나무 소리."""
    t = secs(0.9)
    x = (np.sin(2 * np.pi * f * t) * np.exp(-t * 5) + 0.35 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 18)
         + 0.08 * np.sin(2 * np.pi * f * 9.9 * t) * np.exp(-t * 40))
    return x * np.minimum(1, t / 0.0015) * amp


def pad(freqs, d, amp, bright=1800):
    """패드: 뒤에 깔리는 부드러운 화음. 살짝 어긋난 소리를 겹쳐 넓게 퍼지게."""
    n = int(SR * (d + 1.5))
    t = np.arange(n) / SR
    x = np.zeros(n)
    for f in freqs:
        for det in (-0.004, 0.004):
            for k in range(1, 5):
                if f * k < bright * 1.5:
                    x += np.sin(2 * np.pi * f * (1 + det) * k * t + np.random.rand() * 6.28) / k ** 1.5
    return x * env_adsr(n, min(1.2, d / 3), 2, 0.8, 1.2, d) * amp / (len(freqs) * 2)


def soft_bass(f, d, amp):
    """부드러운 베이스: 둥근 저음."""
    n = int(SR * (d + 0.4))
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 3)
    return x * env_adsr(n, 0.01, 0.8, 0.6, 0.2, d) * amp


def kick(amp):
    t = secs(0.35)
    f = 48 + 90 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * amp


def shaker(amp):
    t = secs(0.08)
    return band(np.random.randn(len(t)), 5000, 11000) * np.exp(-t * 60) * amp


def clap(amp):
    t = secs(0.25)
    burst = np.random.randn(len(t)) * (np.exp(-t * 30) + 0.6 * np.exp(-np.abs(t - 0.012) * 400)
                                       + 0.5 * np.exp(-np.abs(t - 0.024) * 400))
    return band(burst, 900, 4500) * amp


def reverb(x, seconds, seed, wet):
    """공간 울림: 점점 작아지는 잡음과 겹쳐서(합성곱) 방 안에서 울리는 소리를 만든다."""
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t * 6.9 / seconds)
    ir[:int(SR * 0.012)] = 0                                    # 첫 울림까지 잠깐 틈
    ir = band(ir, 200, 5500)
    ir /= np.sqrt(np.sum(ir ** 2))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:len(x)]
    return x * (1 - wet * 0.5) + y * wet


# ---------- 작곡 ----------
def chord_degrees(root):
    return [(root + k) % 7 for k in (0, 2, 4, 6)]


def deg_note(key, d):
    """음계 번호(0 = 으뜸음, 7 = 한 옥타브 위 으뜸음 ...) → 건반 번호"""
    return key + 12 * (d // 7) + MAJOR_SCALE[d % 7]


def compose_bar(rng, rhythm, chord_root, prev, lo, hi):
    """한 마디 멜로디: 센박에는 화음 음, 여린박에는 이웃 음으로 걸어간다. [(시작 박, 길이, 음계 번호)]"""
    notes, pos = [], 0.0
    tones = chord_degrees(chord_root)[:3]
    for dur in rhythm:
        if pos == int(pos):  # 센박
            cands = [d for d in range(lo, hi + 1) if d % 7 in tones and abs(d - prev) <= 4]
            d = int(rng.choice(cands)) if cands else prev
        else:
            d = prev + int(rng.choice([-2, -1, -1, 1, 1, 2, 0]))
        d = min(hi, max(lo, d))
        notes.append((pos, dur, d))
        prev, pos = d, pos + dur
    return notes, prev


def compose(rng, prog, joyful, bars):
    """A-A'-B-A 구조로 bars 마디 멜로디를 짓는다. 마지막 음은 으뜸음으로 길게."""
    pool = RHYTHM_JOY if joyful else RHYTHM_CALM
    lo, hi = 5, 15
    ra, rb = pool[int(rng.integers(len(pool)))], pool[int(rng.integers(len(pool)))]
    ra2 = pool[int(rng.integers(len(pool)))]
    plan = [ra, ra2, ra, ra2, rb, rb, ra, ra2]                    # 리듬 반복이 귀에 남게 한다
    melody, prev = [], 9 + int(rng.integers(-2, 3))
    for b in range(bars):
        bar_rhythm = plan[b % 8]
        if b == bars - 1:
            bar_rhythm = [2, 2] if joyful else [4]
        notes, prev = compose_bar(rng, bar_rhythm, prog[b % 4], prev, lo, hi)
        if b == bars - 1:  # 끝맺음: 으뜸음(7 또는 14) 중 가까운 쪽
            p, dur, _ = notes[-1]
            notes[-1] = (p, dur, 7 if abs(prev - 7) < abs(prev - 14) else 14)
        melody += [(b * 4 + p, dur, d) for p, dur, d in notes]
    return melody


INSTR = {"musicbox": musicbox, "harp": harp, "marimba": marimba, "rhodes": rhodes}


def make(plan, seed=0, path="noa_music.wav"):
    rng = np.random.default_rng(seed)
    np.random.seed(seed % (2 ** 32))
    name = plan.get("preset") if plan.get("preset") in PRESET_DEFAULT else "잔잔한비"
    base = PRESET_DEFAULT[name]
    lead, comp, bass_kind, drums = ARRANGE[name]
    tempo = min(130, max(50, int(plan.get("tempo") or base["tempo"])))
    major = plan.get("major", base["major"])
    sounds = plan.get("sounds") or base["sounds"]
    joyful = name in ("통통튀는", "벅찬", "설레는")

    beat = 60.0 / tempo
    bar = beat * 4
    key = 60 + int(rng.integers(-4, 4))                           # 대화마다 조가 달라진다
    if name == "벅찬":
        tempo = max(100, tempo)                                   # 벅찬 곡은 너무 느리면 축하 느낌이 안 남
        beat, bar = 60.0 / tempo, 240.0 / tempo
    progs = PROG_BIG if name == "벅찬" else (PROG_JOY if joyful else (PROG_WARM if major else PROG_BLUE))
    prog = progs[int(rng.integers(len(progs)))]
    intro = 1                                                     # 첫 마디는 반주만 (노아가 말하는 동안)
    total_bars = int(np.ceil(DUR / bar)) + 1
    mel_bars = max(2, min(12, int((DUR - 2.5) / bar) - intro))

    L, R = np.zeros(N), np.zeros(N)

    def put(x, start, pan=0.5, gain=1.0):
        add(L, x * gain * (1.2 - pan * 0.4), start)
        add(R, x * gain * (0.8 + pan * 0.4), start)

    # 1) 반주 (화음)
    warm = 1.4 if "따뜻한화음" in sounds else 1.0
    for b in range(total_bars):
        root = prog[b % 4]
        notes = [deg_note(key - 12, d) for d in chord_degrees(root)]
        notes = [n if n >= key - 7 else n + 12 for n in notes]    # 화음을 좁은 범위에 모아 부드럽게
        t0 = b * bar
        if comp == "rhodes":
            pattern = [(0, 2.8)] if not joyful else [(0, 1.4), (1.5, 0.4), (2, 1.4), (3.5, 0.4)]
            for p, d in pattern:
                for i, n in enumerate(notes):
                    put(rhodes(hz(n), d * beat, 0.07 * warm), t0 + p * beat + i * 0.012, 0.3 + 0.13 * i)
        elif comp == "harp":
            order = [0, 1, 2, 3, 2, 1, 3, 2] if rng.random() < 0.5 else [0, 2, 1, 3, 0, 2, 3, 1]
            step = 0.5
            for k in range(8):
                n = notes[order[k]] + (12 if k >= 4 and joyful else 0)
                put(harp(hz(n), beat * 1.5, 0.09 * warm), t0 + k * step * beat, 0.2 + 0.08 * order[k])
        elif comp == "anthem":
            triad = notes[:3]
            if root % 7 not in (1, 2, 5):                         # 밝은 화음(장화음)이면 근음을 옥타브 위에도 겹쳐 꽉 차게
                triad = triad + [notes[0] + 12]
            for p in (0, 1, 2, 3, 3.5):
                acc = 1.0 if p == 0 else (0.8 if p in (1, 2, 3) else 0.6)
                for i, n in enumerate(triad):
                    put(piano(hz(n + 12), 0.45 * beat, 0.05 * acc), t0 + p * beat + i * 0.006, 0.25 + 0.15 * i)
            put(pad([hz(n + 12) for n in triad[:3]], bar * 1.05, 0.32, 3200), t0, 0.5)   # 현악기처럼 벅차게
        elif comp == "marimba":
            for k in range(8):
                if k % 2 == 1 or rng.random() < 0.2:              # 엇박 위주로 통통
                    for i, n in enumerate(notes[:3]):
                        put(marimba(hz(n + 12), 0.4, 0.07), t0 + k * 0.5 * beat, 0.35 + 0.15 * i)
        if comp == "pad" or ("따뜻한화음" in sounds and comp != "anthem"):
            put(pad([hz(n) for n in notes], bar * 1.1, 0.5 if comp == "pad" else 0.22,
                    1400 if not joyful else 2400), t0, 0.5)

    # 2) 베이스
    for b in range(total_bars):
        root_note = deg_note(key - 24, prog[b % 4])
        t0 = b * bar
        if bass_kind == "pump":
            for k in range(8):                                    # 8분음표로 둥둥둥 밀어 줌
                n = root_note + (12 if k % 2 else 0)
                put(soft_bass(hz(n), 0.4 * beat, 0.2 if k % 2 == 0 else 0.13), t0 + k * 0.5 * beat, 0.5)
        elif bass_kind == "marimba":
            for p in (0, 1.5, 2, 3):
                n = root_note + (7 if p == 1.5 else 0)
                put(marimba(hz(n + 12), 0.5, 0.16), t0 + p * beat, 0.5)
        else:
            put(soft_bass(hz(root_note), bar * 0.95, 0.22), t0, 0.5)

    # 3) 멜로디 (첫 마디 뒤부터). 종소리를 고르면 한 옥타브 위 첼레스타가 겹친다
    melody = compose(rng, prog, joyful, mel_bars)
    swing = 0.04 if joyful else 0.0
    for p, d, deg in melody:
        n = deg_note(key, deg)
        start = (intro * 4 + p) * beat + (swing * beat if p % 1 == 0.5 else 0)
        vel = 0.17 if p % 1 == 0 else 0.13
        put(INSTR.get(lead, musicbox)(hz(n), d * beat, vel), start, 0.55)
        if comp == "anthem":
            put(celesta(hz(n + 12), d * beat, 0.07), start, 0.7)  # 벅찬 곡은 멜로디를 옥타브로 겹쳐 크게
        elif "종소리" in sounds and p % 1 == 0:
            put(celesta(hz(n + 12), d * beat, 0.05), start, 0.7)

    # 4) 박자 (축하 곡)
    if drums == "anthem":
        put(swoosh(bar * 0.9, 0.12), intro * bar - bar * 0.9, 0.5)
        put(crash(0.16), intro * bar, 0.5)
        for b in range(intro, total_bars):
            t0 = b * bar
            for k in range(8):
                tt = t0 + k * 0.5 * beat
                if k % 2 == 0:
                    put(kick(0.34), tt, 0.5)                      # 쿵쿵쿵쿵 (박마다)
                if k in (2, 6):
                    put(clap(0.14), tt, 0.5)
                put(shaker(0.05 if k % 2 else 0.03), tt, 0.65)
            if b % 4 == 3:
                put(swoosh(bar * 0.5, 0.06), t0 + bar * 0.5, 0.5)
                put(crash(0.1), t0 + bar, 0.5)
    elif drums:
        for b in range(intro, total_bars):
            t0 = b * bar
            for k in range(8):
                tt = t0 + k * 0.5 * beat
                if drums in ("bouncy", "big") and k in (0, 4) or drums == "bouncy" and k == 5:
                    put(kick(0.35 if drums == "big" else 0.28), tt, 0.5)
                if drums in ("big", "bouncy") and k in (2, 6):
                    put(clap(0.12), tt, 0.5)
                put(shaker(0.05 if k % 2 else 0.03), tt + (0.02 if k % 2 else 0), 0.65)

    # 5) 반짝임: 가끔 높은 오르골 음
    if "반짝임" in sounds:
        for _ in range(int(DUR * 0.6)):
            tt = rng.uniform(bar, DUR - 2)
            root = prog[int(tt // bar) % 4]
            d = int(rng.choice(chord_degrees(root)[:3])) + 14
            put(celesta(hz(deg_note(key, d)), 0.5, rng.uniform(0.025, 0.05)), tt, rng.uniform(0.2, 0.8))

    # 6) 물소리들 (음악 밑에 아주 작게)
    if "물방울" in sounds:
        for _ in range(int(DUR * 0.9)):
            t = secs(0.3)
            f0 = hz(deg_note(key, int(rng.choice([7, 9, 11, 14, 16]))))
            f = f0 * (1 + 0.8 * np.exp(-t * 40))
            drop = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14) * rng.uniform(0.03, 0.06)
            put(drop, rng.uniform(0.5, DUR - 1), rng.uniform(0.1, 0.9))
    if "빗소리" in sounds:
        L += band(np.random.randn(N), 1200, 7000) * 0.025
        R += band(np.random.randn(N), 1200, 7000) * 0.025
    if "파도" in sounds:
        t = np.arange(N) / SR
        swell = (0.5 - 0.5 * np.cos(2 * np.pi * t / 7)) ** 2
        L += band(np.random.randn(N), 100, 1000) * swell * 0.07
        R += band(np.random.randn(N), 100, 1000) * np.roll(swell, int(SR * 0.5)) * 0.07

    if name == "벅찬":                                           # 점점 커지며 벅차오르게
        ramp = np.clip(0.55 + 0.45 * np.arange(N) / (SR * 8), 0, 1)
        L *= ramp
        R *= ramp

    # 7) 공간 울림 → 처음·끝 부드럽게 → 소리 크기 맞추기
    room = 2.6 if not joyful else 1.7
    wet = 0.45 if not joyful else 0.3
    L = reverb(L, room, seed + 1, wet)
    R = reverb(R, room, seed + 2, wet)
    fade_in, fade_out = int(SR * 0.8), int(SR * 3)
    for ch in (L, R):
        ch[:fade_in] *= np.linspace(0, 1, fade_in)
        ch[-fade_out:] *= np.linspace(1, 0, fade_out)
    st = np.stack([L, R], 1)
    st = np.tanh(st / (np.max(np.abs(st)) + 1e-6) * 1.4) / np.tanh(1.4) * 0.85   # 부드럽게 눌러서 꽉 찬 소리

    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
    return path


if __name__ == "__main__":
    # python music.py → assets/music 에 안전장치 음악 6곡을 다시 만든다
    import os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "music")
    os.makedirs(out, exist_ok=True)
    for name, p in PRESET_DEFAULT.items():
        f = make(dict(p, preset=name), seed=1, path=os.path.join(out, "preset_" + PRESET_FILE[name] + ".wav"))
        print("만듦:", f)
