import os
import time
import logging
from json import dumps
from dotenv import load_dotenv
from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.asr.v20190614 import asr_client, models

# 初始化：加载 .env 文件中的环境变量
load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')


def get_asr_client():
    """从环境变量安全读取密钥并初始化客户端"""
    secret_id = os.getenv("TENCENTCLOUD_SECRET_ID")
    secret_key = os.getenv("TENCENTCLOUD_SECRET_KEY")

    if not secret_id or not secret_key:
        raise ValueError("未检测到腾讯云凭证！请检查根目录下的 .env 文件是否配置正确。")

    cred = credential.Credential(secret_id, secret_key)
    httpProfile = HttpProfile()
    httpProfile.endpoint = "asr.tencentcloudapi.com"
    clientProfile = ClientProfile()
    clientProfile.httpProfile = httpProfile
    return asr_client.AsrClient(cred, "", clientProfile)


import base64


def request_asr_task(audio_path: str) -> str:
    """
    第一步：向腾讯云提交录音文件识别请求（支持本地文件 Base64 直传）
    """
    try:
        client = get_asr_client()
        req = models.CreateRecTaskRequest()

        # 基础配置
        req.EngineModelType = "16k_zh"
        req.ChannelNum = 1
        req.ResTextFormat = 1
        req.SourceType = 1  # 设置为 1 表示使用本地 Voice Data (Base64) 直传

        # 读取本地音频文件并进行 Base64 编码
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
            base64_data = base64.b64encode(audio_bytes).decode('utf-8')

        req.Data = base64_data

        logging.info("正在提交 ASR 录音识别任务...")
        resp = client.CreateRecTask(req)

        task_id = resp.Data.TaskId
        logging.info(f"任务提交成功，TaskId: {task_id}")
        return str(task_id)
    except TencentCloudSDKException as err:
        logging.error(f"提交 ASR 任务失败: {err}")
        return ""
    except FileNotFoundError:
        logging.error(f"找不到音频文件: {audio_path}")
        return ""


def poll_asr_result(task_id: str, max_retry=30, delay=3) -> dict:
    """
    第二步：轮询获取识别结果（带错误重试机制）
    """
    if not task_id:
        return {}

    client = get_asr_client()
    req = models.DescribeTaskStatusRequest()
    req.TaskId = int(task_id)

    for i in range(max_retry):
        try:
            logging.info(f"正在查询识别结果... 第 {i + 1} 次轮询")
            resp = client.DescribeTaskStatus(req)
            status = resp.Data.Status

            if status == 2:  # 任务完成
                logging.info("语音识别成功完成！")
                # 将返回的对象转换为字典格式返回
                return resp.to_json_string()
            elif status == 3:  # 任务失败
                logging.error("腾讯云 ASR 任务执行失败。")
                return {}

            # status 为 0 或 1 表示还在排队或处理中
            time.sleep(delay)

        except TencentCloudSDKException as err:
            logging.warning(f"网络或API请求异常: {err}，正在重试...")
            time.sleep(delay)

    logging.error("轮询超时，未能获取到识别结果。")
    return {}


if __name__ == "__main__":
    print("--- 腾讯云 ASR 模块安全测试 ---")
    try:
        # 仅用于验证密钥是否能正常加载
        client = get_asr_client()
        print("[🔑 成功] 腾讯云凭证读取并初始化成功！")
    except Exception as e:
        print(f"[❌ 失败] {e}")