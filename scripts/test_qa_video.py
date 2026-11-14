"""Chạy pipeline cho video mẫu và kiểm thử tính năng Hỏi đáp (Q&A / Chat) có trích dẫn bằng chứng."""

import json
import time
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8000"
VIDEO_PATH = r"D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data\raw\vietnamese_daily_scrum_3.mp4"


def ask_chat(meeting_id: str, question: str):
    """Gửi câu hỏi tới API hỏi đáp và in kết quả câu trả lời cùng trích dẫn."""
    print(f"\n==================================================")
    print(f"❓ CÂU HỎI: \"{question}\"")
    print(f"==================================================")
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/chat",
        data=json.dumps({"question": question, "limit": 6}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency = time.time() - t0
        print(f"⏱️ Thời gian phản hồi: {latency:.2f}s")
        print(f"💡 CÂU TRẢ LỜI:\n{data.get('answer')}")
        citations = data.get("citations", [])
        print(f"\n📌 NGUỒN DẪN CHỨNG ({len(citations)} trích dẫn):")
        for idx, c in enumerate(citations, 1):
            source_ids = c.get("sourceIds") or c.get("source_ids", [])
            quote = c.get("quote", "")
            start = c.get("startTime") if c.get("startTime") is not None else c.get("start_time", 0.0)
            end = c.get("endTime") if c.get("endTime") is not None else c.get("end_time", 0.0)
            score = c.get("score", 0.0)
            print(f"   [{idx}] [{start:.1f}s - {end:.1f}s] (ID: {', '.join(source_ids)}, Score: {score:.2f})")
            print(f"       \"{quote}\"")
        return data
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        print(f"❌ Lỗi HTTP {e.code}: {body}")
        return None
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        return None


def main():
    print(f"1. Đọc video kiểm thử: {VIDEO_PATH}")
    with open(VIDEO_PATH, "rb") as f:
        file_bytes = f.read()
    print(f"   Dung lượng file: {len(file_bytes)/1024/1024:.2f} MB")

    # 1. Tạo cuộc họp
    print("\n2. Khởi tạo cuộc họp...")
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings",
        data=json.dumps({
            "title": "Test Q&A - Daily Scrum Video 3",
            "anchorDatetime": "2026-11-14T10:00:00Z",
            "operationalMode": "HYBRID_AUDIT"
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        meeting = json.loads(resp.read().decode("utf-8"))
    meeting_id = meeting["meetingId"]
    print(f"   Đã tạo meeting_id: {meeting_id}")

    # 2. Upload video
    print("\n3. Tải tệp âm thanh/video lên...")
    t0 = time.time()
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
        data=file_bytes,
        headers={
            "x-filename": "vietnamese_daily_scrum_3.mp4",
            "content-type": "video/mp4"
        },
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        asset = json.loads(resp.read().decode("utf-8"))
    print(f"   Upload thành công trong {time.time()-t0:.2f}s: asset_id = {asset['assetId']}")

    # 3. Kích hoạt pipeline
    print("\n4. Điều phối pipeline xử lý cuộc họp...")
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline",
        data=b"",
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        dispatch = json.loads(resp.read().decode("utf-8"))
    print(f"   Pipeline đã kích hoạt: revision = {dispatch.get('revision')}")

    # 4. Chờ pipeline hoàn tất
    print("\n5. Đang xử lý audio (ASR, Diarization, Alignment, Summary)...")
    start_time = time.time()
    status = "PENDING"
    while time.time() - start_time < 300:
        time.sleep(4)
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}") as resp:
                current = json.loads(resp.read().decode("utf-8"))
            status = current["status"]
            print(f"   [{time.time()-start_time:.1f}s] Trạng thái: {status}")
            if status in ("VERIFIED_READY", "FAILED"):
                break
        except Exception as e:
            print(f"   Lỗi kiểm tra tiến độ: {e}")

    if status != "VERIFIED_READY":
        print(f"\n❌ Pipeline kết thúc không thành công: {status}")
        return

    print(f"\n🎉 Xử lý video hoàn tất thành công trong {time.time()-start_time:.1f}s!")

    # 5. Kiểm tra dữ liệu transcript & summary đã sinh
    with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/transcript") as resp:
        transcript = json.loads(resp.read().decode("utf-8"))
    utterances = transcript.get("utterances", [])
    print(f"\n📊 Thống kê bản ghi:")
    print(f"   - Số lượt phát biểu: {len(utterances)}")
    print(f"   - Mẫu phát biểu đầu tiên:")
    for u in utterances[:3]:
        print(f"     [{u.get('startTime'):.1f}s - {u.get('endTime'):.1f}s] {u.get('speakerLabel')}: {u.get('text')}")

    # 6. Kiểm thử tính năng hỏi đáp (Q&A)
    print("\n" + "#"*60)
    print("### TIẾN HÀNH KIỂM THỬ TÍNH NĂNG HỎI ĐÁP (Q&A TEST SUITE)")
    print("#"*60)

    # Test 0: Câu hỏi chào hỏi xã giao (Kiểm chứng Intent Router)
    ask_chat(meeting_id, "hi")
    ask_chat(meeting_id, "Xin chào bạn nhé")

    # Test 1: Câu hỏi về nội dung tổng quan cuộc họp
    ask_chat(meeting_id, "Cuộc họp hôm nay bàn về những nội dung gì?")

    # Test 2: Câu hỏi về tiến độ công việc hoặc vấn đề kỹ thuật
    ask_chat(meeting_id, "Có vướng mắc hoặc khó khăn gì được nhắc tới không?")

    # Test 3: Câu hỏi về đầu việc cần làm (action items)
    ask_chat(meeting_id, "Ai được giao việc gì hoặc cần làm gì tiếp theo?")

    # Test 4: Câu hỏi không có trong bản ghi để kiểm chứng cơ chế chống ảo giác
    ask_chat(meeting_id, "Chi phí thuê văn phòng tháng này là bao nhiêu?")


if __name__ == "__main__":
    main()
