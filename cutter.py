"""
FFmpeg-based video cutter.
Takes cut list (start, end) and produces a trimmed video.
"""
import subprocess
import os
import json
import random

def run_ffmpeg(cmd, desc="FFmpeg"):
    print(f"  Running: {desc}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  ❌ {desc} failed:")
        print(result.stderr[-500:])
        return False
    print(f"  ✅ {desc}")
    return True

def generate_cut_list(cuts, total_duration, padding=0.15):
    """
    Given a list of cuts (start, end), generate a list of [start, end] segments to KEEP.
    padding: add small silence gap between kept segments.
    """
    if not cuts:
        return [[0, total_duration]]

    # Sort by start time
    cuts = sorted(cuts, key=lambda x: x["start"])
    kept = []
    cursor = 0.0

    for cut in cuts:
        # Keep everything before this cut
        if cut["start"] > cursor + padding:
            kept.append([cursor, cut["start"] - padding])
        cursor = cut["end"] + padding

    # Keep after last cut
    if cursor < total_duration - padding:
        kept.append([cursor, total_duration])

    return kept

def cuts_to_ffmpeg_trim(input_path, output_path, kept_segments):
    """
    Use FFmpeg concat with intermediate files for clean cuts.
    kept_segments: list of [start, end] floats
    """
    temp_dir = os.path.dirname(output_path) + "/.temp_cuts"
    os.makedirs(temp_dir, exist_ok=True)

    temp_files = []
    for i, (s, e) in enumerate(kept_segments):
        tfile = f"{temp_dir}/seg_{i:04d}.mp4"
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(s), "-to", str(e),
            "-i", input_path,
            "-c:v", "libx264", "-crf", "18",
            "-c:a", "aac",
            "-avoid_negative_ts", "make_zero",
            tfile
        ]
        if not run_ffmpeg(cmd, f"Trim segment {i+1}/{len(kept_segments)}"):
            return False
        temp_files.append(tfile)

    # Write concat list
    list_file = f"{temp_dir}/list.txt"
    with open(list_file, "w") as f:
        for tf in temp_files:
            f.write(f"file '{tf}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c:v", "libx264", "-crf", "18",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]
    ok = run_ffmpeg(cmd, "Concatenating segments")
    
    # Cleanup temp
    for tf in temp_files:
        os.remove(tf)
    os.remove(list_file)
    os.rmdir(temp_dir)
    
    return ok

def cut_video(input_path, output_path, cuts, total_duration, padding=0.15):
    """
    Main entry point: cut video by removing filler/pause segments.
    """
    kept_segments = generate_cut_list(cuts, total_duration, padding)
    print(f"  Keeping {len(kept_segments)} segments")
    for i, (s, e) in enumerate(kept_segments):
        print(f"    Segment {i+1}: {s:.2f}s → {e:.2f}s (duration: {e-s:.1f}s)")
    return cuts_to_ffmpeg_trim(input_path, output_path, kept_segments)

def add_thumbnail_intro(thumbnail_path, video_path, output_path, duration=3.0):
    """Add a still image as intro before the video."""
    temp_dir = os.path.dirname(output_path) + "/.temp_thumb"
    os.makedirs(temp_dir, exist_ok=True)
    
    intro_file = f"{temp_dir}/intro.mp4"
    
    # Create intro from thumbnail
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", thumbnail_path,
        "-t", str(duration),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
        "-r", "30",
        "-c:v", "libx264", "-preset", "fast",
        "-pix_fmt", "yuv420p",
        intro_file
    ]
    if not run_ffmpeg(cmd, "Creating thumbnail intro"):
        return False
    
    # Concatenate intro + video
    list_file = f"{temp_dir}/list.txt"
    with open(list_file, "w") as f:
        f.write(f"file '{intro_file}'\n")
        f.write(f"file '{video_path}'\n")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c:v", "libx264", "-crf", "18",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]
    ok = run_ffmpeg(cmd, "Adding thumbnail intro")
    
    os.remove(intro_file)
    os.remove(list_file)
    os.rmdir(temp_dir)
    return ok

def append_video(base_video, append_video, output_path):
    """Append a video to the end of another video."""
    temp_dir = os.path.dirname(output_path) + "/.temp_append"
    os.makedirs(temp_dir, exist_ok=True)
    
    list_file = f"{temp_dir}/list.txt"
    with open(list_file, "w") as f:
        f.write(f"file '{base_video}'\n")
        f.write(f"file '{append_video}'\n")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c:v", "libx264", "-crf", "18",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]
    ok = run_ffmpeg(cmd, "Appending video")
    
    os.remove(list_file)
    os.rmdir(temp_dir)
    return ok

def get_duration(filepath):
    """Get video duration in seconds."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        filepath
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return float(result.stdout.strip())
    except:
        return 0