"""Phân loại ý định (Intent Classifier) cho giao diện Hỏi đáp cuộc họp.

Xử lý các trường hợp xã giao (chitchat/greetings/help) tách biệt với câu hỏi
truy vấn dữ liệu cuộc họp để tránh báo lỗi "không tìm thấy thông tin" vô lý.
"""

from __future__ import annotations

import re

GREETING_PATTERNS = [
    r"^(hi|hello|helo|hey|hế lô|alo|hê sờ lô)(\s+(bot|bạn|cậu|ad|ơi|nha|nhé|mọi người|cả nhà))*[\s!.]*$",
    r"^(xin\s+)?chào(\s+(bạn|mọi người|cả nhà|bot|trợ lý|em|ad|nhé|nha|ạ|ơi))*[\s!.]*$",
    r"^(good morning|good afternoon|good evening)[\s!.]*$",
    r"^(bạn là ai|bạn tên gì|bạn có thể làm gì|bạn có thể giúp gì|bạn giúp được gì|hướng dẫn|help|trợ giúp)[\s!?.]*$",
]

GREETING_RESPONSE = (
    "Xin chào! Tôi là trợ lý AI ghi chép và phân tích cuộc họp. "
    "Bạn có thể đặt bất kỳ câu hỏi nào về nội dung, tiến độ, người phụ trách, "
    "rủi ro hoặc các quyết định đã thống nhất trong cuộc họp này. "
    "Tôi sẽ trả lời kèm nguồn trích dẫn và mốc thời gian âm thanh tương ứng!"
)


def is_greeting_or_chitchat(query: str) -> bool:
    """Kiểm tra xem câu hỏi có phải là lời chào hỏi xã giao hay không."""
    normalized = query.strip().casefold()
    if not normalized:
        return True
    for pattern in GREETING_PATTERNS:
        if re.search(pattern, normalized):
            return True
    return False
