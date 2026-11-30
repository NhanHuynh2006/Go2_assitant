# -*- coding: utf-8 -*-
"""formal_vi.py - chuan hoa cau robot phan hoi sang VAN VIET (van phong khoa hoc), ap o khau XUAT (in + loa).

Ly do (nguoi dung 30/11/2026): robot tung noi kieu van noi ("Đi thẳng nè!", "Dạ tới đó liền!", "Mình mất cảm biến...").
Cau trong robot_ros.py (ma DONG BANG, co kiem hash) khong sua duoc tai cho -> loc o day; LLM cung sinh cau van noi -> loc luon.
Dung: from formal_vi import formalize; say = formalize(say)
"""
import re

# Cau co dinh -> cau van viet (so khop sau khi bo khoang trang dau/cuoi)
_EXACT = {
    "Chào bạn! Gâu gâu!": "Xin chào.",
    "Cái đó mình chưa làm được á, xin lỗi nha!": "Hệ thống chưa hỗ trợ thao tác này.",
    "Dạ, đứng dậy nè!": "Robot đứng dậy.",
    "Dừng liền!": "Đã dừng.",
    "Lùi lại nè!": "Robot lùi lại.",
    "Ok!": "Đã nhận lệnh.",
    "Ok, nằm xuống nghỉ nè.": "Robot nằm xuống.",
    "Sang phải nè!": "Robot di chuyển sang phải.",
    "Sang trái nè!": "Robot di chuyển sang trái.",
    "Thương bạn nhiều!": "Đã thực hiện động tác trái tim.",
    "Đi thẳng nè!": "Robot đi thẳng.",
    "Đổi điệu liền!": "Đã đổi động tác.",
    "Dạ làm liền nè!": "Đã nhận lệnh, đang thực hiện.",
    "Dạ tới đó liền!": "Robot đang di chuyển tới vị trí đã chọn.",
    "Dạ!": "Sẵn sàng.",
    "Dạ?": "Sẵn sàng.",
    "Mình chưa kết nối được bộ não, bạn thử lại nhé?": "Chưa kết nối được mô hình ngôn ngữ. Vui lòng thử lại.",
    "Có vật cản, mình đi vòng qua nha.": "Phát hiện vật cản, robot đi vòng qua.",
    "Có vật cản phía trước, mình dừng lại nha.": "Phát hiện vật cản phía trước, robot dừng lại.",
    "Không có đường vòng, mình dừng lại nha.": "Không tìm được đường vòng, robot dừng lại.",
    "Mình mất cảm biến, dừng lại cho an toàn.": "Mất tín hiệu cảm biến, robot dừng lại để đảm bảo an toàn.",
}
# Mau co tham so (thu tu quan trong)
_PATTERNS = [
    (r"^Mình không tới được (.+?) được rồi\.?$", r"Robot không thể tới \1."),
    (r"^Mình đi theo (.+?) nè\.?$", r"Robot đang đi theo \1."),
    (r"^Xoay ([\d.,]+) vòng nè, chóng mặt luôn!$", r"Robot xoay \1 vòng."),
    (r"^Xoay (trái|phải) ([\d.,]+) độ!$", r"Robot xoay \1 \2 độ."),
    (r"^Dạ, nhớ rồi: đây là (.+?)\.?$", r"Đã lưu vị trí hiện tại với tên “\1”."),
    (r"^Dạ, (?:tới|ra) chỗ (.+?)!$", r"Robot di chuyển tới vị trí của \1."),
    (r"^Dạ, (?:tới|ra) (.+?)!$", r"Robot di chuyển tới \1."),
    (r"^Dạ, đi theo (.+?)!$", r"Robot đi theo \1."),
    (r"^Dạ, (.+?) hay cả hai ạ\?$", r"Vui lòng chọn: \1 hay cả hai?"),
    (r"^Dạ, (.+?) ạ\?$", r"Vui lòng chọn: \1?"),
    (r"^Trong nhà mình không thấy (.+?) ạ\. Mình biết:", r"Không tìm thấy \1. Các đối tượng đã biết:"),
    (r"^Mình đi được tới (\d+) chỗ:", r"Các vị trí có thể tới (\1):"),
    (r"^(.+?) đổi chỗ nè!$", r"\1 đổi vị trí cho nhau."),
]
_PARTICLE = re.compile(r"\s*,?\s*\b(?:nè|nha|nhé|nhá|hen|á|ạ|luôn)\b(?=\s*[.!?,…]|\s*$)", re.IGNORECASE)


def formalize(text):
    """Cau van noi -> van viet. Khong doi y nghia; cau da trang trong thi giu nguyen."""
    if not text:
        return text
    t = str(text).strip()
    if t in _EXACT:
        return _EXACT[t]
    for pat, rep in _PATTERNS:
        if re.search(pat, t):
            t = re.sub(pat, rep, t)
            break
    t = re.sub(r"^(?:Dạ|Vâng|Ok|OK|Oke)\s*[,!.]?\s*", "", t)          # mo dau khau ngu
    t = _PARTICLE.sub("", t)                                          # tieu tu cuoi cau
    t = re.sub(r"\bliền\b", "ngay", t)
    t = re.sub(r"(^|[.!?]\s+)Mình\b", r"\1Robot", t)
    t = re.sub(r"\bmình\b", "robot", t)
    t = re.sub(r"\bGâu gâu!?", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"\s+([.!?,])", r"\1", t)
    t = re.sub(r"!+$", ".", t)                                        # van viet: khong cham than
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t or str(text).strip()


if __name__ == "__main__":
    for s in ["Đi thẳng nè!", "Dạ tới đó liền!", "Mình mất cảm biến, dừng lại cho an toàn.", "Mình không tới được bếp được rồi.",
              "Dạ, tới phòng khách!", "Xoay 2 vòng nè, chóng mặt luôn!", "Dạ, con 1 hay cả hai ạ?", "Mình đi theo con 2 nè.",
              "Tới bếp liền nha!", "Robot đang ở gần bếp.", "Dạ, nhớ rồi: đây là góc đọc sách."]:
        print("%-45s -> %s" % (s, formalize(s)))
