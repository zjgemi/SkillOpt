#!/usr/bin/env python3
import ast
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from dotenv import load_dotenv
from pathlib import Path
from skillopt.envs.scientifictools.lbg_sandbox_manager import LBGSandboxManager, LBGSandboxError
from typing import Dict, Any, Optional
load_dotenv()


def string2list(answer: str) -> list:
    if answer:
        try:
            answer = answer.splitlines()[-1]
            answer = answer.replace("np.nan", "nan")
            answer = re.sub(r"np\.\w+\(([^)]+)\)", r"\1", answer)
            answer = answer.replace("true", "True").replace("false", "False").replace("nan", "None").strip()
            lst = ast.literal_eval(answer)
            return lst
        except:
            return answer.strip()
    else:
        return answer.strip()

def answer_check(a, b, tol=0.01):
    if a is False and b is False:
        return False
    if isinstance(a, str) and isinstance(b, str) and a == b:
        if a == "" or a.startswith("FAIL") or "RESULT: FAIL" in a or a.startswith("ERROR"):
            return False
    return value_check(a, b, tol)

def value_check(a, b, tol=0.01):
    # None 情况
    if a is None or b is None:
        return False

    # 数字比较
    if isinstance(a, (int, float, complex)) and isinstance(b, (int, float, complex)):
        return abs(a - b) <= max(abs(a), abs(b)) * tol

    # 布尔比较
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b

    # 字典比较
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            return False
        return all(value_check(a[k], b[k], tol) for k in a)

    # 列表/元组比较
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return False
        return all(value_check(x, y, tol) for x, y in zip(a, b))

    # 其它类型（字符串等），直接严格相等
    return a == b


def run_scientifictools_batch(
    items: list[dict],
    out_dir: str,
    skill_content: str,
    max_workers: int = 8,
    exec_timeout: int = 36000,
    **kwars,
):
    project_id = os.getenv("BOHRIUM_PROJECT_ID")

    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_id = {
            executor.submit(process_single_task, item, skill_content, out_dir, project_id, exec_timeout): item["id"]
            for item in items
        }

        for future in as_completed(future_to_id):
            id = future_to_id[future]
            result = future.result()
            results.append(result)

    return results


def process_single_task(item, skill_content, out_dir, project_id, timeout) -> dict:
    manager = LBGSandboxManager()
    problem_id = item["id"]
    problem_dir = f"{out_dir}/{problem_id}"
    eval_dir = f"{problem_dir}/eval"
    os.makedirs(eval_dir, exist_ok=True)
    with open(f"{eval_dir}/prompt.md", "w") as f:
        f.write(skill_content)
        f.write(f"Write the output to the file `/tmp/workspace/eval/solution.xml`. **DO NOT forget all tags**.\nThis is the problem you'll be working on:\n{item['question']}")

    print(f"\n{'='*60}", file=sys.stderr)
    print(f"开始处理: {problem_id}", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)

    try:
        image = item["image"]
        print(f"使用镜像: {image}", file=sys.stderr)

        # 1. 创建模板（名称必须小写）
        tool_name = problem_id.split("_coding_practice")[0]
        normalized_tool_name = tool_name.lower().replace('_', '-').replace('+', '')
        template_name = f"{normalized_tool_name}-eval"
        manager.create_template(
            image=image,
            sku_name="c4_m8_cpu",
            name=template_name
        )

        # 2. 创建沙盒（带重试）
        max_sandbox_retries = 30
        last_sandbox_error = None
        for sandbox_attempt in range(1, max_sandbox_retries + 1):
            try:
                if sandbox_attempt > 1:
                    print(f"{problem_id}: 重试创建沙盒(第 {sandbox_attempt}/{max_sandbox_retries} 次)...", file=sys.stderr)
                manager.create_sandbox(project_id=project_id, never_timeout=True)
                break  # 成功则跳出重试循环
            except Exception as e:
                last_sandbox_error = e
                if sandbox_attempt < max_sandbox_retries:
                    print(f"⚠ {problem_id}: 创建沙盒失败: {e}，准备重试...", file=sys.stderr)
                    time.sleep(5)
                else:
                    raise LBGSandboxError(f"创建沙盒失败（重试{max_sandbox_retries}次后）: {last_sandbox_error}")

        # 3. 上传文件
        files_to_upload = [
            "./eval.py",
            "./mcp_code_verifier",
            "./.env",
            eval_dir,
        ]
        manager.upload_files(files_to_upload)

        # 4. 执行命令（后台模式）
        manager.execute_command(
            f"cd /tmp/workspace && http_proxy=http://gemini.op.xdptech.com:8118 https_proxy=http://gemini.op.xdptech.com:8118 PATH=\"/tmp/node-v20.18.0-linux-x64/bin:$PATH\" python3 eval.py ./eval > /tmp/run.log 2>&1",
            background=True,
            timeout=0
        )
        print(f"任务已在后台启动: {manager.sandbox_id}", file=sys.stderr)
        manager.wait_for_processes(max_wait=timeout, poll_interval=60, label=f"{problem_id} 主任务")

        # 5. 下载结果
        print(f"\n{problem_id}: 下载结果...", file=sys.stderr)

        # 下载 tar 文件（二进制模式）
        manager.download_file("/tmp/run.log", f"{problem_dir}/run.log")
        manager.execute_command(
            f"cd /tmp/workspace && tar -cf eval.tar eval",
            timeout=3600
        )
        manager.download_file(f"/tmp/workspace/eval.tar", f"{problem_dir}/eval.tar", binary=True)

        # 解压
        import tarfile
        with tarfile.open(f"{problem_dir}/eval.tar", "r") as tf:
            tf.extractall(path=problem_dir)

        # 复制对话内容
        os.makedirs(f"{out_dir}/predictions/{problem_id}", exist_ok=True)
        shutil.copy(f"{eval_dir}/conversation.json", f"{out_dir}/predictions/{problem_id}/conversation.json")

        with open(f"{problem_dir}/eval/solver_output.json", "r") as f:
            solution = json.load(f)

        if solution["success"]:
            answer = string2list(solution["output"])
            if answer_check(answer, item["ground_truth"]):
                result = {
                    "id": problem_id,
                    "hard": 1,
                    "soft": 1.0,
                    "predicted_answer": answer,
                    "question": item["question"],
                    "fail_reason": "",
                }
            else:
                result = {
                    "id": problem_id,
                    "hard": 0,
                    "soft": 0.0,
                    "predicted_answer": answer,
                    "question": item["question"],
                    "fail_reason": f"Wrong answer\nGround truth: {item['ground_truth']}\nPredicted: {answer}",
                }
        else:
            result = {
                "id": problem_id,
                "hard": 0,
                "soft": 0.0,
                "predicted_answer": None,
                "question": item["question"],
                "fail_reason": f"Execute code error: {solution['error']}",
            }

        print(f"\n✓ {problem_id}: 成功完成", file=sys.stderr)

    except Exception as e:
        result = {
            "id": problem_id,
            "hard": 0,
            "soft": 0.0,
            "predicted_answer": None,
            "question": item["question"],
            "fail_reason": f"Evaluation error: {e}",
        }
        print(f"\n✗ {problem_id}: 失败 - {e}", file=sys.stderr)

    finally:
        # 关闭沙盒
        if manager.sandbox_id:
            try:
                manager.close_sandbox()
            except Exception as e:
                print(f"⚠ {problem_id}: 关闭沙盒失败 - {e}", file=sys.stderr)

        # # 删除模板
        # try:
        #     manager.delete_template(template_name)
        # except Exception as e:
        #     print(f"⚠ {problem_id}: 删除模板失败 - {e}", file=sys.stderr)

    with open(f"{problem_dir}/result.json", "w") as f:
        json.dump(result, f, indent=4)

    return result

