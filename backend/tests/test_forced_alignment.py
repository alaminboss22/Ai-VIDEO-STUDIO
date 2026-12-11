import io
import sys
import types
import wave

from app.video.forced_alignment import align_wav_transcript


def _wav_bytes():
    stream = io.BytesIO()
    with wave.open(stream, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(bytes([0, 0]) * 16000)
    return stream.getvalue()


def test_forced_alignment_is_opt_in():
    assert align_wav_transcript(_wav_bytes(), "hello world", enabled=False) is None


def test_forced_alignment_returns_acoustic_word_timing(monkeypatch):
    fake = types.ModuleType("whisperx")
    fake.load_audio = lambda _path: object()
    fake.load_align_model = lambda language_code, device: (object(), object())
    fake.align = lambda segments, model, metadata, audio, device, return_char_alignments=False: {
        "segments": [{"words": [
            {"word": "hello", "start": 0.12, "end": 0.48},
            {"word": "world", "start": 0.51, "end": 0.93},
        ]}]}
    monkeypatch.setitem(sys.modules, "whisperx", fake)
    words = align_wav_transcript(_wav_bytes(), "hello world", enabled=True)
    assert words[0] == {"word": "hello", "start_seconds": 0.12,
                        "end_seconds": 0.48, "timing_type": "forced_alignment"}
    assert words[1]["start_seconds"] == 0.51
