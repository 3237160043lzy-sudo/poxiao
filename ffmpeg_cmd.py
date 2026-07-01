import subprocess
import logging
import os
import time

# 配置日志格式
logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')


def extract_audio(video_path: str, audio_path: str) -> bool:
    if not os.path.exists(video_path):
        logging.error(f"输入视频文件不存在: {video_path}")
        return False

    logging.info(f"开始提取音频: {video_path} -> {audio_path}")
    cmd = [
        'ffmpeg', '-y',
        '-i', video_path,
        '-vn',
        '-acodec', 'pcm_s16le',
        '-ar', '16000',
        '-ac', '1',
        audio_path
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        logging.info("音频提取成功！")
        return True
    except subprocess.CalledProcessError as e:
        logging.error(f"FFmpeg 音频提取失败！错误信息:\n{e.stderr}")
        return False


def render_subtitles(video_path: str, subtitle_path: str, output_path: str) -> bool:
    if not os.path.exists(video_path) or not os.path.exists(subtitle_path):
        logging.error("视频文件或字幕文件不存在，无法进行渲染。")
        return False

    if os.path.getsize(subtitle_path) == 0:
        logging.error(f"❌ 严重错误：字幕文件 {subtitle_path} 是空的 (0 KB)！")
        return False

    # 留出 1 秒缓冲，确保文件句柄完全释放
    time.sleep(1.0)

    logging.info(f"开始压制字幕... 目标输出: {output_path}")

    # 【核心修复】这里不再使用绝对路径 os.path.abspath，直接使用纯正的相对路径并统一斜杠
    # 彻底杜绝 Windows 盘符“C:”中的冒号引发 FFmpeg 滤镜解析器的错乱
    safe_srt_path = subtitle_path.replace('\\', '/')
    safe_video_path = video_path.replace('\\', '/')
    safe_output_path = output_path.replace('\\', '/')

    # 确定临时滤镜脚本的存放位置
    filter_script_path = os.path.join(os.path.dirname(output_path), 'ffmpeg_filter.txt').replace('\\', '/')

    style_config = (
        "Fontname=Microsoft YaHei,"
        "FontSize=20,"
        "PrimaryColour=&H00B4F0F0,"
        "Outline=2,"
        "Shadow=1,"
        "Alignment=2,"
        "MarginV=30"
    )

    # 此时 safe_srt_path 形式为 "output/demo.srt"，没有任何冒号，100% 安全
    filter_content = f"subtitles='{safe_srt_path}':force_style='{style_config}'"

    try:
        with open(filter_script_path, 'w', encoding='utf-8') as f:
            f.write(filter_content)
    except Exception as e:
        logging.error(f"写入滤镜文件失败: {e}")
        return False

    # 构建标准 FFmpeg 压制指令
    cmd = [
        'ffmpeg', '-y',
        '-i', safe_video_path,
        '-filter_script:v', filter_script_path,
        '-c:a', 'copy',
        safe_output_path
    ]

    try:
        # 捕获并监控执行状态
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        logging.info("视频渲染成功！")
        return True
    except subprocess.CalledProcessError as e:
        logging.error(f"FFmpeg 字幕渲染失败！错误信息:\n{e.stderr}")
        return False
    finally:
        # 无论成功与否，事后清理临时滤镜文本
        if os.path.exists(filter_script_path):
            try:
                os.remove(filter_script_path)
            except OSError:
                pass