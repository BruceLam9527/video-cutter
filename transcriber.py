"""
Whisper transcription with word-level timestamps.
"""
import os
from faster_whisper import WhisperModel

MODEL_SIZE = "medium"  # medium accuracy, reasonable speed

def get_model():
    return WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")

def transcribe(audio_path: str, model=None):
    if model is None:
        model = get_model()

    print(f"Transcribing: {audio_path}")
    segments, info = model.transcribe(
        audio_path,
        word_timestamps=True,
        vad_filter=True,      # voice activity detection - skip silence
        vad_parameters=dict(min_silence_duration_ms=500),
    )

    print(f"Language: {info.language} | Duration: {info.duration:.1f}s")

    results = []
    for seg in segments:
        words_data = []
        if seg.words:
            for w in seg.words:
                words_data.append({
                    "word": w.word.strip(),
                    "start": w.start,
                    "end": w.end,
                    "probability": w.probability,
                })
        results.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text,
            "words": words_data,
        })

    return results, info.duration

def detect_fillers(segments, filler_list, pause_threshold=2.0):
    """
    Returns list of {'start', 'end', 'type'} to cut.
    Types: 'filler', 'pause', 'repeat'
    """
    cuts = []
    all_words = []
    for seg in segments:
        for w in seg.get("words", []):
            all_words.append(w)

    # 1) Filler words
    for w in all_words:
        text = w["word"].lower()
        for f in filler_list:
            if f.lower() in text:
                cuts.append({
                    "start": w["start"],
                    "end": w["end"],
                    "type": "filler",
                    "word": w["word"],
                })
                break

    # 2) Dead air (long pauses between words)
    for i in range(len(all_words) - 1):
        gap = all_words[i+1]["start"] - all_words[i]["end"]
        if gap > pause_threshold:
            cuts.append({
                "start": all_words[i]["end"],
                "end": all_words[i+1]["start"],
                "type": "pause",
                "duration": gap,
            })

    return cuts

def merge_overlapping_cuts(cuts, padding=0.2):
    """Merge overlapping/similar cuts with optional padding."""
    if not cuts:
        return []
    cuts = sorted(cuts, key=lambda x: x["start"])
    merged = [cuts[0]]
    for c in cuts[1:]:
        last = merged[-1]
        # If overlapping or very close
        if c["start"] <= last["end"] + padding:
            last["end"] = max(last["end"], c["end"])
        else:
            merged.append(c)
    return merged