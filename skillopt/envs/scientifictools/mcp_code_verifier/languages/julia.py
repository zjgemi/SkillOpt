"""
Julia language executor for MCP Code Verifier.
"""

import re
import shutil
import subprocess
import time
import traceback
import uuid
from pathlib import Path
from typing import List, Optional

from ..core.executor import CodeExecutor, ExecutionConfig, ExecutionResult


class JuliaExecutor(CodeExecutor):
    """Executor for Julia code."""

    def __init__(self, config: Optional[ExecutionConfig] = None):  # 修复参数类型
        super().__init__(config)
        self.language = "julia"

    def get_file_extension(self) -> str:
        """Get the file extension for Julia files."""
        return ".jl"

    def get_execution_command(self, file_path: str) -> List[str]:
        """Get the command to execute Julia files."""
        if self.config.conda_env:
            return ["conda", "run", "-n", self.config.conda_env, "julia", str(file_path)]

        # First try using the full path to Julia, fallback to command name
        try:
            julia_path = shutil.which("julia")
            if julia_path:
                return [julia_path, str(file_path)]
        except Exception:
            pass
        return ["julia", str(file_path)]

    async def execute_single(self, code: str, session_id: Optional[str] = None) -> ExecutionResult:
        """Execute a single Julia code snippet."""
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
            temp_jl_file_path = session_dir / f"source{self.get_file_extension()}"

            # Write code to temporary Julia file
            with open(temp_jl_file_path, "w", encoding="utf-8") as f:
                f.write(code)

            # Execute the Julia code - 将 Path 转换为 str
            completed_process = subprocess.run(
                self.get_execution_command(str(temp_jl_file_path)),  # 修复这里
                capture_output=True,
                text=True,
                timeout=self.config.timeout,
                encoding="utf-8",
            )

            execution_time = time.time() - start_time

            if completed_process.returncode != 0:
                error_output = (
                    f"Execution failed with return code {completed_process.returncode}.\n"
                    f"--- STDERR ---\n{completed_process.stderr}\n"
                    f"--- STDOUT ---\n{completed_process.stdout}"
                )
                return ExecutionResult(
                    success=False,
                    output="",
                    error=error_output,
                    execution_time=execution_time,
                )

            return ExecutionResult(
                success=True,
                output=completed_process.stdout,
                error=completed_process.stderr if completed_process.stderr else "",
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
        """Validate Julia code for basic syntax issues."""
        if not super().validate_code(code):
            return False

        # Basic Julia-specific validation
        # Check for some basic Julia keywords or operators
        julia_keywords = [
            "function",
            "begin",
            "let",
            "if",
            "for",
            "while",
            "using",
            "import",
            "println",
            "print",
            "end",
            "return",
            "=",
            ":",
            "::",
            "<-",
            "+",
            "-",
            "*",
            "/",
        ]

        if not any(keyword in code for keyword in julia_keywords):
            return False

        return True

    def preprocess_code(self, code: str) -> str:
        """Preprocess Julia code before execution."""
        code = super().preprocess_code(code)

        # Remove code block markers if present
        code = self._remove_code_block_markers(code)

        return code

    def _remove_code_block_markers(self, code: str) -> str:
        """Remove Julia code block markers (```julia ... ```)."""
        pattern = r"```(?:julia|jl)\n([\s\S]*?)```"
        match = re.match(pattern, code.strip())
        if match:
            return match.group(1).strip()
        return code