import sys
import os
import logging
from ffmpeg_cmd import extract_audio, render_subtitles
from asr_client import request_asr_task, poll_asr_result
from subtitle_processor import process_asr_to_srt

logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')


def main(video_path):
    if not os.path.exists(video_path):
        logging.error(f"找不到输入文件: {video_path}")
        sys.exit(1)

    # 初始化项目路径
    base_name = os.path.splitext(os.path.basename(video_path))[0]
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)

    audio_path = os.path.join(output_dir, f"{base_name}_temp.wav")
    srt_path = os.path.join(output_dir, f"{base_name}.srt")
    final_video_path = os.path.join(output_dir, f"{base_name}_subtitled.mp4")
    raw_json_path = os.path.join(output_dir, f"{base_name}_raw_asr.json")

    logging.info("========== 🚀 开始处理视频 Pipeline ==========")

    # Step 1: 提取音频
    if not extract_audio(video_path, audio_path):
        logging.error("❌ 流程终止：音频提取失败")
        sys.exit(1)

    # Step 2: 调用 ASR 识别
    task_id = request_asr_task(audio_path)
    if not task_id:
        logging.error("❌ 流程终止：ASR 任务发起失败")
        sys.exit(1)

    # 轮询获取结果
    raw_asr_json = poll_asr_result(task_id)
    if not raw_asr_json:
        logging.error("❌ 流程终止：获取 ASR 识别结果失败")
        sys.exit(1)

    # Step 3: 清洗并生成字幕（增加了超强健壮性解析）
    if not process_asr_to_srt(raw_asr_json, srt_path, raw_json_path):
        logging.error("❌ 流程终止：字幕生成失败")
        sys.exit(1)

    # Step 4: 渲染视频（使用此前已修复的滤镜安全脚本机制）
    if not render_subtitles(video_path, srt_path, final_video_path):
        logging.error("❌ 流程终止：视频渲染失败")
        sys.exit(1)

    logging.info(f"========== 🎉 处理完成！ ==========")
    logging.info(f"最终视频生成于: {final_video_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python main.py <输入视频路径>")
        print("示例: python main.py input/demo.mp4")
        sys.exit(1)

    input_video = sys.argv[1]
    main(input_video)