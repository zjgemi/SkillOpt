"""
Fortran language executor for MCP Code Verifier.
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


class FortranExecutor(CodeExecutor):
    """Executor for Fortran code."""

    def __init__(self, config: Optional[ExecutionConfig] = None):
        super().__init__(config)
        self.language = "fortran"

    def get_file_extension(self) -> str:
        """Get the file extension for Fortran files."""
        return ".f90"

    def get_execution_command(self, file_path: str) -> List[str]:
        """Get the command to execute Fortran files (compilation + execution)."""
        # For Fortran, we need the compiled executable path, not the source file
        exe_path = str(file_path).replace(self.get_file_extension(), "")
        return [exe_path]

    async def execute_single(self, code: str, session_id: Optional[str] = None) -> ExecutionResult:
        """Execute a single Fortran code snippet."""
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
            temp_f_file_path = session_dir / f"source{self.get_file_extension()}"
            compiled_exe_path = session_dir / "program"

            # Write code to temporary Fortran file
            with open(temp_f_file_path, "w", encoding="utf-8") as f:
                f.write(code)

            # Compile the Fortran code using gfortran
            if self.config.conda_env:
                compile_command = [
                    "conda",
                    "run",
                    "-n",
                    self.config.conda_env,
                    "gfortran",
                    str(temp_f_file_path),
                    "-o",
                    str(compiled_exe_path),
                ]
            else:
                compile_command = [
                    "gfortran",
                    str(temp_f_file_path),
                    "-o",
                    str(compiled_exe_path),
                ]
            compile_process = subprocess.run(
                compile_command,
                capture_output=True,
                text=True,
                timeout=self.config.timeout,
                encoding="utf-8",
            )

            if compile_process.returncode != 0:
                execution_time = time.time() - start_time
                error_output = (
                    f"Compilation failed with return code {compile_process.returncode}.\n"
                    f"--- COMPILATION STDERR ---\n{compile_process.stderr}\n"
                    f"--- COMPILATION STDOUT ---\n{compile_process.stdout}"
                )
                return ExecutionResult(
                    success=False,
                    output="",
                    error=error_output,
                    execution_time=execution_time,
                )

            # Execute the compiled program
            if self.config.conda_env:
                run_command = ["conda", "run", "-n", self.config.conda_env, str(compiled_exe_path)]
            else:
                run_command = [str(compiled_exe_path)]

            completed_process = subprocess.run(
                run_command,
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
        """Validate Fortran code for basic syntax issues."""
        if not super().validate_code(code):
            return False

        # Basic Fortran-specific validation
        # Check for program/program end blocks or subroutines/functions
        if not ("program" in code.lower() and "end program" in code.lower()):
            # Check if it's a standalone program or function/subroutine
            has_subroutine = (
                "subroutine" in code.lower() and "end subroutine" in code.lower()
            )
            has_function = "function" in code.lower() and "end function" in code.lower()
            has_program = "program" in code.lower() and "end program" in code.lower()

            if not (has_program or has_subroutine or has_function):
                return False

        # Check for basic Fortran syntax elements
        if (
            ".f90" not in code
            and "program" not in code.lower()
            and "subroutine" not in code.lower()
        ):
            return False

        return True

    def preprocess_code(self, code: str) -> str:
        """Preprocess Fortran code before execution."""
        code = super().preprocess_code(code)

        # Remove code block markers if present
        code = self._remove_code_block_markers(code)

        return code

    def _remove_code_block_markers(self, code: str) -> str:
        """Remove Fortran code block markers (```fortran ... ```)."""
        pattern = r"```(?:fortran|f90|for)\\n([\\s\\S]*?)```"
        match = re.match(pattern, code.strip())
        if match:
            return match.group(1).strip()
        return code
