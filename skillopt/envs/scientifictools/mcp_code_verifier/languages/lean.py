"""
Lean language executor for MCP Code Verifier.
"""

import shutil
import subprocess
import time
import traceback
import uuid
from pathlib import Path
from typing import List, Optional  
import os

from ..core.executor import CodeExecutor, ExecutionConfig, ExecutionResult

def get_lean_paths():
    lake_path = os.getenv("VERIFIER_LAKE_PATH")
    mathlib_path = os.getenv("VERIFIER_MATHLIB_PATH")

    if not lake_path:
        raise EnvironmentError("Environment variable VERIFIER_LAKE_PATH is not set.")
    if not mathlib_path:
        raise EnvironmentError("Environment variable VERIFIER_MATHLIB_PATH is not set.")

    return lake_path, mathlib_path

class LeanExecutor(CodeExecutor):
    """Executor for Lean code."""

    def __init__(self, config: Optional[ExecutionConfig] = None): 
        super().__init__(config)
        self.language = "lean"

    def get_file_extension(self) -> str:
        """Get the file extension for Lean files."""
        return ".lean"

    def get_execution_command(self, file_path: str) -> List[str]:
        """Get the command to execute Lean files."""
        return ["lean", str(file_path)]

    async def execute_single(self, code: str, session_id: Optional[str] = None) -> ExecutionResult:
        """Execute a single Lean code snippet."""
        # if not self.validate_code(code):
        #     return ExecutionResult(
        #         success=False,
        #         output="",
        #         error="Code validation failed: empty or invalid code",
        #     )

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
            temp_file_path = session_dir / f"script{self.get_file_extension()}"

            lake_path, mathlib_path = get_lean_paths()

            # Write code to temporary file
            with open(temp_file_path, "w", encoding="utf-8") as f:
                f.write(code)

            # 🆕 构建 LEAN_PATH —— 包含 mathlib 本身 + 所有依赖包
            lean_paths = []

            # 1. 添加 mathlib 主库路径（编译后的 .olean 文件位置）
            mathlib_build_path = Path(mathlib_path) / ".lake" / "build" / "lib" / "lean"
            if mathlib_build_path.exists():
                lean_paths.append(str(mathlib_build_path))
            else:
                raise RuntimeError(f"mathlib build path not found: {mathlib_build_path}")

            # 2. 添加所有依赖包路径（.lake/packages/xxx/build/lib/lean）
            packages_dir = Path(mathlib_path) / ".lake" / "packages"
            if packages_dir.exists():
                for pkg_dir in packages_dir.iterdir():
                    if pkg_dir.is_dir():
                        pkg_build_path = pkg_dir / ".lake" / "build" / "lib" / "lean"
                        if pkg_build_path.exists():
                            lean_paths.append(str(pkg_build_path))
                        else:
                            print(f"⚠️ 警告：包 {pkg_dir.name} 的 build 路径不存在：{pkg_build_path}")
            else:
                raise RuntimeError(f"packages directory not found: {packages_dir}")

            # 3. 合并为 LEAN_PATH（用 : 分隔）
            lean_path_str = ":".join(lean_paths)

            # 4. 设置环境变量
            environment_vars = os.environ.copy()
            environment_vars["LEAN_PATH"] = lean_path_str

            # 5. 执行 Lean 代码
            completed_process = subprocess.run(
                [lake_path, "env", "lean", str(temp_file_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=environment_vars,
                cwd=session_dir  # 确保在临时目录执行
            )

            execution_time = time.time() - start_time

            stderr_str = completed_process.stderr.strip()
            stdout_str = completed_process.stdout.strip()

            print(stderr_str)

            if completed_process.returncode != 0:
                # error_output = (
                #     f"Execution failed with return code {completed_process.returncode}.\n"
                #     f"--- STDOUT ---\n{completed_process.stdout}\n"
                #     f"--- STDERR ---\n{completed_process.stderr}"
                # )
                return ExecutionResult(
                    success=False,
                    output="",
                    error=stdout_str,
                    execution_time=execution_time,
                )
            if not stdout_str:
                return ExecutionResult(
                    success=True,
                    output="",
                    error="",
                    execution_time=execution_time,
                )
            lines = stdout_str.splitlines()
            return ExecutionResult(
                success=True,
                output=lines[-1].strip(),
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
        """Validate Lean code for basic syntax issues."""
        if not super().validate_code(code):
            return False

        # Basic Lean-specific validation
        try:
            compile(code, "<string>", "exec")
            return True
        except SyntaxError:
            return False

    def preprocess_code(self, code: str) -> str:
        """Preprocess Lean code before execution."""
        code = super().preprocess_code(code)

        # Remove code block markers if present
        code = self._remove_code_block_markers(code)

        return code

    def _remove_code_block_markers(self, code: str) -> str:
        """Remove Lean code block markers (```lean ... ```)."""
        import re

        pattern = r"```(?:lean)\n([\s\S]*?)```"
        match = re.match(pattern, code.strip())
        if match:
            return match.group(1).strip()
        return code