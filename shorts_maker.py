"""
Shorts Maker: Find best 60s highlight + 9:16 crop + burn subtitles
"""
import subprocess
import os

def run_ffmpeg(cmd, desc="FFmpeg"):
    print(f"  {desc}...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ❌ {desc} failed: {result.stderr[-300:]}")
        return False
    return True

def find_best_segment(segments, target_duration=60.0):
    """
    Find the best continuous segment of target_duration from segments.
    Strategy: pick segment with highest word-per-second density,
    minimal filler/pause, closest to target_duration.
    """
    if not segments:
        return None, None

    all_words = []
    for seg in segments:
        for w in seg.get("words", []):
            all_words.append(w)

    if not all_words:
        return None, None

    total_words = len(all_words)
    total_words_in_segment = 0
    best_start = 0.0
    best_score = -1

    # Sliding window approach
    window_words = []
    window_start_idx = 0

    for i, w in enumerate(all_words):
        window_words.append(w)

        # Remove words outside our target window
        while window_words and window_words[0]["start"] < w["start"] - target_duration:
            removed = window_words.pop(0)
            window_start_idx += 1

        current_start = window_words[0]["start"]
        current_end = w["end"]
        current_duration = current_end - current_start

        # Only evaluate when we have enough duration
        if current_duration >= target_duration * 0.8:
            # Score = words per second (higher = more engaging)
            score = len(window_words) / current_duration
            if score > best_score:
                best_score = score
                best_start = current_start
                best_end = current_start + target_duration

    return best_start, best_end

def crop_to_9x16(input_path, output_path):
    """
    Crop video to 9:16 (vertical) using center crop.
    Input: assumed landscape or any ratio.
    Target: 720x1280 (9:16 at 720w)
    Strategy: center crop, scale to 720px width, pad to 1280 height.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-vf", (
            "scale=720:-1,"
            "crop=720:1280:0:0,"
            "pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=black,"
            "fps=30"
        ),
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]
    return run_ffmpeg(cmd, "Crop to 9:16")

def add_subtitles(video_path, segments, output_path):
    """
    Burn subtitles into video using FFmpeg drawtext.
    segments: list of {start, end, text} from Whisper
    """
    if not segments:
        # No subtitles, just copy
        cmd = ["ffmpeg", "-y", "-i", video_path, "-c", "copy", output_path]
        return run_ffmpeg(cmd, "Copy (no subtitles)")

    # Build ASS subtitle file
    sub_path = output_path + ".ass"
    with open(sub_path, "w") as f:
        f.write("[Script Info]\n")
        f.write("Title: Generated Subtitles\n")
        f.write("\n[V4+ Styles]\n")
        f.write("Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
        f.write("Style: Default,Arial,24,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n")
        f.write("\n[Events]\n")
        f.write("Format: Layer, Start, End, Style, Text\n")

        for seg in segments:
            start = seg["start"]
            end = seg["end"]
            text = seg.get("text", "").strip().replace("\n", " ").replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
            if not text:
                continue

            # Format timestamps as ASS format (HH:MM:SS.CS)
            def fmt(ts):
                h = int(ts // 3600)
                m = int((ts % 3600) // 60)
                s = int(ts % 60)
                cs = int((ts % 1) * 100)
                return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

            f.write(f"Dialogue: 0,{fmt(start)},{fmt(end)},Default,{text}\\N\n")

        f.write("\n")

    # Apply ASS subtitles
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", f"ass={sub_path}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]
    ok = run_ffmpeg(cmd, "Burn subtitles")
    if os.path.exists(sub_path):
        os.remove(sub_path)
    return ok

def make_short(input_video, output_video, segments, target_duration=60.0):
    """
    Full pipeline: find best segment → crop 9:16 → add subtitles → output
    """
    temp_dir = os.path.dirname(output_video) or "."
    temp_crop = os.path.join(temp_dir, "temp_crop.mp4")

    # Step 1: Find best 60s segment
    start_t, end_t = find_best_segment(segments, target_duration)
    if start_t is None:
        print("  ❌ Could not find any segment")
        return False

    print(f"  Selected segment: {start_t:.1f}s → {end_t:.1f}s")

    # Step 2: Extract segment
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_t), "-to", str(end_t),
        "-i", input_video,
        "-c:v", "libx264", "-crf", "18",
        "-c:a", "aac",
        "-avoid_negative_ts", "make_zero",
        temp_crop
    ]
    if not run_ffmpeg(cmd, f"Extract {target_duration}s segment"):
        return False

    # Step 3: Crop to 9:16
    if not crop_to_9x16(temp_crop, output_video):
        # Fallback: just copy segment if crop fails
        import shutil
        shutil.copy(temp_crop, output_video)

    # Step 4: Add subtitles for this segment
    # Filter segments to only those within [start_t, end_t]
    segment_sub = [s for s in segments if s["start"] >= start_t - 0.5 and s["end"] <= end_t + 0.5]

    temp_with_subs = os.path.join(temp_dir, "temp_with_subs.mp4")
    if add_subtitles(output_video, segment_sub, temp_with_subs):
        import shutil
        shutil.move(temp_with_subs, output_video)

    # Cleanup
    for f in [temp_crop]:
        if os.path.exists(f):
            os.remove(f)

    return True