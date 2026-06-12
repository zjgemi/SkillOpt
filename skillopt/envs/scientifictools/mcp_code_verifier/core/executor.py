"""
Abstract base executor for code execution across different programming languages.
"""

import asyncio
import multiprocessing  # Add process monitoring
import logging  # Add logging support
from concurrent.futures import ProcessPoolExecutor
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ExecutionResult:
    """Result of code execution."""

    success: bool
    output: str
    error: str = ""
    execution_time: float = 0.0


@dataclass
class ExecutionConfig:
    """Configuration for code execution."""

    timeout: float = 10.0
    memory_limit: int = 16384  # MB default limit for verifier processes
    temp_dir: str = "/tmp"
    conda_env: Optional[str] = None  # Conda environment name to run code in


class CodeExecutor(ABC):
    """Abstract base class for language-specific code executors."""

    def __init__(self, config: Optional[ExecutionConfig] = None):
        """Initialize the executor with configuration."""
        self.config = config or ExecutionConfig()
        self.language: Optional[str] = None  # To be set by subclasses

    @abstractmethod
    async def execute_single(self, code: str, session_id: Optional[str] = None) -> ExecutionResult:
        """Execute a single code snippet."""
        pass

    @abstractmethod
    def get_file_extension(self) -> str:
        """Get the file extension for this language."""
        pass

    @abstractmethod
    def get_execution_command(self, file_path: str) -> List[str]:
        """Get the command to execute a file of this language."""
        pass

    async def execute_multiple(self, codes: List[str]) -> List[ExecutionResult]:
        """Execute multiple code snippets in parallel."""
        if not codes:
            return []

        def run_parallel_executions() -> List[ExecutionResult]:
            # Log initial process state for monitoring
            initial_processes = len(multiprocessing.active_children())
            logging.info(
                f"Starting execute_multiple with {len(codes)} codes, {initial_processes} existing processes"
            )

            try:
                with ProcessPoolExecutor(
                    max_workers=multiprocessing.cpu_count()
                ) as pool:
                    # Submit tasks and get concurrent.futures.Future objects
                    futures = []
                    for code in codes:
                        # Use pool.submit for individual task submission
                        future = pool.submit(
                            CodeExecutor._execute_single_wrapper,
                            args=(code, self.config.timeout),
                            executor=self,
                        )
                        futures.append(future)

                    # Collect results with timeout handling
                    results = []
                    for future in futures:
                        try:
                            result = future.result()
                            results.append(result)
                        except Exception as e:
                            # Handle any exceptions that occurred during execution
                            results.append(
                                ExecutionResult(
                                    success=False,
                                    output="",
                                    error=f"Process execution failed: {str(e)}",
                                    execution_time=0.0,
                                )
                            )

                    return results

            finally:
                # Log final process state for monitoring
                final_processes = len(multiprocessing.active_children())
                if final_processes > initial_processes:
                    logging.warning(
                        f"Potential zombie processes in execute_multiple: started with {initial_processes} processes, ended with {final_processes}"
                    )
                else:
                    logging.info(
                        f"Process cleanup successful in execute_multiple: started with {initial_processes} processes, ended with {final_processes}"
                    )

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, run_parallel_executions)

    @staticmethod
    def _execute_single_wrapper(
        args: tuple, executor: "CodeExecutor"
    ) -> ExecutionResult:
        """Wrapper for single execution in process pool."""
        import asyncio

        code, _timeout = (
            args  # timeout parameter is included for API consistency but not used
        )
        # Create a new event loop for the process
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(executor.execute_single(code))
        finally:
            loop.close()

    def validate_code(self, code: str) -> bool:
        """Basic validation for code (can be overridden by subclasses)."""
        if not code or not code.strip():
            return False
        return True

    def preprocess_code(self, code: str) -> str:
        """Preprocess code before execution (can be overridden by subclasses)."""
        return code.strip()

    def get_language(self) -> str:
        """Get the language this executor handles."""
        if self.language is None:
            raise ValueError("Language not set")
        return self.language
