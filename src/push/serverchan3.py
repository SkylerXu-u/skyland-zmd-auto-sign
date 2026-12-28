import logging
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Tuple

import requests

# 北京时间（UTC+8）：推送标题的日期一律按北京时区计算，
# 不依赖运行环境的系统时区（GitHub Actions runner 是 UTC，跨零点的延迟班次会挂错日期）
_BJT = timezone(timedelta(hours=8))


def _format_serverchan_desp(all_logs: list[str]) -> str:
    if not all_logs:
        return '今日无可用账号或无输出'

    lines: list[str] = []
    for item in all_logs:
        text = item.replace('\r\n', '\n')
        parts = text.split('\n\n')
        if not parts:
            lines.append('')
            continue
        lines.extend(parts)

    # Server酱 desp 使用 Markdown，单换行会折叠为一个空格，需要显式换行。
    return '  \n'.join(line.rstrip() for line in lines)


def _build_title(all_logs: list[str]) -> str:
    """把签到结果统计进标题，通知列表页一眼可见（免点开详情）。

    规则：'请勿重复签到'和'今日已签到，跳过'视为成功（当天已完成）；
    其余 '签到失败' 计为失败。
    """
    text = '\n'.join(all_logs or [])
    day = datetime.now(_BJT).strftime('%m-%d')
    if not text.strip():
        return f'森空岛签到无结果 {day}'
    repeat = text.count('请勿重复签到')
    skip = text.count('今日已签到，跳过')
    ok = text.count('签到成功') + repeat + skip
    fail = text.count('签到失败') - repeat
    total = ok + fail
    if fail == 0:
        return f'森空岛签到成功{ok}/{total} {day}'
    return f'森空岛签到失败{fail}个({ok}/{total}) {day}'


def push_serverchan3(all_logs: list[str]):
    # === Server酱³ 推送（可选，通过环境变量控制） ===
    # 在本地或 GitHub Actions 设置：
    #   SC3_SENDKEY: 必填

    sendkey = os.environ.get('SC3_SENDKEY', '').strip()
    if not sendkey:
        return

    title = _build_title(all_logs)

    desp = _format_serverchan_desp(all_logs)

    # Server酱³ (key 以 sctp 开头): https://<uid>.push.ft07.com/send/<sendkey>.send
    # Server酱Turbo (key 以 SCT 开头): https://sctapi.ftqq.com/<sendkey>.send
    # 两者 SendKey 不通用，按前缀自动识别
    if sendkey.lower().startswith('sctp'):
        m = re.match(r'sctp(\d+)t', sendkey, re.IGNORECASE)
        uid = m.group(1) if m else ''
        api = f"https://{uid}.push.ft07.com/send/{sendkey}.send"
    else:
        api = f"https://sctapi.ftqq.com/{sendkey}.send"
    payload = {
        "title": title or "通知",
        "desp": desp or "",
    }
    # if tags:
    #     payload["tags"] = tags
    # if short:
    #     payload["short"] = short

    try:
        r = requests.post(api, json=payload)
        ok = (r.status_code == 200)
        if not ok:
            logging.error(f"serverchan推送失败,http代码{r.status_code},{r.text}")
    except Exception as e:
        logging.error("serverchan推送失败", exc_info=e)
