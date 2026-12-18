#include <Adafruit_NeoPixel.h>

// ---------- 핀 번호 (바꾸지 않는다) ----------
const int REED_BLUE   = 2;
const int REED_YELLOW = 3;
const int LED_PIN     = 6;
const int RELAY_PUMP  = 7;
const int RELAY_MIST  = 8;

// ---------- 튜닝할 값 ----------
const int  NUM_LEDS   = 30;              // LED 개수 (실제 스트립 30칸)
const bool RELAY_ON   = LOW;             // 릴레이가 반대로 움직이면 HIGH
const unsigned long FADE_IN_MS  = 3000;  // 빛이 서서히 밝아지는 시간
const unsigned long FADE_OUT_MS = 1500;  // STOP 후 빛이 사라지는 시간
const unsigned long SAFETY_MS   = 30000; // 노트북에서 KEEP(10초마다)이 이 시간 동안 안 오면 자동 종료 (노트북이 꺼진 경우 대비)
const unsigned long DEBOUNCE_MS = 200;   // 돌 감지 흔들림 방지
const unsigned long FRAME_MS    = 20;    // LED를 다시 그리는 간격 (초당 50번)

// 위로: 색 각도 SAD_CENTER ± SAD_RANGE (도) → 하늘색~파랑~보라
const float SAD_CENTER = 228, SAD_RANGE = 38, SAD_SPEED = 0.7;
// 축하: 색 각도 HAPPY_CENTER ± HAPPY_RANGE (도) → 금빛~주황
const float HAPPY_CENTER = 34, HAPPY_RANGE = 22, HAPPY_SPEED = 3.2;

Adafruit_NeoPixel strip(NUM_LEDS, LED_PIN, NEO_GRB + NEO_KHZ800);

// 0 = 꺼짐, 1 = 연출 중, 2 = 꺼지는 중
int showState = 0;
bool sadMode = true;
unsigned long showStart = 0, stopStart = 0, lastDraw = 0;
unsigned long lastPing = 0;           // 노트북에서 PLAY나 KEEP이 마지막으로 온 시각
unsigned long sparkleEnd[NUM_LEDS];   // 각 LED의 반짝임이 끝나는 시각
bool sparkleWhite[NUM_LEDS];          // 반짝임 색: true = 흰색, false = 분홍

String lastStone = "NONE";
String candidate = "NONE";
unsigned long candidateSince = 0;
String inbuf = "";

uint16_t hueFromDegree(float deg) {   // 0~360도 → 라이브러리용 0~65535
  while (deg < 0) deg += 360;
  while (deg >= 360) deg -= 360;
  return (uint16_t)(deg / 360.0 * 65535.0);
}

void fillAll(uint32_t color) {
  for (int i = 0; i < NUM_LEDS; i++) strip.setPixelColor(i, color);
  strip.show();
}

void setRelays(bool on) {
  digitalWrite(RELAY_PUMP, on ? RELAY_ON : !RELAY_ON);
  digitalWrite(RELAY_MIST, on ? RELAY_ON : !RELAY_ON);
}

void startShow(bool sad) {
  sadMode = sad;
  showState = 1;
  showStart = millis();
  lastPing = millis();
  for (int i = 0; i < NUM_LEDS; i++) sparkleEnd[i] = 0;
  setRelays(true);
}

void stopShow() {
  if (showState != 1) return;
  showState = 2;          // 빛은 FADE_OUT_MS 동안 서서히 꺼진다
  stopStart = millis();
  setRelays(false);       // 펌프와 안개는 바로 끈다
}

// 연출 한 장면 그리기. level = 전체 밝기 (0.0 ~ 1.0)
void drawShow(float level) {
  unsigned long now = millis();
  float sec = (now - showStart) / 1000.0;
  for (int i = 0; i < NUM_LEDS; i++) {
    uint32_t c;
    if (sadMode) {
      // 위로: 색이 천천히 흐르고, 숨 쉬듯 밝아졌다 어두워진다
      float deg = SAD_CENTER + SAD_RANGE * sin(i * 0.32 - sec * SAD_SPEED);
      float breathe = 0.75 + 0.25 * sin(sec * 1.1);
      c = strip.ColorHSV(hueFromDegree(deg), 240, (uint8_t)(200 * breathe * level));
    } else {
      // 축하: 색이 빠르게 흐르고, 가끔 흰색·분홍으로 반짝인다
      if (now >= sparkleEnd[i] && random(1000) < 8) {
        sparkleEnd[i] = now + 120;
        sparkleWhite[i] = random(2);
      }
      if (now < sparkleEnd[i]) {
        uint8_t v = (uint8_t)(255 * level);
        c = sparkleWhite[i] ? strip.Color(v, v, v) : strip.ColorHSV(hueFromDegree(335), 170, v);
      } else {
        float deg = HAPPY_CENTER + HAPPY_RANGE * sin(i * 0.55 + sec * HAPPY_SPEED);
        c = strip.ColorHSV(hueFromDegree(deg), 255, (uint8_t)(255 * level));
      }
    }
    strip.setPixelColor(i, strip.gamma32(c));
  }
  strip.show();
}

String readStone() {
  if (digitalRead(REED_BLUE) == LOW)   return "BLUE";
  if (digitalRead(REED_YELLOW) == LOW) return "YELLOW";
  return "NONE";
}

void handleCommand(String cmd) {
  cmd.trim();
  if (cmd == "PLAY:SAD")        startShow(true);
  else if (cmd == "PLAY:HAPPY") startShow(false);
  else if (cmd == "STOP")       stopShow();
  else if (cmd == "KEEP")       lastPing = millis();   // 연출 계속 중 (관람객이 돌을 내릴 때까지)
}

void setup() {
  Serial.begin(9600);
  pinMode(REED_BLUE, INPUT_PULLUP);
  pinMode(REED_YELLOW, INPUT_PULLUP);
  pinMode(RELAY_PUMP, OUTPUT);
  pinMode(RELAY_MIST, OUTPUT);
  setRelays(false);
  strip.begin();
  strip.setBrightness(40);   // 아두이노 USB 전기로 켤 때는 40. 어댑터로 LED 전기를 넣으면 160으로
  fillAll(0);
  randomSeed(analogRead(A0));
  Serial.println("READY");
}

void loop() {
  // 1) 노트북에서 온 명령 읽기 (한 줄씩)
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { handleCommand(inbuf); inbuf = ""; }
    else inbuf += c;
  }

  // 2) 돌 감지: 상태가 200ms 이상 유지될 때만 바뀐 것으로 인정
  String now = readStone();
  if (now != candidate) { candidate = now; candidateSince = millis(); }
  if (candidate != lastStone && millis() - candidateSince > DEBOUNCE_MS) {
    lastStone = candidate;
    Serial.print("STONE:");
    Serial.println(lastStone);
  }

  // 3) 연출: 20ms마다 한 장면씩 그린다
  if (showState != 0 && millis() - lastDraw >= FRAME_MS) {
    lastDraw = millis();
    unsigned long t = millis() - showStart;
    if (showState == 1) {
      float level = (t >= FADE_IN_MS) ? 1.0 : (float)t / FADE_IN_MS;
      drawShow(level);
      if (millis() - lastPing > SAFETY_MS) stopShow();
    } else {
      unsigned long s = millis() - stopStart;
      if (s >= FADE_OUT_MS) { showState = 0; fillAll(0); }
      else drawShow(1.0 - (float)s / FADE_OUT_MS);
    }
  }
}
