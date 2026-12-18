# 노아 전시 프로그램: emotion.py(맞춤 메시지) + 노아 표정 그림 + 아두이노 수조 + 음악
# 아두이노가 연결되어 있으면 돌로 시작하고, 없으면 F1(파란 돌), F2(노란 돌)로 흉내 낸다.
# 필요한 것: 같은 폴더의 emotion.py, serial_link.py, .env, assets/face/ 안의 표정 그림
# 있으면 쓰는 것: assets/music/sad_*.mp3, happy_*.mp3, assets/fonts/NanumGothic.ttf
# 실행: python demo.py
import os
os.environ["SDL_IME_SHOW_UI"] = "1"  # 윈도우에서 한글 조합 창이 보이게

import bisect
import queue
import re
import threading
import zlib

# 윈도우 화면 배율(125%, 150%)이 창을 억지로 늘려 글자가 흐려지는 것을 막는다 (pygame보다 먼저)
try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass  # 윈도우가 아니면 넘어간다

import pygame

from emotion import talk
from serial_link import ArduinoLink

try:
    import numpy as np
    import voice  # 노아 목소리: 글자마다 물방울 소리 (numpy 필요)
except Exception as e:
    voice = None
    print("노아 목소리를 쓸 수 없어 글자만 띄웁니다:", e)

try:
    import music as music_maker  # 대화에 맞춘 음악 만들기 (numpy 필요)
except Exception as e:
    music_maker = None
    print("음악 만들기를 쓸 수 없어 미리 만든 음악을 씁니다:", e)

PORT = None  # None이면 아두이노 포트를 자동으로 찾는다. 안 되면 "COM3"처럼 직접 적는다
MAX_TURNS = 5  # 대화가 너무 길어지지 않게 막는 상한. 보통은 2~3번 주고받고 사용자가 수조를 보겠다고 할 때 넘어간다
IDLE_SECONDS = 120  # 이 시간 동안 아무 입력이 없으면 처음으로 (관람객이 그냥 떠난 경우)
WATER_BG = True  # 물속 배경. False로 바꾸면 검은 배경(원래 모습). 실행 중에는 F5로 켜고 끈다

HERE = os.path.dirname(os.path.abspath(__file__))
FACE_DIR = os.path.join(HERE, "assets", "face")
BASE_W, BASE_H = 1280, 720  # 화면 배치는 이 크기를 기준으로 잡고, 실제 화면에 맞춰 키운다
BG = (12, 18, 32)
TEXT = (240, 240, 240)
SUB = (220, 228, 240)  # 안내 글자도 흐리지 않게 밝은색
BLUE = (143, 211, 232)
YELLOW = (241, 200, 110)
REACT_MAX_SECONDS = 180  # 수조 연출은 관람객이 돌을 내릴 때까지 계속된다. 돌을 두고 떠난 경우를 대비한 최대 시간(초)
KEEP_SECONDS = 10        # 연출 중에 이 간격으로 아두이노에 "아직 연출 중"(KEEP)을 알린다 (아두이노 안전장치가 끄지 않게)

FULLSCREEN_START = False  # True면 처음부터 전체화면으로 켠다 (전시용). 실행 중에는 F11로 바꾼다
VOICE_ON = True     # 노아 목소리(물방울 소리) 켜기. 실행 중에는 F6으로 켜고 끈다
VOICE_VOLUME = 0.9  # 노아 목소리 크기 (0.0 ~ 1.0). 수조 음악과 겹칠 때 너무 크면 줄인다
MUSIC_DUCK = 0.4    # 수조 연출 중 노아가 말하는 동안 음악 크기 (말이 끝나면 다시 1.0으로)

pygame.init()
try:
    pygame.mixer.init()
    SOUND = True
except pygame.error as e:
    SOUND = False
    print("소리 장치를 쓸 수 없어 음악 없이 실행합니다:", e)

# 노아 목소리는 음악과 다른 칸(채널)에서 튼다. 그래야 수조 음악이 끊기지 않는다
VOICE_CH = None
VOICE_RATE = 44100
if SOUND and voice is not None:
    try:
        pygame.mixer.set_reserved(1)
        VOICE_CH = pygame.mixer.Channel(0)
        VOICE_RATE = pygame.mixer.get_init()[0]
    except Exception as e:
        print("목소리 채널을 만들지 못했습니다:", e)
_info = pygame.display.Info()
DESKTOP = (_info.current_w, _info.current_h)          # 모니터 실제 해상도
WINDOW_START = (int(DESKTOP[0] * 0.8), int(DESKTOP[1] * 0.8))
pygame.display.set_caption("노아 데모")
screen = pygame.display.set_mode(WINDOW_START, pygame.RESIZABLE)
clock = pygame.time.Clock()


def korean_ime():
    """윈도우 입력기를 한글 모드로 켠다. 한/영 키를 누르지 않아도 바로 한글이 쳐지게.
    윈도우가 아니거나 실패하면 아무 일도 하지 않는다(그때는 한/영 키로 바꾸면 된다)."""
    try:
        import ctypes
        from ctypes import wintypes
        imm = ctypes.windll.imm32
        imm.ImmGetContext.restype = ctypes.c_void_p
        imm.ImmGetContext.argtypes = [ctypes.c_void_p]
        imm.ImmSetOpenStatus.argtypes = [ctypes.c_void_p, wintypes.BOOL]
        imm.ImmGetConversionStatus.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
        imm.ImmSetConversionStatus.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
        imm.ImmReleaseContext.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        hwnd = pygame.display.get_wm_info()["window"]
        himc = imm.ImmGetContext(hwnd)
        if not himc:
            return
        conv, sent = wintypes.DWORD(), wintypes.DWORD()
        imm.ImmSetOpenStatus(himc, True)
        imm.ImmGetConversionStatus(himc, ctypes.byref(conv), ctypes.byref(sent))
        imm.ImmSetConversionStatus(himc, conv.value | 0x0001, sent.value)  # 0x0001 = 한글(native) 모드
        imm.ImmReleaseContext(hwnd, himc)
    except Exception:
        pass


korean_ime()

import glob
import math
import random

S, W, H, OY = 1.0, BASE_W, BASE_H, 0  # 확대 배율, 창 크기, 위아래 여백 (apply_size에서 정한다)


def P(v):
    """기준 크기(1280×720)의 숫자를 지금 창 크기에 맞게 바꾼다."""
    return int(round(v * S))


def Y(v):
    """세로 위치: 창이 길쭉해도 내용이 가운데 오도록 여백을 더한다."""
    return OY + P(v)


def load_font(size):
    """한글이 나오는 글꼴을 찾는다. assets/fonts에 나눔고딕이 있으면 그것부터 쓴다."""
    nanum = os.path.join(HERE, "assets", "fonts", "NanumGothic.ttf")
    if os.path.exists(nanum):
        return pygame.font.Font(nanum, size)
    return pygame.font.SysFont(["malgungothic", "applesdgothicneo", "nanumgothic"], size)


# ---------- 느낌(tone)별 글씨체 ----------
# assets/fonts 안에서 아래 이름으로 시작하는 글꼴 파일을 찾는다 (하위 폴더까지). 없으면 기본 글꼴.
# size = 같은 크기라도 손글씨는 작아 보이므로 조금 키운다
FONT_DIR = os.path.join(HERE, "assets", "fonts")
TONE_FONTS = {
    "다정": {"files": ["Gaegu-Bold", "Gaegu-Regular", "NanumPenScript"], "size": 1.25},
    "신남": {"files": ["Jua-Regular", "DoHyeon-Regular"], "size": 1.0},
    "차분": {"files": ["GowunDodum-Regular", "GowunBatang-Regular"], "size": 1.0},
    "진지": {"files": [], "size": 1.0},  # 무거운 이야기는 귀여운 글씨를 쓰지 않는다
}
FONT_FILES = glob.glob(os.path.join(FONT_DIR, "**", "*.[ot]tf"), recursive=True)
_font_cache = {}


def tone_font_path(tone):
    for name in TONE_FONTS.get(tone, TONE_FONTS["진지"])["files"]:
        for path in FONT_FILES:
            if os.path.basename(path).lower().startswith(name.lower()):
                return path
    return None


for _tone in TONE_FONTS:
    print(f"글씨체 [{_tone}]:", os.path.basename(tone_font_path(_tone) or "기본(맑은 고딕)"))


def get_font(tone, size):
    """느낌에 맞는 글꼴을 size(이미 화면 배율이 적용된 픽셀)로 돌려준다. 한 번 만든 건 재사용."""
    path = tone_font_path(tone)
    if path:
        size = int(size * TONE_FONTS[tone]["size"])
    key = (path, size)
    if key not in _font_cache:
        _font_cache[key] = pygame.font.Font(path, size) if path else load_font(size)
    return _font_cache[key]


FACES_RAW = {}
for path in glob.glob(os.path.join(FACE_DIR, "*.png")):
    FACES_RAW[os.path.splitext(os.path.basename(path))[0]] = pygame.image.load(path).convert_alpha()
for need in ["idle", "blink", "listen", "nod", "think1", "think2", "comfort", "celebrate"]:
    if need not in FACES_RAW:
        raise SystemExit(f"assets/face/{need}.png 파일이 없습니다")
for n in ("1", "2"):  # 축하용 고민 표정이 없으면 기본 고민 표정을 쓴다
    FACES_RAW.setdefault("think_happy" + n, FACES_RAW["think" + n])


def variants(base):
    """base와 base_2, base_3 ... 중 폴더에 있는 것들. 매번 이 중에서 랜덤으로 고른다."""
    return [base] + sorted(k for k in FACES_RAW if k.startswith(base + "_") and k[len(base) + 1:].isdigit())


# Gemini가 고른 표정 이름 → 그 표정 그림 (face_sheet.png로 그림을 하나하나 보고 맞춤, 2026-12-05)
# 여러 개면 랜덤. 그림이 없으면 건너뛴다. 이름과 뜻은 emotion.py의 [표정] 설명과 짝을 맞춰야 한다
FACE_OF = {
    # 듣기·묻기
    "궁금": ["listen_2"],                  # 물음표, 동그란 입
    "경청": ["listen", "nod"],             # 소리 물결, 조용히 듣는 얼굴
    "진지": ["serious"],                   # 일자 입, 담담하게
    # 위로
    "걱정": ["worried"],                   # 처진 눈썹, 식은땀
    "글썽": ["teary"],                     # 눈물 맺힘, 입꼬리 내려감
    "토닥": ["comfort_3"],                 # 눈 감고 손으로 토닥토닥
    "포근": ["comfort"],                   # 눈 감고 잔잔하게 웃음 (마음이 조금 풀렸을 때)
    "응원": ["comfort_2"],                 # 눈 감고 하트를 안고 있음 (마음을 보내 줄 때)
    "화남": ["angry"],                     # 사용자 편에서 같이 씩씩대기
    # 밝은 표정
    "미소": ["idle_2"],                    # 반짝이는 눈, 활짝 웃음 (가볍고 밝은 이야기)
    "장난": ["idle_3", "celebrate_4"],     # 윙크 (가볍게 장난칠 때)
    "웃음": ["laugh"],                     # >< 눈, 크게 웃음
    "놀람": ["surprised"],                 # 동그란 눈, 놀란 입
    "기쁨": ["celebrate"],                 # ^^ 눈, 반짝임
    "신남": ["celebrate_2", "celebrate_3"],  # 팔 들고 꽃가루 / 고깔모자, 별 눈
    "감동": ["touched"],                   # 반짝이는 눈, 하트
    "다정": ["comfort", "comfort_2"],      # 예전 이름 (Gemini가 쓰면 포근·응원으로)
}
BOUNCY = {"신남", "기쁨", "웃음", "감동", "놀람", "장난"}     # 폴짝폴짝
SWAY = {"포근", "응원", "토닥", "글썽", "걱정", "다정", "경청"}  # 살랑살랑


def face_for(label, default):
    """표정 이름에 맞는 그림 하나를 고른다. 맞는 그림이 없으면 default."""
    names = [n for n in FACE_OF.get(label, []) if n in FACES_RAW]
    return random.choice(names) if names else default


BLINK_OF = {"idle": "blink", "idle_2": "blink_2"}  # 눈 깜빡임 짝. 없는 표정은 깜빡이지 않는다

MUSIC_DIR = os.path.join(HERE, "assets", "music")
MUSIC = {"calm": glob.glob(os.path.join(MUSIC_DIR, "sad_*.mp3")),
         "bright": glob.glob(os.path.join(MUSIC_DIR, "happy_*.mp3"))}
PRESET_FILE = {"잔잔한비": "rain", "따뜻한포옹": "hug", "멍하니쉬기": "drift",
               "통통튀는": "bounce", "벅찬": "swell", "설레는": "flutter"}
_track_flip = [0]
MUSIC_END = pygame.USEREVENT + 1  # 음악 한 곡이 끝나면 오는 신호 (연출이 계속되면 다음 곡을 이어서 튼다)
if SOUND:
    pygame.mixer.music.set_endevent(MUSIC_END)


def make_track(res, seed):
    """이야기에 맞춘 음악 파일 경로를 돌려준다.
    1순위: 그 자리에서 새로 만든 음악 / 2순위: 미리 만든 프리셋 음악 / 3순위: sad_·happy_ 음악 / 없으면 None"""
    plan = res.get("music_plan") or {}
    if music_maker is not None:
        try:
            _track_flip[0] = (_track_flip[0] + 1) % 3  # 재생 중인 파일을 덮어쓰지 않게 세 파일을 돌아가며 쓴다
            path = os.path.join(MUSIC_DIR, "_now_%d.wav" % _track_flip[0])
            os.makedirs(MUSIC_DIR, exist_ok=True)
            music_maker.make(plan, seed, path)
            print("이야기에 맞춘 음악:", plan)
            return path
        except Exception as e:
            print("음악 만들기 실패, 미리 만든 음악으로:", e)
    slug = PRESET_FILE.get(plan.get("preset"), "")
    found = glob.glob(os.path.join(MUSIC_DIR, "preset_" + slug + ".*")) if slug else []
    if found:
        return found[0]
    if MUSIC.get(res.get("music")):
        return random.choice(MUSIC[res["music"]])
    return None


def play_track(path):
    if not SOUND or not path:
        print("음악 파일이 없어 소리 없이 진행합니다")
        return
    try:
        if hasattr(pygame.mixer.music, "unload"):
            pygame.mixer.music.unload()  # 전에 틀던 파일을 놓아준다
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
    except Exception as e:
        print("음악 재생 실패:", e)


def play_music(mood):
    if SOUND and MUSIC.get(mood):
        pygame.mixer.music.load(random.choice(MUSIC[mood]))
        pygame.mixer.music.play()
    else:
        print("음악 파일이 없어 소리 없이 진행합니다:", mood)


def stop_music():
    if SOUND:
        pygame.mixer.music.fadeout(2000)


# ---------- 물속 배경 ----------
def make_gradient(top, bottom):
    surf = pygame.Surface((W, H))
    for y in range(H):
        k = y / max(1, H - 1)
        color = [int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)]
        pygame.draw.line(surf, color, (0, y), (W, y))
    return surf


GRAD_COLORS = {
    "base": ((22, 62, 98), (16, 92, 118)),   # 평소: 바다색
    "SAD": ((10, 30, 86), (4, 12, 44)),      # 위로: 파란 수조 빛
    "HAPPY": ((120, 60, 130), (30, 20, 70)),  # 축하: 분홍·보라 노을 물
}
LIGHT = {"base": (170, 220, 255), "SAD": (150, 190, 255), "HAPPY": (255, 200, 230)}
fullscreen = False


def apply_size(size, full):
    """창 크기나 전체화면이 바뀌면 글자·그림·배경을 그 크기에 맞게 다시 만든다."""
    global screen, S, W, H, OY, F_BIG, F_MID, F_SMALL, FACES, MINI, GRAD, overlay, bubbles, fullscreen
    fullscreen = full
    if full:
        screen = pygame.display.set_mode(DESKTOP, pygame.FULLSCREEN)
    else:
        screen = pygame.display.set_mode(size, pygame.RESIZABLE)
    korean_ime()  # 창을 다시 만들면 입력기가 영어로 돌아갈 수 있어서 다시 한글로
    W, H = screen.get_size()
    S = max(0.3, min(W / BASE_W, H / BASE_H))
    OY = max(0, (H - P(BASE_H)) // 2)
    _font_cache.clear()  # 화면 크기가 바뀌면 글꼴 크기도 다시 만든다
    # 안내 글씨와 관람객 글은 전부 둥글고 귀여운 주아체로 (없으면 맑은 고딕)
    F_BIG, F_MID, F_SMALL = get_font("신남", P(40)), get_font("신남", P(28)), get_font("신남", P(23))
    MINI = {k: pygame.transform.smoothscale(v, (P(38), P(38))) for k, v in FACES_RAW.items()}  # 안내용 꼬마 노아
    FACES = {k: pygame.transform.smoothscale(v, (P(360), P(360))) for k, v in FACES_RAW.items()}
    GRAD = {k: make_gradient(*c) for k, c in GRAD_COLORS.items()}
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    bubbles = [{"x": random.uniform(0, W), "y": random.uniform(0, H), "r": random.uniform(3, 9) * S,
                "speed": random.uniform(0.4, 1.3) * S, "phase": random.uniform(0, 6.28)} for _ in range(28)]


apply_size(WINDOW_START, FULLSCREEN_START)
last_window = WINDOW_START
mood_level = 0.0  # 0 = 평소 색, 1 = 위로/축하 색 (서서히 바뀐다)


def draw_water(t, mood):
    """mood: None(평소), "SAD", "HAPPY"."""
    global mood_level
    target = 1.0 if mood else 0.0
    mood_level += (target - mood_level) * 0.05
    screen.blit(GRAD["base"], (0, 0))
    if mood and mood_level > 0.01:
        layer = GRAD[mood].copy()
        layer.set_alpha(int(255 * mood_level))
        screen.blit(layer, (0, 0))
    light = LIGHT[mood] if mood else LIGHT["base"]
    overlay.fill((0, 0, 0, 0))
    # 위에서 내려오는 빛줄기 (천천히 흔들림)
    for i, x0 in enumerate((W * 0.14, W * 0.37, W * 0.59, W * 0.82)):  # 창 너비에 맞춰 고르게
        sway = P(40) * math.sin(t * 0.4 + i)
        top_w, bottom_w = P(70), P(200)
        pygame.draw.polygon(overlay, (*light, 16), [
            (x0 + sway - top_w / 2, 0), (x0 + sway + top_w / 2, 0),
            (x0 + sway * 2 + bottom_w / 2, H), (x0 + sway * 2 - bottom_w / 2, H)])
    # 일렁이는 물결 무늬 (위쪽 수면 + 아래쪽 바닥 윤슬)
    for k in range(7):
        y0 = P(30 + k * 14) if k < 3 else H - P(150) + P((k - 3) * 32)
        step = P(40)
        pts = [(x, y0 + P(7) * math.sin(x / P(70) + t * (1.2 + k * 0.15) + k)) for x in range(-step, W + step + 1, step)]
        pygame.draw.lines(overlay, (*light, 34 if k < 3 else 26), False, pts, max(1, P(2)))
    # 올라가는 물방울
    for b in bubbles:
        b["y"] -= b["speed"]
        if b["y"] < -20:
            b.update(y=H + 20, x=random.uniform(0, W))
        x = b["x"] + P(10) * math.sin(t * 1.5 + b["phase"])
        pygame.draw.circle(overlay, (*light, 90), (int(x), int(b["y"])), int(b["r"]), max(1, P(2)))
        pygame.draw.circle(overlay, (255, 255, 255, 110),
                           (int(x - b["r"] * 0.35), int(b["y"] - b["r"] * 0.35)), max(1, int(b["r"] * 0.25)))
    screen.blit(overlay, (0, 0))


def wrap(text, font, max_w):
    """띄어쓰기 단위로 줄을 나눈다. 한 단어가 한 줄보다 길면 글자 단위로 자른다."""
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            test = word if not line else line + " " + word
            if font.size(test)[0] <= max_w:
                line = test
                continue
            if line:
                lines.append(line)
            line = ""
            for ch in word:  # 너무 긴 단어
                if font.size(line + ch)[0] > max_w and line:
                    lines.append(line)
                    line = ch
                else:
                    line += ch
        lines.append(line)
    return lines


def sentence_lines(text, font, max_w):
    """문장마다 새 줄에서 시작하고, 긴 문장은 띄어쓰기 단위로 나눈다."""
    sentences = re.split(r'(?<=[.!?…~])\s+', text.strip())
    lines = []
    for sentence in sentences:
        lines += wrap(sentence, font, max_w)
    return [line for line in lines if line]


def draw_fitted(text, tone, base, y_top, y_bottom, color, shown=None):
    """정해진 칸(y_top~y_bottom)에 글자가 잘리지 않게 넣는다. 넘치면 글씨를 조금씩 줄인다.
    칸 안에서 위아래 가운데에 놓고, 실제로 그린 마지막 줄 아래 y를 돌려준다.
    shown: 노아가 말하는 중이면 지금까지 나온 글자 수 (None이면 전부)"""
    # 손글씨 폰트(Gaegu·Jua 등)에 없는 기호는 네모(□)로 나오므로 비슷한 기호로 바꿔 그린다
    for a, b in (("…", "..."), ("‥", ".."), ("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("～", "~")):
        text = text.replace(a, b)
    size = base
    while True:
        font = get_font(tone, P(size))
        lines = sentence_lines(text, font, W - P(240))
        height = len(lines) * (font.get_linesize() + P(6))
        if height <= y_bottom - y_top or size <= base * 0.55:
            break
        size -= 2
    y = y_top + max(0, (y_bottom - y_top - height) // 2)
    if shown is None:
        return draw_center(lines, font, y, color)
    return draw_partial(lines, font, y, color, shown)


def blit_text(line, font, x, y, color):
    surf = font.render(line, True, color)
    if WATER_BG:  # 움직이는 배경 위에서도 읽히게 얇고 옅은 그림자를 깐다
        shadow = font.render(line, True, (0, 0, 0))
        shadow.set_alpha(110)
        screen.blit(shadow, (x + max(1, P(1.5)), y + max(1, P(1.5))))
    screen.blit(surf, (x, y))


def draw_center(lines, font, y, color):
    for line in lines:
        blit_text(line, font, (W - font.size(line)[0]) // 2, y, color)
        y += font.get_linesize() + P(6)
    return y


def draw_rich(parts, font, y):
    """한 줄 안에서 색을 섞어 가운데에 그린다. parts = [(글자, 색), ...]"""
    x = (W - sum(font.size(text)[0] for text, _ in parts)) // 2
    for text, color in parts:
        blit_text(text, font, x, y, color)
        x += font.size(text)[0]


def draw_hints(items, y, t=0.0):
    """화면 아래 안내: 꼬마 노아 표정 + 키 모양 칩(또는 색 이름) + 짧은 말.
    items = [{"face": "nod", "key": "Enter", "text": "보내기"},
             {"face": "comfort", "name": "파란 돌", "color": BLUE, "text": "위로받고 싶은 날"}, ...]"""
    font = get_font("신남", P(22))
    pad_x, pad_y, gap_in, gap_out = P(13), P(5), P(8), P(44)
    icon = P(38)
    h = font.get_height() + pad_y * 2
    pieces, total = [], 0
    for it in items:
        w = icon + gap_in
        if "key" in it:
            kw = font.size(it["key"])[0] + pad_x * 2
        else:
            kw = font.size(it["name"])[0]
        w += kw + gap_in + font.size(it["text"])[0]
        pieces.append((it, kw, w))
        total += w
    total += gap_out * (len(items) - 1)
    x = (W - total) // 2
    for i, (it, kw, w) in enumerate(pieces):
        face = it["face"] if it["face"] in MINI else "idle"
        bob = P(3) * math.sin(t * 3 + i * 1.3)           # 꼬마 노아들이 하나씩 엇갈려 둥실둥실
        screen.blit(MINI[face], (x, y + (h - icon) // 2 + bob))
        cx = x + icon + gap_in
        if "key" in it:
            chip = pygame.Surface((kw, h), pygame.SRCALPHA)
            pygame.draw.rect(chip, (255, 255, 255, 45), chip.get_rect(), border_radius=h // 2)
            pygame.draw.rect(chip, (255, 255, 255, 130), chip.get_rect(), max(1, P(1.5)), border_radius=h // 2)
            screen.blit(chip, (cx, y))
            screen.blit(font.render(it["key"], True, TEXT), (cx + pad_x, y + pad_y))
        else:
            blit_text(it["name"], font, cx, y + pad_y, it["color"])
        label = font.render(it["text"], True, SUB)
        label.set_alpha(225)
        screen.blit(label, (cx + kw + gap_in, y + pad_y))
        x += w + gap_out


def draw_partial(lines, font, y, color, shown):
    """노아가 말하는 속도에 맞춰 앞에서부터 shown 글자만 보여 준다 (띄어쓰기는 세지 않음).
    줄 위치는 다 나왔을 때 기준으로 미리 잡아서, 글자가 늘어나도 문장이 흔들리지 않는다."""
    for line in lines:
        part = ""
        for ch in line:
            if not ch.isspace():
                if shown <= 0:
                    break
                shown -= 1
            part += ch
        if part.strip():
            blit_text(part, font, (W - font.size(line)[0]) // 2, y, color)
        y += font.get_linesize() + P(6)
    return y


state = "WAIT"          # WAIT → LISTEN → THINK → REACT → WAIT
stone = None            # "BLUE" 또는 "YELLOW"
diary = ""              # 확정된 글자
composing = ""          # 아직 조합 중인 한글
nod_until = 0           # 끄덕임이 끝나는 시각
react_until = 0          # 이 시각이 되면 돌이 그대로 있어도 처음으로 (REACT_MAX_SECONDS)
next_keep = 0            # 다음에 아두이노에 KEEP을 보낼 시각
music_round = 0          # 연출 중 몇 번째 곡인지 (곡마다 멜로디가 달라지게)
next_track = None        # 미리 만들어 둔 다음 곡
now_track = None         # 지금 트는 곡
next_music = queue.Queue()


def prepare_next_track():
    """지금 곡이 끝나기 전에, 같은 분위기의 다음 곡(멜로디만 새로)을 뒤에서 미리 만든다."""
    global music_round
    music_round += 1
    my_id, res, seed = request_id, result, zlib.crc32(result.get("message", "").encode("utf-8")) + music_round

    def work():
        next_music.put((my_id, make_track(res, seed)))
    threading.Thread(target=work, daemon=True).start()
result = None
history = []            # 이번 관람객과의 대화 [{"role": "user"/"noa", "text": ...}]
turns = 0               # 이번 관람객에게 노아가 대화 중에 말한 횟수
noa_question = ""       # 지금 화면에 띄운 노아의 말 (없으면 첫 질문 "오늘 무슨 일 있었어?")
session_tone = "다정"    # 이번 관람객 동안 쓸 글씨 느낌. 돌 색으로 정하고, 무거운 이야기가 나오면 "진지"로 고정
noa_face = ""           # 노아가 방금 말할 때 고른 표정 이름 (예: "놀람")
noa_face_img = ""       # 그 표정의 그림 이름 (예: "surprised")
last_activity = 0       # 마지막 입력 시각 (IDLE_SECONDS 계산용)
results = queue.Queue()
request_id = 0          # Esc로 취소한 뒤 늦게 도착한 답을 무시하려고 번호를 붙인다
link = ArduinoLink(PORT)


# 노아가 답을 고민하는 동안 띄우는 말. 방금 쓴 말과 대화 분위기를 보고 고른다
FILLERS = {
    "다정": ["음…", "그랬구나…", "응…", "잠깐, 생각해 볼게", "(끄덕끄덕)"],
    "신남": ["두근두근…", "헉 잠깐만!", "오오…", "와, 뭐라고 하지…", "히히, 잠깐만"],
    "진지": ["……", "응, 듣고 있어", "천천히 생각해 볼게"],
}
think_text = ""
READY_TEXT = "그럼 수조를 깨워 볼게"  # 수조로 넘어갈 때 하는 말 (이때는 고민 표정 대신 웃는 표정)


def pick_filler(text, tone, ready=False):
    """방금 쓴 말(text)에 단서가 있으면 그에 맞게, 없으면 분위기(tone)에 맞는 말 중 랜덤.
    바로 전에 쓴 말은 다시 쓰지 않는다."""
    if ready:
        return READY_TEXT
    t = text.strip()
    if tone != "진지":  # 무거운 이야기에는 장난스러운 반응을 하지 않는다
        if "ㅋㅋ" in t or "ㅎㅎ" in t or t.endswith(("ㅋ", "ㅎ")):
            return "ㅋㅋㅋ 잠깐만"
        if "ㅠ" in t or "ㅜ" in t:
            return "에구…"
        if t.endswith("!"):
            return "오…!"
    if len(t) >= 60:
        return "하나하나 읽고 있어…"
    pool = [f for f in FILLERS.get(tone, FILLERS["다정"]) if f != think_text]
    return random.choice(pool)


# ---------- 노아 목소리 ----------
speech = {"start": 0, "times": None}  # 지금 말하는 문장의 시작 시각과 글자별 시각 (None = 다 보여 줌)


def voice_mood(color, tone):
    if tone == "진지":
        return "SERIOUS"
    return "HAPPY" if color == "YELLOW" else "SAD"


def make_voice(text, color, tone):
    """소리 숫자와 글자 시각을 만든다. 오래 걸리지 않지만 대답은 뒤쪽 스레드에서 미리 만든다."""
    if voice is None or not text:
        return None
    try:
        return voice.speak(text, voice_mood(color, tone), VOICE_RATE)
    except Exception as e:
        print("목소리 만들기 실패:", e)
        return None


def play_voice(made):
    """만들어 둔 목소리를 튼다. 소리를 못 내도 글자는 같은 속도로 한 자씩 나온다."""
    if not made or not VOICE_ON:
        speech["times"] = None
        return
    samples, times = made
    speech.update(start=pygame.time.get_ticks(), times=times)
    if VOICE_CH is None:
        return
    try:
        data = (samples * 32767).astype(np.int16)
        if pygame.mixer.get_init()[2] == 2:  # 스피커가 두 개(스테레오)면 양쪽에 똑같이
            data = np.repeat(data[:, None], 2, axis=1)
        sound = pygame.sndarray.make_sound(np.ascontiguousarray(data))
        VOICE_CH.set_volume(VOICE_VOLUME)
        VOICE_CH.play(sound)
    except Exception as e:
        print("목소리 재생 실패:", e)


def say(text):
    """짧은 말(첫 질문, 생각 중 문구)을 그 자리에서 만들어 바로 말한다."""
    play_voice(make_voice(text, stone, session_tone))


def stop_voice():
    """목소리를 멈추고 글자는 전부 보여 준다 (돌을 내렸을 때, 관람객이 답을 치기 시작했을 때)."""
    speech["times"] = None
    if VOICE_CH is not None:
        VOICE_CH.stop()


def voice_progress(now):
    """(지금까지 나온 글자 수 또는 None, 방금 글자가 나왔는지)"""
    times = speech["times"]
    if not times:
        return None, False
    el = (now - speech["start"]) / 1000
    k = bisect.bisect_right(times, el)
    if k >= len(times):
        speech["times"] = None
        return None, False
    return k, k > 0 and el - times[k - 1] < 0.06


def start_turn():
    """지금까지의 대화를 Gemini에 보내 노아의 다음 말을 받는다 (질문 또는 마무리)."""
    global request_id
    request_id += 1
    my_id = request_id
    hist, color, can_ask, tone = list(history), stone, turns < MAX_TURNS, session_tone

    def work():
        res = talk(hist, color, can_ask)
        res["voice"] = make_voice(res.get("message", ""), color, "진지" if res.get("tone") == "진지" else tone)
        if res.get("type") == "final":  # 마무리면 이야기에 맞춘 음악을 미리 만들어 둔다 (1초 안팎)
            seed = zlib.crc32(" ".join(h["text"] for h in hist).encode("utf-8"))
            res["music_file"] = make_track(res, seed)
        results.put((my_id, res))
    threading.Thread(target=work, daemon=True).start()


def begin(color):
    """돌이 올라오면(또는 F1/F2) 일기 듣기를 시작한다."""
    global state, stone, diary, composing, history, turns, noa_question, last_activity, session_tone
    global noa_face, noa_face_img
    state, stone, diary, composing = "LISTEN", color, "", ""
    history, turns, noa_question = [], 0, ""
    noa_face, noa_face_img = "", ""
    session_tone = "다정" if color == "BLUE" else "신남"
    last_activity = pygame.time.get_ticks()
    korean_ime()  # 일기를 쓰기 시작할 때 한글 모드로
    say("오늘 무슨 일 있었어?")


def reset():
    global state, stone, diary, composing, result, request_id, noa_question
    if state == "REACT":
        link.send("STOP")
        stop_music()
    request_id += 1  # 기다리던 답이 있으면 무시한다
    stop_voice()
    state, stone, diary, composing, result = "WAIT", None, "", "", None
    history.clear()
    noa_question = ""


stone_on_tank = "NONE"  # 지금 수조 홈에 놓인 돌 (아두이노가 알려 준 값)
pick = {}               # 이번 상태에서 고른 표정
prev_state = None
bounce_until = 0        # 글자 칠 때 통통 튀는 효과
music_vol = 1.0         # 지금 음악 크기 (노아가 말할 때 잠깐 줄어든다)

running = True
while running:
    now = pygame.time.get_ticks()

    # 1) 아두이노 메시지: 돌을 올리면 시작, 듣는 도중 치우면 처음으로
    for msg in link.read_lines():
        if msg.startswith("STONE:"):
            color = msg.split(":", 1)[1]
            stone_on_tank = color
            if color in ("BLUE", "YELLOW") and state == "WAIT":
                begin(color)
            elif color == "NONE" and state in ("LISTEN", "THINK", "REACT"):
                reset()  # 연출 중에 돌을 내리면 연출도 끝난다

    # 2) 키보드
    for e in pygame.event.get():
        if e.type == pygame.WINDOWFOCUSGAINED:
            korean_ime()  # 다른 창을 눌렀다 돌아와도 한글 모드로
        if e.type == MUSIC_END and state == "REACT":
            if next_track:              # 다음 곡이 준비돼 있으면 이어서 틀고, 그다음 곡을 또 만든다
                now_track, next_track = next_track, None
                prepare_next_track()
            play_track(now_track)       # 준비가 안 됐으면 지금 곡을 한 번 더
        if e.type == pygame.QUIT:
            running = False
        elif e.type == pygame.VIDEORESIZE and not fullscreen:
            last_window = (max(480, e.w), max(270, e.h))
            apply_size(last_window, False)
        elif e.type == pygame.KEYDOWN:
            last_activity = now
            if e.key == pygame.K_ESCAPE or (state == "REACT" and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER)):
                reset()  # Esc = 언제든 처음으로 / 연출 중 Enter = 연출 끝내기
            elif e.key == pygame.K_F11:  # 전체화면 켜기/끄기
                apply_size(last_window, not fullscreen)
            elif e.key == pygame.K_F5:
                WATER_BG = not WATER_BG
            elif e.key == pygame.K_F6:
                VOICE_ON = not VOICE_ON
                print("노아 목소리:", "켜짐" if VOICE_ON else "꺼짐")
                if not VOICE_ON:
                    stop_voice()
            elif e.key == pygame.K_F12:
                pygame.image.save(screen, os.path.join(HERE, "demo_shot.png"))
                print("화면을 demo_shot.png로 저장했습니다")
            elif state == "WAIT" and link.ser is None and e.key in (pygame.K_F1, pygame.K_F2):  # 아두이노가 연결돼 있으면 F1/F2는 꺼짐
                begin("BLUE" if e.key == pygame.K_F1 else "YELLOW")  # 테스트용 가짜 돌
            elif state == "LISTEN":
                if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and not composing:
                    text = diary.strip()
                    if text:
                        history.append({"role": "user", "text": text})
                        think_text = pick_filler(text, session_tone)
                    elif noa_question:  # 빈 칸 Enter = 이제 수조를 보고 싶다는 뜻 → 마무리
                        history.append({"role": "user", "text": "(이제 수조를 보고 싶다고 함)"})
                        turns = MAX_TURNS
                        think_text = pick_filler("", session_tone, ready=True)
                    else:
                        continue  # 첫 일기는 한 글자라도 써야 한다
                    start_turn()
                    state = "THINK"
                    say(think_text)
                elif e.key == pygame.K_BACKSPACE and not composing:
                    diary = diary[:-1]
        elif e.type == pygame.TEXTEDITING and state == "LISTEN":
            composing = e.text
            if composing:
                stop_voice()
        elif e.type == pygame.TEXTINPUT and state == "LISTEN" and e.text not in ("\t", "\r", "\n"):
            last_activity = now
            stop_voice()
            diary += e.text
            composing = ""
            nod_until = now + 250
            bounce_until = now + 180

    # 3) 노아의 답이 도착하면: 질문이면 다시 듣기, 마무리면 연출 시작(수조 + 음악)
    while not results.empty():
        rid, res = results.get()
        if rid != request_id or state != "THINK":
            continue
        if res.get("tone") == "진지":  # 무거운 이야기가 한 번 나오면 끝까지 기본 글씨
            session_tone = "진지"
        noa_face = res.get("face", "")
        noa_face_img = face_for(noa_face, "")
        print("노아 표정:", noa_face or "(없음)", "→", noa_face_img or "(기본 표정)")  # 표정이 어색하면 이 줄을 보고 고친다
        if res["type"] in ("talk", "ask"):
            history.append({"role": "noa", "text": res["message"]})
            turns += 1
            noa_question = res["message"]
            diary, composing = "", ""
            last_activity = now
            state = "LISTEN"
        else:
            result = res
            link.send("PLAY:" + result["emotion"])
            now_track, next_track, music_round = result.get("music_file"), None, 0
            play_track(now_track)
            prepare_next_track()
            react_until = now + REACT_MAX_SECONDS * 1000
            next_keep = now + KEEP_SECONDS * 1000
            state = "REACT"
        play_voice(res.get("voice"))

    # 노아가 수조 연출 중에 말하는 동안은 음악을 줄여서 목소리가 묻히지 않게 한다
    if SOUND:
        target = MUSIC_DUCK if state == "REACT" and speech["times"] else 1.0
        if abs(music_vol - target) > 0.01:
            music_vol += (target - music_vol) * 0.12
            pygame.mixer.music.set_volume(music_vol)

    # 관람객이 쓰다가 떠나면 처음으로
    if state == "LISTEN" and now - last_activity > IDLE_SECONDS * 1000:
        reset()

    # 4) 연출 중: 다음 곡 받아 두기, 아두이노에 '계속 중' 알리기, 너무 오래되면 처음으로
    while not next_music.empty():
        rid, path = next_music.get()
        if rid == request_id and state == "REACT":
            next_track = path
    if state == "REACT" and now >= next_keep:
        link.send("KEEP", quiet=True)
        next_keep = now + KEEP_SECONDS * 1000
    if state == "REACT" and now >= react_until:
        reset()

    # ---------- 그리기 ----------
    if state != prev_state:  # 상태가 바뀌면 이번에 쓸 표정을 랜덤으로 고른다
        prev_state = state
        pick = {
            "idle": random.choice(variants("idle")),
            "listen": "listen",  # 관람객이 글을 쓰는 동안 (listen_2는 물음표가 있어서 '궁금'에만 씀)
            "comfort": random.choice(variants("comfort")),
            "celebrate": random.choice(variants("celebrate")),
        }

    if WATER_BG:
        draw_water(now / 1000, result["emotion"] if state == "REACT" else None)
    else:
        screen.fill(BG)
    accent = BLUE if stone == "BLUE" else YELLOW
    t = now / 1000
    dx, dy, angle = 0, 0, 0
    shown, blip = voice_progress(now)
    if state == "WAIT":
        face = pick["idle"]
        if now % 4000 < 150 and face in BLINK_OF and BLINK_OF[face] in FACES:
            face = BLINK_OF[face]
        dy = P(5) * math.sin(t * 2.5)                      # 둥실둥실
    elif state == "LISTEN":
        face = pick["listen"]
        if face == "listen" and now < nod_until:
            face = "nod"
        if now < bounce_until:
            dy = P(6)                                    # 글자마다 콩
        if noa_question and noa_face_img and not diary and not composing:
            face = noa_face_img                          # 노아가 방금 한 말의 표정 (답을 치기 시작하면 듣는 표정으로)
    elif state == "THINK" and think_text == READY_TEXT:
        # 수조를 깨우러 갈 때: 고민하는 얼굴이 아니라 '좋아, 가 보자!' 하는 얼굴
        face = pick["celebrate"] if stone == "YELLOW" and session_tone != "진지" else pick["comfort"]
        dy = -P(8) * abs(math.sin(t * 4))                   # 콩콩 신나게
    elif state == "THINK":
        prefix = "think_happy" if stone == "YELLOW" and session_tone != "진지" else "think"
        face = prefix + ("1" if (now // 400) % 2 == 0 else "2")
        dx = P(4) * math.sin(t * 6)                         # 갸웃갸웃
    else:
        face = noa_face_img or (pick["comfort"] if result["emotion"] == "SAD" else pick["celebrate"])
    if state in ("LISTEN", "REACT") and face == noa_face_img and noa_face_img:
        if noa_face in BOUNCY:
            dy = -P(12) * abs(math.sin(t * 5))            # 폴짝폴짝
        elif noa_face in SWAY:
            angle = 3 * math.sin(t * 1.5)                # 살랑살랑
        elif noa_face == "화남":
            dx = P(3) * math.sin(t * 25)                 # 부르르
    elif state == "REACT":
        if result["emotion"] == "SAD":
            angle = 3 * math.sin(t * 1.5)
        else:
            dy = -P(14) * abs(math.sin(t * 5))
    if blip:
        dy -= P(5)                                        # 말할 때 글자마다 콩
    img = FACES[face] if angle == 0 else pygame.transform.rotozoom(FACES[face], angle, 1)
    screen.blit(img, img.get_rect(center=(W // 2 + dx, Y(220) + dy)))

    if state == "WAIT":
        bob = P(4) * math.sin(t * 2.2)                   # 안내 글씨도 물속처럼 살짝 둥실
        if stone_on_tank != "NONE":  # 앞 사람의 돌이 그대로 있으면
            draw_center(["돌을 한 번 들었다가 다시 올려 줄래?"], F_BIG, Y(435) + bob, TEXT)
        else:
            draw_center(["여기에 돌을 하나 올려 줄래?"], F_BIG, Y(435) + bob, TEXT)
        draw_hints([{"face": "comfort_2", "name": "파란 돌", "color": BLUE, "text": "위로받고 싶은 날"},
                    {"face": "celebrate", "name": "노란 돌", "color": YELLOW, "text": "축하받고 싶은 날"}], Y(505), t)
    elif state == "LISTEN":
        cursor = "|" if (now // 500) % 2 else ""
        if noa_question:  # 노아가 되물은 질문을 크게 띄우고, 그 아래에 답을 쓴다
            q_end = draw_fitted(noa_question, session_tone, 30, Y(400), Y(530), accent, shown)
            draw_center(wrap(diary + composing + cursor, F_MID, W - P(240))[-2:], F_MID, q_end + P(14), TEXT)
            if diary or composing:  # 쓰기 시작하면 Enter = 대답하기
                draw_hints([{"face": "nod", "key": "Enter", "text": "대답하기"}], Y(662), t)
            else:                   # 아무것도 안 썼으면 Enter = 수조 보러 가기 (한 번에 한 가지 뜻만 보여 줌)
                go_face = "celebrate" if stone == "YELLOW" else "comfort_2"
                draw_hints([{"face": go_face, "key": "Enter", "text": "수조 보러 가기"},
                            {"face": "listen", "key": "말 쓰기", "text": "더 이야기하기"}], Y(662), t)
        else:
            q_end = draw_fitted("오늘 무슨 일 있었어?", session_tone, 30, Y(400), Y(450), accent, shown)  # 노아의 첫 질문도 노아 글씨로
            draw_center(wrap(diary + composing + cursor, F_MID, W - P(240))[-3:], F_MID, q_end + P(14), TEXT)
            draw_hints([{"face": "nod", "key": "Enter", "text": "다 썼어!"}], Y(662), t)
    elif state == "THINK":
        draw_fitted(think_text, session_tone, 34, Y(430), Y(500), accent, shown)
    else:
        draw_fitted(result["message"], session_tone, 36, Y(415), Y(650), TEXT, shown)
        if link.ser is not None:
            draw_hints([{"face": "idle", "key": "돌 내리기", "text": "다 봤어!"}], Y(662), t)
        else:
            draw_hints([{"face": "idle", "key": "Enter", "text": "다 봤어!"}], Y(662), t)

    pygame.display.flip()
    clock.tick(30)

if state == "REACT":
    link.send("STOP")
pygame.quit()
