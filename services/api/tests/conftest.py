"""Unit test dùng profile offline rõ ràng, không gọi model trên máy phát triển."""
import os

os.environ["AI_MODE"] = "local"
os.environ["ASR_LOCAL_PROVIDER"] = "faster_whisper"
os.environ["DIARIZATION_LOCAL_PROVIDER"] = "energy"
os.environ["LLM_LOCAL_PROVIDER"] = "heuristic"
