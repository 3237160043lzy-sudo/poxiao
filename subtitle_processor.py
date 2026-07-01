import json
import re
import logging
import os

logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')


def ms_to_srt_time(ms: int) -> str:
    """将毫秒转换为 SRT 标准时间格式 HH:MM:SS,mmm"""
    seconds, milliseconds = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def clean_text(text: str) -> str:
    """利用正则清洗无意义的语气词"""
    return re.sub(r'[嗯啊哦呐呀哎诶]', '', text)


def format_subtitle_text(text: str) -> str:
    """处理换行：超过20个字符自动换行，最多保留2行"""
    if len(text) <= 20:
        return text
    return text[:20] + '\n' + text[20:40]


def find_sentence_list_recursively(d):
    """
    【智能递归搜索引擎】
    如果常规路径由于复杂的 JSON 嵌套而落空，此函数会自动在整个 JSON 树中
    深度搜索并捞出所有包含字幕特征（如 Text/FinalSentence）的列表。
    """
    if isinstance(d, list):
        if d and isinstance(d[0], dict) and any(
                k in d[0] for k in ["Text", "text", "FinalSentence", "final_sentence", "phrase"]):
            return d
        for item in d:
            res = find_sentence_list_recursively(item)
            if res:
                return res
    elif isinstance(d, dict):
        for v in d.values():
            res = find_sentence_list_recursively(v)
            if res:
                return res
    return []


def process_asr_to_srt(raw_json_str: str, srt_output_path: str, raw_backup_path: str = "output/raw_asr.json") -> bool:
    """
    解析 ASR 结果，清洗、合并并生成 SRT 文件
    """
    os.makedirs(os.path.dirname(raw_backup_path), exist_ok=True)
    with open(raw_backup_path, 'w', encoding='utf-8') as f:
        f.write(raw_json_str)
        logging.info(f"原始 ASR 结果已备份至: {raw_backup_path}")

    try:
        data = json.loads(raw_json_str)
        sentence_list = []

        # --- 1. 多层级兼容解析 ---
        res_data = data
        if "Response" in data:
            res_data = data["Response"]
        if "Data" in res_data:
            res_data = res_data["Data"]

        raw_result = None
        for key in ["Result", "ResultDetail", "SentenceList", "result", "result_detail"]:
            if key in res_data:
                raw_result = res_data[key]
                break

        if raw_result is None:
            for key in ["Result", "ResultDetail", "SentenceList", "result"]:
                if key in data:
                    raw_result = data[key]
                    break

        # --- 2. 字符串二次反序列化兼容 ---
        if isinstance(raw_result, str):
            try:
                asr_result = json.loads(raw_result)
            except Exception:
                asr_result = raw_result
        else:
            asr_result = raw_result if raw_result is not None else []

        # --- 3. 基础列表提取 ---
        if isinstance(asr_result, list):
            sentence_list = asr_result
        elif isinstance(asr_result, dict):
            sentence_list = asr_result.get("SentenceList",
                                           asr_result.get("ResultDetail", asr_result.get("sentence_list", [])))

        # --- 4. 触发防空终极杀招：智能递归搜索 ---
        if not sentence_list:
            logging.warning("常规路径未匹配到字幕，已启动智能递归搜索引擎进行全网捞取...")
            sentence_list = find_sentence_list_recursively(data)

        if not sentence_list:
            logging.error("❌ 错误：未能从 ASR 返回的 JSON 数据中提取出任何有效的句子列表！")
            return False

        logging.info(f"成功提取到 {len(sentence_list)} 条原始语音记录，开始清洗和拼合...")

        final_subs = []
        current_sub = None

        # --- 5. 核心合并与清洗逻辑 ---
        for item in sentence_list:
            if not isinstance(item, dict):
                continue

            # 兼容各种大小写、下划线的命名规范
            start_ms = item.get("StartMs", item.get("start_ms", item.get("StartTime", item.get("start_time", 0))))
            end_ms = item.get("EndMs", item.get("end_ms", item.get("EndTime", item.get("end_time", 0))))
            raw_text = item.get("Text", item.get("text", item.get("FinalSentence", item.get("final_sentence", ""))))

            text = clean_text(str(raw_text))

            if not text.strip():
                continue

            if current_sub is None:
                current_sub = {"start": start_ms, "end": end_ms, "text": text}
                continue

            temp_text = current_sub["text"] + text
            temp_duration = end_ms - current_sub["start"]

            # 判断合并条件
            if temp_duration <= 5000 and len(temp_text) <= 40:
                current_sub["text"] = temp_text
                current_sub["end"] = end_ms
            else:
                final_subs.append(current_sub)
                current_sub = {"start": start_ms, "end": end_ms, "text": text}

        if current_sub is not None:
            final_subs.append(current_sub)

        if not final_subs:
            logging.error("❌ 错误：合并清洗后，没有生成任何有效的可见字幕行！")
            return False

        # --- 6. 规范写入 SRT 文件 ---
        with open(srt_output_path, 'w', encoding='utf-8') as f:
            for index, sub in enumerate(final_subs, start=1):
                start_str = ms_to_srt_time(sub["start"])
                end_str = ms_to_srt_time(sub["end"])
                formatted_text = format_subtitle_text(sub["text"])

                f.write(f"{index}\n")
                f.write(f"{start_str} --> {end_str}\n")
                f.write(f"{formatted_text}\n\n")

        logging.info(f"SRT 字幕成功落地！有效行数: {len(final_subs)}，输出路径: {srt_output_path}")
        return True

    except Exception as e:
        logging.error(f"解析或生成字幕失败: {e}")
        return False


if __name__ == "__main__":
    # 本地 MOCK 测试
    mock_tencent_json = json.dumps({
        "Result": [
            {"StartTime": 0, "EndTime": 800, "Text": "嗯，大家好。"},
            {"StartTime": 900, "EndTime": 2000, "Text": "今天我们来学习 FFmpeg。"}
        ]
    })
    os.makedirs("output", exist_ok=True)
    process_asr_to_srt(mock_tencent_json, "output/final.srt")