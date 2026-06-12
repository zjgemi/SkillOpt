"""
MCP server implementation for code execution.
"""

import argparse
import json
import os
import sys
import importlib.util
import time
from typing import Dict, List, Optional
import logging  # Add logging support
import multiprocessing  # Add process monitoring
import concurrent.futures  # For exception handling
import asyncio

from ..core.executor import ExecutionConfig
from ..languages.registry import (
    get_executor,
    initialize_registry,
    is_language_supported,
    list_languages,
)


# Global class for pickling worker function
class ComputeScoreWorker:
    def __init__(self, reward_func, timeout=30):
        self.reward_func = reward_func
        self.timeout = timeout

    def __call__(self, args):
        """Worker function for parallel score computation."""
        data_source, solution_str, ground_truth, extra_info = args
        start_time = time.time()
        try:
            result = self.reward_func(
                data_source, solution_str, ground_truth, extra_info
            )
            execution_time = time.time() - start_time
            return {
                "success": True,
                "score": result.get("score", 0.0),
                "acc": result.get("acc", False),
                "pred": result.get("pred", ground_truth),
                "execution_time": execution_time,
            }
        except Exception as e:
            execution_time = time.time() - start_time
            return {
                "success": False,
                "error": f"Compute score error: {str(e)}",
                "execution_time": execution_time,
            }


# Default reward function at module level for pickleability
def simple_compute_score(
    _data_source: str, solution_str: str, ground_truth: str, _extra_info=None
):
    """Default compute_score function that performs exact string matching."""
    score = 0.0
    acc = False
    pred = ground_truth

    # Simple exact string matching
    if solution_str.strip() == ground_truth.strip():
        score = 1.0
        acc = True
    else:
        score = 0.0
        acc = False

    return {
        "score": score,
        "acc": acc,
        "pred": pred,
    }


# Load custom reward function if provided
reward_function = simple_compute_score
# Set up default config with custom temp directory
base_config = ExecutionConfig(temp_dir="/tmp")
initialize_registry()


async def execute_code(language: str, code: str, timeout: int = 10, conda_env: Optional[str] = None, session_id: Optional[str] = None) -> str:
    """
    Execute a single code snippet in the specified language.

    Args:
        language: Programming language (e.g., 'python', 'c', 'julia', 'lean')
        code: Code to execute
        timeout: Timeout in seconds (default: 10.0)
        conda_env: Conda environment name to run code in (optional)
        session_id: Shared session ID (optional)

    Returns:
        JSON string with execution result
    """
    if not is_language_supported(language):
        supported_langs = list_languages()
        return json.dumps(
            {
                "success": False,
                "error": f"Language '{language}' is not supported. Supported languages: {', '.join(supported_langs)}",
                "supported_languages": supported_langs,
            }
        )

    try:
        executor_class = get_executor(language)
        config = ExecutionConfig(timeout=timeout, temp_dir=base_config.temp_dir, conda_env=conda_env)
        executor = executor_class(config)

        result = await executor.execute_single(code, session_id)

        return json.dumps(
            {
                "success": result.success,
                "output": result.output,
                "error": result.error,
                "execution_time": result.execution_time,
            }
        )

    except Exception as e:
        return json.dumps({"success": False, "error": f"Server error: {str(e)}"})


async def execute_codes_parallel(
    language: str, code_list: List[str], timeout: float = 10.0, conda_env: Optional[str] = None
) -> str:
    """
    Execute multiple code snippets in parallel.

    Args:
        language: Programming language (e.g., 'python', 'c', 'julia', 'lean')
        code_list: List of code strings to execute
        timeout: Timeout in seconds for each code execution (default: 10.0)
        conda_env: Conda environment name to run code in (optional)

    Returns:
        JSON string with list of execution results
    """
    if not is_language_supported(language):
        supported_langs = list_languages()
        return json.dumps(
            {
                "success": False,
                "error": f"Language '{language}' is not supported. Supported languages: {', '.join(supported_langs)}",
                "supported_languages": supported_langs,
            }
        )

    if not isinstance(code_list, list) or not all(
        isinstance(item, str) for item in code_list
    ):
        return json.dumps(
            {
                "success": False,
                "error": "Invalid input: 'code_list' must be a list of strings",
            }
        )

    try:
        executor_class = get_executor(language)
        config = ExecutionConfig(timeout=timeout, temp_dir=base_config.temp_dir, conda_env=conda_env)
        executor = executor_class(config)

        results = await executor.execute_multiple(code_list)

        return json.dumps(
            [
                {
                    "success": result.success,
                    "output": result.output,
                    "error": result.error,
                    "execution_time": result.execution_time,
                }
                for result in results
            ]
        )

    except Exception as e:
        return json.dumps(
            [{"success": False, "error": f"Server error: {str(e)}"}]
            * len(code_list)
        )


async def compute_score_parallel(
    data_source: str,
    solution_list: List[str],
    ground_truth_list: List[str],
    extra_info_list: Optional[List[Optional[Dict]]] = None,
    timeout: float = 30.0,
) -> str:
    """
    Execute compute_score function in parallel for multiple solutions.

    Args:
        data_source: Data source identifier (e.g., 'theoretical_physics')
        solution_list: List of solution strings to score
        ground_truth_list: List of ground truth strings for comparison
        extra_info_list: Optional list of extra info dictionaries for each solution
        timeout: Timeout in seconds for each score computation (default: 30.0)

    Returns:
        JSON string with list of score results including execution time
    """
    if not isinstance(solution_list, list) or not all(
        isinstance(item, str) for item in solution_list
    ):
        return json.dumps(
            {
                "success": False,
                "error": "Invalid input: 'solution_list' must be a list of strings",
            }
        )

    if not isinstance(ground_truth_list, list) or not all(
        isinstance(item, str) for item in ground_truth_list
    ):
        return json.dumps(
            {
                "success": False,
                "error": "Invalid input: 'ground_truth_list' must be a list of strings",
            }
        )

    if len(solution_list) != len(ground_truth_list):
        return json.dumps(
            {
                "success": False,
                "error": "solution_list and ground_truth_list must have the same length",
            }
        )

    if extra_info_list is not None and len(extra_info_list) != len(solution_list):
        return json.dumps(
            {
                "success": False,
                "error": "extra_info_list must have the same length as solution_list when provided",
            }
        )

    try:
        # Log initial process state
        initial_processes = len(multiprocessing.active_children())
        logging.info(
            f"Starting compute_score_parallel with {len(solution_list)} tasks, {initial_processes} existing processes"
        )

        # Prepare tasks for parallel execution
        tasks = []
        for i, (solution, ground_truth) in enumerate(
            zip(solution_list, ground_truth_list)
        ):
            extra_info = extra_info_list[i] if extra_info_list else None
            tasks.append((data_source, solution, ground_truth, extra_info))

        # Create the worker function with the reward function in closure
        compute_score_worker = ComputeScoreWorker(reward_function, timeout)

        # Execute in parallel using pebble ProcessPool (prevents hanging with large batches)
        loop = asyncio.get_running_loop()

        try:
            from pebble import ProcessPool  # Use pebble for better process management
            with ProcessPool(max_workers=os.cpu_count(), max_tasks=1000) as pool:
                # Use pebble's map which handles large batches gracefully
                future = pool.map(compute_score_worker, tasks, timeout=timeout)
                # Get results from the iterator
                results = list(future.result())

        except concurrent.futures.TimeoutError as e:
            # Handle case where some tasks timed out
            logging.warning(f"Batch processing timed out: {e}")
            # Create timeout results for all tasks in this case
            results = [
                {
                    "success": False,
                    "error": f"Computation timed out after {timeout} seconds",
                    "execution_time": float(timeout),
                }
                for _ in tasks
            ]
        except Exception as e:
            logging.error(f"Batch processing failed: {e}")
            # Create error results for all tasks
            results = [
                {
                    "success": False,
                    "error": f"Batch processing failed: {str(e)}",
                    "execution_time": 0.0,
                }
                for _ in tasks
            ]

        # Handle any exceptions that occurred during execution
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append(
                    {
                        "success": False,
                        "error": f"Exception during computation {i}: {str(result)}",
                        "execution_time": 0.0,
                    }
                )
            else:
                processed_results.append(result)

        return json.dumps(
            {
                "success": True,
                "results": processed_results,
                "total_computed": len(processed_results),
            }
        )

    except Exception as e:
        return json.dumps(
            {
                "success": False,
                "error": f"Server error in compute_score_parallel: {str(e)}",
            }
        )

    finally:
        # Log final process state for monitoring
        final_processes = len(multiprocessing.active_children())
        if final_processes > initial_processes:
            logging.warning(
                f"Potential zombie processes detected: started with {initial_processes} processes, ended with {final_processes}"
            )
        else:
            logging.info(
                f"Process cleanup successful: started with {initial_processes} processes, ended with {final_processes}"
            )


async def list_supported_languages() -> str:
    """
    List all supported programming languages.

    Returns:
        JSON string with list of supported languages
    """
    try:
        languages = list_languages()
        return json.dumps(languages)
    except Exception:
        return json.dumps([])


async def list_tools() -> List[dict]:
    tools = []
    if os.path.exists("tools.csv"):
        with open("tools.csv", "r") as f:
            title = f.readline()
            fields = title.strip().split(",")
            for line in f.readlines():
                if line:
                    values = line.strip().split(",")
                    tools.append({
                        field: value
                        for field, value in zip(fields, values)
                    })
    return tools


try:
    try:
        from dp.agent.server import CalculationMCPServer as MCPServer
    except Exception:
        from mcp.server.fastmcp import FastMCP
        class MCPServer(FastMCP):
            def run(self, host=None, port=None, **kwargs):
                if host is not None:
                    self.settings.host = host
                if port is not None:
                    self.settings.port = port
                super().run(**kwargs)

    mcp = MCPServer("code_executor", host="0.0.0.0", port=8000)
    mcp.tool()(execute_code)
    mcp.tool()(execute_codes_parallel)
    mcp.tool()(list_tools)
except Exception:
    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="The agents_service MCP server")
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host to bind the server to (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port for the server to listen on (default: 8000)",
    )
    args = parser.parse_args()

    mcp.run(transport="sse", host=args.host, port=args.port)
