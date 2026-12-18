# 새 수조 음악 미리 듣기
# 실행: python music_test.py
# 고친 '벅찬' 축하 곡을 3번 새로 지어서 15초씩 들려준다. 실행할 때마다 멜로디가 달라진다.
import os
import random
import time

import pygame

import music

HERE = os.path.dirname(os.path.abspath(__file__))
PICKS = [
    ("벅찬 축하 - 첫 번째", "벅찬"),
    ("벅찬 축하 - 두 번째", "벅찬"),
    ("벅찬 축하 - 세 번째", "벅찬"),
]

pygame.mixer.init()
for i, (label, name) in enumerate(PICKS, 1):
    path = os.path.join(HERE, f"music_test_{i}.wav")
    t = time.time()
    music.make(dict(music.PRESET_DEFAULT[name], preset=name), random.randrange(1 << 30), path)
    print(f"\n▶ {i}번 {label}  (만드는 데 {time.time() - t:.1f}초)")
    pygame.mixer.music.load(path)
    pygame.mixer.music.play()
    time.sleep(15)
    pygame.mixer.music.fadeout(1000)
    time.sleep(1.2)
    pygame.mixer.music.unload()
print("\n끝! 어땠는지 알려줘.")
