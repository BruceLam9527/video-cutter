"""
Video Cutter + Shorts Maker - Streamlit app
Tab 1: Auto-cut filler words + dead air
Tab 2: Find best 60s highlight → 9:16 crop + subtitles
"""
import streamlit as st
import os

st.set_page_config(page_title="布sir 剪片工具", page_icon="🎬", layout="wide")

tab1, tab2 = st.tabs(["✂️ 自動剪片", "📱 製作 Shorts"])

# ============================================================
# TAB 1: Auto-cut filler words + dead air
# ============================================================
with tab1:
    from transcriber import transcribe, detect_fillers, merge_overlapping_cuts, get_model
    from cutter import cut_video, add_thumbnail_intro, append_video
    from config import FILLERS, PAUSE_THRESHOLD

    st.markdown("## ✂️ AI 自動剪片工具")
    st.caption("上傳原片 → AI 自動偵測填充詞（呃、啊、嗯、um...） → FFmpeg 自動剪走 → 下載")

    if "cuts" not in st.session_state:
        st.session_state["cuts"] = []
    if "segments" not in st.session_state:
        st.session_state["segments"] = []
    if "video_duration" not in st.session_state:
        st.session_state["video_duration"] = 0
    if "raw_path" not in st.session_state:
        st.session_state["raw_path"] = None
    if "transcribed" not in st.session_state:
        st.session_state["transcribed"] = False

    with st.sidebar:
        st.header("⚙️ 設定")
        pause_thresh = st.slider("停頓閾值（秒）", 0.5, 5.0, PAUSE_THRESHOLD, 0.1)
        padding = st.slider("剪裁間隔（秒）", 0.0, 1.0, 0.15, 0.05)
        st.divider()
        st.markdown("**填充詞清單**（可用廣東話）")
        filler_str = st.text_area(
            "自訂填充詞（每行一個）",
            value="\n".join(FILLERS),
            height=200,
        )
        custom_fillers = [f.strip() for f in filler_str.strip().split("\n") if f.strip()]

    uploaded = st.file_uploader(
        "📤 上傳原片（MP4 / MOV / AVI）",
        type=["mp4", "mov", "avi", "mkv"],
    )

    if uploaded:
        st.audio(uploaded, start_time=0)

    st.markdown("---")
    if uploaded and not st.session_state.get("transcribed"):
        if st.button("🎯 開始分析（Whisper 轉譯）", type="primary"):
            with st.spinner("正在轉譯..."):
                os.makedirs("uploads", exist_ok=True)
                raw_path = os.path.join("uploads", uploaded.name)
                with open(raw_path, "wb") as f:
                    f.write(uploaded.getbuffer())
                st.session_state["raw_path"] = raw_path

                model = get_model()
                segments, duration = transcribe(raw_path, model=model)
                st.session_state["video_duration"] = duration
                st.session_state["segments"] = segments

                cuts = detect_fillers(segments, custom_fillers, pause_thresh)
                cuts = merge_overlapping_cuts(cuts, padding=padding)
                st.session_state["cuts"] = cuts
                st.session_state["transcribed"] = True
                st.rerun()

    if st.session_state.get("transcribed"):
        st.markdown("### ✂️ 剪輯預覽")
        total_cut = sum(c["end"] - c["start"] for c in st.session_state["cuts"])
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("原片時長", f"{st.session_state['video_duration']:.1f}s")
        col2.metric("剪走片段", len(st.session_state["cuts"]))
        col3.metric("剪走總時長", f"{total_cut:.1f}s")
        col4.metric("預計輸出", f"{st.session_state['video_duration'] - total_cut:.1f}s")

        cuts_sorted = sorted(st.session_state["cuts"], key=lambda x: x["start"])
        kept = []
        cursor = 0.0
        for c in cuts_sorted:
            if c["start"] > cursor:
                kept.append([cursor, c["start"]])
            cursor = c["end"]
        if cursor < st.session_state["video_duration"]:
            kept.append([cursor, st.session_state["video_duration"]])

        st.markdown("**保留段落：**")
        for i, (s, e) in enumerate(kept):
            bar_w = int((e - s) / st.session_state["video_duration"] * 100)
            st.markdown(f"段落 {i+1}: {s:.1f}s → {e:.1f}s │ {'█' * bar_w} │ {e-s:.1f}s")

        st.markdown("**剪走段落：**")
        for i, c in enumerate(st.session_state["cuts"]):
            icon = "🔇" if c["type"] == "pause" else "呃"
            st.markdown(f"{icon} 剪掉 {i+1}: {c['start']:.2f}s → {c['end']:.2f}s │ {c['type']} │ {c['end']-c['start']:.2f}s")

        st.markdown("---")
        st.markdown("### 🖼️ 封面圖（可選）")
        thumb_file = st.file_uploader("上傳封面圖（JPG / PNG）", type=["jpg", "jpeg", "png"], key="thumb_file")
        thumb_duration = st.slider("封面停留秒數", 1, 10, 3)

        st.markdown("---")
        col_gen, col_reset = st.columns(2)
        output_name = st.text_input("輸出檔名", value="cut_output.mp4")

        if col_gen.button("🚀 開始剪片", type="primary"):
            raw = st.session_state["raw_path"]
            out_dir = "uploads"
            os.makedirs(out_dir, exist_ok=True)
            temp_output = os.path.join(out_dir, "temp_cleaned.mp4")

            with st.spinner("正在剪片..."):
                ok = cut_video(raw, temp_output, st.session_state["cuts"], st.session_state["video_duration"], padding=padding)

            if not ok:
                st.error("剪片失敗")
            else:
                final_output = os.path.join(out_dir, output_name)
                current = temp_output

                if thumb_file:
                    with st.spinner("正在加封面..."):
                        thumb_path = os.path.join(out_dir, "thumb.jpg")
                        with open(thumb_path, "wb") as f:
                            f.write(thumb_file.getbuffer())
                        ok2 = add_thumbnail_intro(thumb_path, current, final_output, thumb_duration)
                        if ok2:
                            current = final_output
                        else:
                            current = temp_output

                st.success("✅ 剪片完成！")
                with open(current, "rb") as f:
                    st.download_button("📥 下載最終影片", f, file_name=output_name, mime="video/mp4")

        if col_reset.button("🔄 重新上傳"):
            for k in ["cuts", "segments", "video_duration", "raw_path", "transcribed"]:
                st.session_state.pop(k, None)
            st.rerun()


# ============================================================
# TAB 2: Shorts Maker
# ============================================================
with tab2:
    from shorts_maker import make_short, find_best_segment, crop_to_9x16, add_subtitles

    st.markdown("## 📱 製作 Shorts（9:16 豎屏 + 自動字幕）")
    st.caption("自動搵出最佳段落 → 裁剪成 9:16 豎屏 → AI 生成字幕 → 輸出 60 秒 Shorts")

    if "shorts_raw_path" not in st.session_state:
        st.session_state["shorts_raw_path"] = None
    if "shorts_segments" not in st.session_state:
        st.session_state["shorts_segments"] = []

    uploaded2 = st.file_uploader(
        "📤 上傳原片（MP4）",
        type=["mp4", "mov", "avi", "mkv"],
        key="shorts_upload"
    )

    duration_target = st.slider("🎯 片段時長（秒）", 15, 120, 60, key="duration_slider")

    if uploaded2 and not st.session_state.get("shorts_transcribed"):
        if st.button("🎯 開始分析", type="primary", key="analyze_shorts"):
            with st.spinner("正在轉譯..."):
                os.makedirs("uploads", exist_ok=True)
                raw_path = os.path.join("uploads", f"shorts_raw_{uploaded2.name}")
                with open(raw_path, "wb") as f:
                    f.write(uploaded2.getbuffer())

                from transcriber import get_model, transcribe
                model = get_model()
                segments, video_duration = transcribe(raw_path, model=model)

                st.session_state["shorts_raw_path"] = raw_path
                st.session_state["shorts_segments"] = segments
                st.session_state["shorts_duration"] = video_duration
                st.session_state["shorts_transcribed"] = True
                st.rerun()

    if st.session_state.get("shorts_transcribed"):
        segments = st.session_state["shorts_segments"]
        raw_path = st.session_state["shorts_raw_path"]
        total_dur = st.session_state.get("shorts_duration", 0)

        start_t, end_t = find_best_segment(segments, duration_target)

        col1, col2 = st.columns(2)
        col1.metric("原片總長", f"{total_dur:.1f}s")
        col2.metric("精選段落", f"{start_t:.1f}s → {end_t:.1f}s" if start_t else "未找到")

        st.info(f"🎯 將自動裁剪：{start_t:.1f}s - {end_t:.1f}s（{duration_target}秒），並轉為 9:16 豎屏 + 自動字幕")

        if st.button("🚀 製作 Shorts", type="primary", key="make_shorts"):
            os.makedirs("uploads", exist_ok=True)
            out_path = os.path.join("uploads", "shorts_output.mp4")

            with st.spinner("剪片 + Crop + 加字幕中..."):
                ok = make_short(raw_path, out_path, segments, duration_target)

            if ok and os.path.exists(out_path):
                st.success("✅ Shorts 完成！")
                with open(out_path, "rb") as f:
                    st.download_button("📥 下載 Shorts", f, file_name="shorts_output.mp4", mime="video/mp4")
            else:
                st.error("❌ 製作失敗，請確認片源格式正確")

        if st.button("🔄 重新上傳", key="reset_shorts"):
            for k in ["shorts_raw_path", "shorts_segments", "shorts_duration", "shorts_transcribed"]:
                st.session_state.pop(k, None)
            st.rerun()