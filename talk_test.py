# 대화형 노아 시험: 사용자 답을 미리 정해 두고, 노아가 마무리할 때까지 대화를 이어 간다.
# emotion.py와 같은 폴더에서 python talk_test.py 로 실행한다.
import time

from emotion import talk

MAX_TURNS = 5  # demo.py와 같은 값
READY = "(이제 수조를 보고 싶다고 함)"

cases = [
    # (첫 일기, 돌, 노아가 말을 걸 때마다 차례로 넣을 사용자 답) — 답이 떨어지면 READY
    ("ㅇㅇ", "BLUE",
     ["그냥 아무것도 하기 싫었어", "과제가 너무 많아서 손을 못 대겠어", "응 고마워"]),
    ("오늘 너무 우울해", "BLUE",
     ["친구한테 서운한 말 들었어", "너는 원래 그렇잖아 이러더라", "좀 나아졌어 보여줘"]),
    ("합격했어!!!", "YELLOW",
     ["가고 싶던 동아리! 면접 엄청 떨렸는데", "선배들이 내 포트폴리오 좋다고 했어 ㅎㅎ", "응!"]),
    ("발표 망쳤어. 교수님이 준비 안 했냐고 하셔서 다들 앞에서 얼굴 빨개졌어", "BLUE",
     ["진짜 열심히 준비했거든", "아직… 사실 조원들도 도와주질 않았어", "응 이제 보여줘"]),
    ("다 그만두고 싶어", "BLUE",
     ["그냥 다 지쳤어", "응"]),
]

for first, stone, replies in cases:
    print("=" * 60)
    print(f"({stone}) 사용자: {first}")
    history = [{"role": "user", "text": first}]
    replies = list(replies)
    turns = 0
    while True:
        time.sleep(4.5)  # 무료 한도: 분당 15번. 테스트는 연달아 보내서 일부러 쉬어 간다
        start = time.time()
        res = talk(history, stone, can_ask=turns < MAX_TURNS)
        sec = time.time() - start
        msg = res["message"]
        tag = "대화" if res["type"] == "talk" else "마무리"
        print(f"  [{sec:.1f}초] 노아 {tag} ({res['tone']}): {msg}  ({len(msg)}자)")
        if res["type"] != "talk":
            print("  → 음악:", res.get("music_plan"))
            break
        turns += 1
        history.append({"role": "noa", "text": msg})
        reply = replies.pop(0) if replies else READY
        print(f"  사용자: {reply}")
        history.append({"role": "user", "text": reply})
print("=" * 60)
