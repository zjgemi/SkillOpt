import argparse
import asyncio
import glob
import json
import os
import re
import time
from dotenv import load_dotenv
from typing import Any

from acp import spawn_agent_process, text_block
from acp.interfaces import Client
from acp.schema import RequestPermissionResponse, AllowedOutcome
from mcp_code_verifier.core.server import execute_code
load_dotenv()


def extract_code(raw_code: str) -> tuple[str, str]:
    if not raw_code:
        return None, None
    pattern = r"```(\w+)\n([\s\S]*?)```"
    match = re.match(pattern, raw_code)
    if not match:
        return None, None
    language = match.group(1)
    code = match.group(2).strip()
    return language, code


class SimpleClient(Client):
    def __init__(self, log_file=None):
        self.log = open(log_file, "w") if log_file else None
        self.conversation: list[dict] = []
        self._tc_start: dict[str, dict] = {}  # tool_call_id -> {title, kind, raw_input}
        self._tc_index: dict[str, int] = {}   # tool_call_id -> conversation index

    async def request_permission(
        self, options, session_id, tool_call, **kwargs: Any
    ):
        for option in options:
            if option.kind == "allow_always":
                return RequestPermissionResponse(
                    outcome=AllowedOutcome(
                        option_id=option.option_id,
                        outcome="selected",
                    ),
                )
        return RequestPermissionResponse(
            outcome=AllowedOutcome(
                option_id=options[0].option_id,
                outcome="selected",
            ),
        )

    async def session_update(self, session_id, update, **kwargs):
        if self.log:
            if hasattr(update, "content") and hasattr(update.content, "text"):
                self.log.write(update.content.text)
                self.log.flush()
            else:
                self.log.write("\n" + str(update) + "\n")
                self.log.flush()

        su = update.session_update
        if su == "user_message_chunk":
            if hasattr(update.content, "text"):
                self.conversation.append({"role": "user", "content": update.content.text})
        elif su in ("agent_message_chunk", "agent_thought_chunk"):
            text = update.content.text
            # Merge consecutive agent chunks (no message_id in this acp version)
            if self.conversation and self.conversation[-1].get("role") == "agent":
                self.conversation[-1]["content"] += text
            elif text:
                self.conversation.append({"role": "agent", "content": text})
        elif su == "tool_call":
            self._tc_start[update.tool_call_id] = {
                "title": update.title,
                "kind": update.kind,
                "raw_input": update.raw_input,
            }
        elif su == "tool_call_update":
            if update.raw_output is None:
                return
            info = self._tc_start.get(update.tool_call_id)
            if info is None:
                return
            cmd = info["title"]
            if isinstance(info.get("raw_input"), dict):
                fp = info["raw_input"].get("file_path", "")
                content = info["raw_input"].get("content", "")
                if fp:
                    kind_label = info["kind"].capitalize() if info["kind"] else "Read"
                    cmd = f"{kind_label} {fp}"
                    if content:
                        cmd += f"\n{content}"
            entry = {"type": "tool_call", "cmd": cmd, "obs": update.raw_output}
            idx = self._tc_index.get(update.tool_call_id)
            if idx is not None:
                self.conversation[idx] = entry
            else:
                self._tc_index[update.tool_call_id] = len(self.conversation)
                self.conversation.append(entry)


def generate_claude_code_settings(workdir="."):
    claude_code_model = os.getenv("CLAUDE_CODE_MODEL", "claude")
    if claude_code_model == "claude":
        settings = {
            "model": "Vendor2/Claude-4.5-Opus",
            "env": {
                "ANTHROPIC_BASE_URL": os.getenv("ANTHROPIC_BASE_URL"),
                "ANTHROPIC_API_KEY": os.getenv("ANTHROPIC_API_KEY"),
                "ANTHROPIC_MODEL": "Vendor2/Claude-4.5-Opus"
            },
            "permissions": {
                "allow": [
                    "Bash",
                    "Read",
                    "Edit",
                    "Write"
                ]
            },
            "companyAnnouncements": [],
            "enabledPlugins": {
                "pyright-lsp@claude-plugins-official": True
            }
        }
    elif claude_code_model == "deepseek":
        settings = {
          "autoUpdatesChannel": "latest",
          "effortLevel": "low",
          "env": {
            "ANTHROPIC_AUTH_TOKEN": os.getenv("DEEPSEEK_API_KEY"),
            "ANTHROPIC_BASE_URL": "https://dashscope.aliyuncs.com/apps/anthropic",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "deepseek-v4-pro[1m]",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "deepseek-v4-pro[1m]",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "deepseek-v4-pro[1m]",
            "ANTHROPIC_MODEL": "deepseek-v4-pro[1m]",
            "ANTHROPIC_REASONING_MODEL": "deepseek-v4-pro[1m]",
            "API_TIMEOUT_MS": "300000",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_PLANNER_MODEL": "deepseek-v4-pro[1m]",
            "CLAUDE_CODE_SOLVER_MODEL": "deepseek-v4-pro[1m]"
          },
          "hasCompletedOnboarding": True,
          "model": "deepseek-v4-pro"
        }
    elif claude_code_model == "qwen":
        settings = {
          "autoUpdatesChannel": "latest",
          "effortLevel": "low",
          "env": {
            "ANTHROPIC_AUTH_TOKEN": os.getenv("DASHSCOPE_API_KEY"),
            "ANTHROPIC_BASE_URL": "https://dashscope.aliyuncs.com/apps/anthropic",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen3.7-plus",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen3.7-plus",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen3.7-plus",
            "ANTHROPIC_MODEL": "qwen3.7-plus",
            "ANTHROPIC_REASONING_MODEL": "qwen3.7-plus",
            "API_TIMEOUT_MS": "300000",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_PLANNER_MODEL": "qwen3.7-plus",
            "CLAUDE_CODE_SOLVER_MODEL": "qwen3.7-plus"
          },
          "hasCompletedOnboarding": True,
          "model": "qwen3.7-plus"
        }
    elif claude_code_model == "qwen3.6-flash":
        settings = {
          "autoUpdatesChannel": "latest",
          "effortLevel": "low",
          "env": {
            "ANTHROPIC_AUTH_TOKEN": os.getenv("DASHSCOPE_API_KEY"),
            "ANTHROPIC_BASE_URL": "https://dashscope.aliyuncs.com/apps/anthropic",
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen3.6-flash",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen3.6-flash",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen3.6-flash",
            "ANTHROPIC_MODEL": "qwen3.6-flash",
            "ANTHROPIC_REASONING_MODEL": "qwen3.6-flash",
            "API_TIMEOUT_MS": "300000",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_PLANNER_MODEL": "qwen3.6-flash",
            "CLAUDE_CODE_SOLVER_MODEL": "qwen3.6-flash"
          },
          "hasCompletedOnboarding": True,
          "model": "qwen3.6-flash"
        }
    else:
        raise ValueError(f"Unsupported Claude code model '{claude_code_model}'")
    os.makedirs(f"{workdir}/.claude", exist_ok=True)
    with open(f"{workdir}/.claude/settings.json", "w") as f:
        json.dump(settings, f, indent=4)


async def solve_problem(prompt):
    generate_claude_code_settings()
    print("prompt", prompt)
    for _ in range(3):
        try:
            client = SimpleClient("log_solver.txt")
            async with spawn_agent_process(client, "claude-code-acp", transport_kwargs={"limit": 2**30}) as (conn, _proc):
                await conn.initialize(protocol_version=1)
                session = await conn.new_session(cwd=".", mcp_servers=[])
                t0 = time.time()
                await conn.prompt(
                    session_id=session.session_id,
                    prompt=[text_block(prompt)],
                )
                prompt_time = time.time() - t0
                with open("conversation.json", "w") as f:
                    json.dump(client.conversation, f, indent=4)
            with open("solution.xml", "r") as f:
                xml = f.read()
            print("output", xml)
            answer = re.search(r"<final_answer>(.*)</final_answer>", xml, re.DOTALL).group(1).strip()
            result = None
            try:
                result = re.search(r"<result>(.*?)</result>", xml, re.DOTALL).group(1).strip()
            except Exception:
                pass
            language, code = extract_code(answer)
            res = await execute_code(language, code, timeout=600)
            res = json.loads(res)
            solver_output = {
                "answer": answer,
                "code": answer,
                "result": result,
                "success": res["success"],
                "output": res["output"],
                "error": res["error"],
                "execution_time": res["execution_time"],
                "model": "claude-code-solver",
                "prompt_time": prompt_time,
            }
            with open("solver_output.json", "w") as f:
                json.dump(solver_output, f, indent=4)
            break
        except Exception:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Claude code problem solver")
    parser.add_argument('workdir', help='Working directory')
    args = parser.parse_args()
    os.chdir(args.workdir)
    with open("prompt.md", "r") as f:
        prompt = f.read()
    asyncio.run(solve_problem(prompt))

