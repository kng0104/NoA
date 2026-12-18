# 아두이노와 한 줄씩 메시지를 주고받는다 (가이드 5단계 serial_link.py + 포트 자동 찾기)
# 아두이노가 없으면 출력만 하고, 프로그램은 키보드(F1/F2)로 계속 돌아간다.
import time

import serial
from serial.tools import list_ports


def find_arduino_port():
    """연결된 포트 중 아두이노로 보이는 것을 찾는다. 없으면 None."""
    for p in list_ports.comports():
        desc = (p.description or "") + " " + (p.manufacturer or "")
        if any(word in desc for word in ("Arduino", "CH340", "CH341", "USB-SERIAL", "USB Serial")):
            return p.device
    return None


class ArduinoLink:
    def __init__(self, port=None, baud=9600):
        self.buf = ""
        self.ser = None
        port = port or find_arduino_port()
        if port is None:
            print("아두이노를 찾지 못했습니다. 키보드로 실행합니다 (F1=파란 돌, F2=노란 돌)")
            return
        try:
            self.ser = serial.Serial(port, baud, timeout=0)
            time.sleep(2)  # 포트를 열면 아두이노가 재부팅되므로 기다린다
            print("아두이노 연결됨:", port)
        except serial.SerialException as e:
            print("아두이노 연결 실패, 키보드로 실행합니다 (시리얼 모니터가 켜져 있으면 닫으세요):", e)

    def read_lines(self):
        """새로 도착한 완성된 줄들을 리스트로 돌려준다."""
        if not self.ser:
            return []
        try:
            waiting = self.ser.in_waiting
            if waiting:
                self.buf += self.ser.read(waiting).decode(errors="ignore")
        except serial.SerialException as e:  # 도중에 케이블이 빠진 경우
            print("아두이노 연결이 끊겼습니다:", e)
            self.ser = None
            return []
        *lines, self.buf = self.buf.split("\n")
        return [line.strip() for line in lines if line.strip()]

    def send(self, cmd, quiet=False):
        if not quiet:  # 연출 중 10초마다 보내는 KEEP은 cmd 창을 어지럽히지 않게 찍지 않는다
            print("아두이노로 보냄:", cmd)
        if self.ser:
            try:
                self.ser.write((cmd + "\n").encode())
            except serial.SerialException as e:
                print("보내기 실패:", e)
                self.ser = None
