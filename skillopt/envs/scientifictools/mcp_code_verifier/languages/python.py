"""
Python language executor for MCP Code Verifier.
"""

import asyncio
import resource  # Memory limit enforcement
import shutil
import subprocess
import time
import traceback
import uuid
from pathlib import Path
from typing import List, Optional  
import resource

from ..core.executor import CodeExecutor, ExecutionConfig, ExecutionResult


class PythonExecutor(CodeExecutor):
    """Executor for Python code."""

    def __init__(self, config: Optional[ExecutionConfig] = None): 
        super().__init__(config)
        self.language = "python"

    def get_file_extension(self) -> str:
        """Get the file extension for Python files."""
        return ".py"

    def get_execution_command(self, file_path: str) -> List[str]:
        """Get the command to execute Python files."""
        if self.config.conda_env:
            return ["conda", "run", "-n", self.config.conda_env, "python", file_path]
        return ["python3", file_path]

    def _limit_memory(self):
        """Sets memory limits for the child process."""
        if self.config.memory_limit > 0:
            # memory_limit is in MB, setrlimit expects bytes
            memory_bytes = self.config.memory_limit * 1024 * 1024
            # RLIMIT_AS sets the max address space
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))

    async def execute_single(self, code: str, session_id: Optional[str] = None) -> ExecutionResult:
        """Execute a single Python code snippet."""
        if not self.validate_code(code):
            return ExecutionResult(
                success=False,
                output="",
                error="Code validation failed: empty or invalid code",
            )

        code = self.preprocess_code(code)
        start_time = time.time()

        # Create temporary directory for execution
        base_temp_dir = Path(self.config.temp_dir)
        if session_id is not None:
            session_dir = base_temp_dir / f"verify_session_{session_id}"
        else:
            session_dir = base_temp_dir / f"verify_session_{uuid.uuid4().hex}"

        try:
            session_dir.mkdir(parents=True, exist_ok=True)
            script_filename = f"script{self.get_file_extension()}"
            temp_file_path = session_dir / script_filename

            # Write code to temporary file
            with open(temp_file_path, "w", encoding="utf-8") as f:
                f.write(code)
                
            command_to_run = self.get_execution_command(script_filename)


            # Execute the code - 将 Path 转换为 str
            # 使用 Popen 并同时包含 preexec_fn 和 cwd
            process = await asyncio.create_subprocess_shell(
                " ".join(command_to_run),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=session_dir,                # 加入了 cwd 来解决隔离问题
            )

            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), self.config.timeout)
            except TimeoutError:
                import psutil
                p = psutil.Process(process.pid)
                for c in p.children(recursive=True):
                    c.kill()
                p.kill()
                stdout, stderr = await process.communicate()
                execution_time = time.time() - start_time
                return ExecutionResult(
                    success=False,
                    output="",
                    error=f"Code execution timed out after {self.config.timeout} seconds",
                    execution_time=execution_time,
                )

            stdout = stdout.decode("utf-8")
            stderr = stderr.decode("utf-8")
            execution_time = time.time() - start_time
            returncode = process.returncode

            if returncode != 0:
                error_output = (
                    f"Execution failed with return code {returncode}.\n"
                    f"--- STDOUT ---\n{stdout}\n"
                    f"--- STDERR ---\n{stderr}"
                )
                if returncode in [-9, 137]: # SIGKILL, often by OOM killer
                    error_output += "\nNote: This might be caused by exceeding the memory limit."

                return ExecutionResult(
                    success=False,
                    output="",
                    error=error_output,
                    execution_time=execution_time,
                )

            return ExecutionResult(
                success=True,
                output=stdout,
                error="",
                execution_time=execution_time,
            )

        except subprocess.TimeoutExpired:
            execution_time = time.time() - start_time
            return ExecutionResult(
                success=False,
                output="",
                error=f"Code execution timed out after {self.config.timeout} seconds",
                execution_time=execution_time,
            )

        except Exception as e:
            execution_time = time.time() - start_time
            error_message = f"An exception occurred:\n{traceback.format_exc()}"
            return ExecutionResult(
                success=False,
                output="",
                error=error_message,
                execution_time=execution_time,
            )

        finally:
            # Clean up temporary directory
            if session_id is None and "session_dir" in locals() and session_dir.exists():
                try:
                    shutil.rmtree(session_dir)
                except Exception:
                    pass  # Best effort cleanup


    def validate_code(self, code: str) -> bool:
        """Validate Python code for basic syntax issues."""
        if not super().validate_code(code):
            return False

        # Basic Python-specific validation
        try:
            compile(code, "<string>", "exec")
            return True
        except SyntaxError:
            return False

    def preprocess_code(self, code: str) -> str:
        """Preprocess Python code before execution."""
        code = super().preprocess_code(code)

        # Remove code block markers if present
        code = self._remove_code_block_markers(code)

        return code

    def _remove_code_block_markers(self, code: str) -> str:
        """Remove Python code block markers (```python ... ```)."""
        import re

        pattern = r"```(?:python|py)\n([\s\S]*?)```"
        match = re.match(pattern, code.strip())
        if match:
            return match.group(1).strip()
        return code
