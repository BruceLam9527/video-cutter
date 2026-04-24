# 🎬 AI 自動剪片工具

上傳原片 → AI 自動偵測填充詞（呃、啊、嗯、um...） → FFmpeg 自動剪走 → 下載

## 功能

### Tab 1: ✂️ 自動剪片
- ✅ 自動偵測口語填充詞（呃、啊、嗯、um、uh...）
- ✅ 自動偵測 Dead Air（長停頓 > 2秒）
- ✅ 手動新增 / 刪除剪輯段
- ✅ 上傳封面圖自動加入片頭
- ✅ 追加其他已製作的片段（課程視頻等）
- ✅ 直接下載 MP4

### Tab 2: 📱 製作 Shorts
- ✅ 自動分析原片，搵出說話密度最高、最精彩嘅 60 秒
- ✅ 自動裁剪成 9:16 豎屏（適合 TikTok / IG Reels / YouTube Shorts）
- ✅ Whisper AI 自動生成時間軸字幕
- ✅ FFmpeg 直接燒錄字幕，輸出即用

## 技術棧

- **前端**: Streamlit
- **語音分析**: Whisper (faster-whisper)
- **影片處理**: FFmpeg
- **部署**: Streamlit Cloud
