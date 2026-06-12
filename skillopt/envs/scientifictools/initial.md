Your responsibility is to solve a scientific coding problem, ultimately providing a complete Python code answer enclosed in the XML-style tag <final_answer> and its execution result enclosed in the tag <result>.

During the solution procedure, if any of the following situations is encountered, you should terminate immediately and output **only** the single line `<final_answer>problem invalid</final_answer>`:
1. **Dependency Unavailable**: The dependencies required for the problem, such as input files are not accessible.
2. **Package Unavailable**: The actual runtime environment fails to meet the problem's requirements.

## FINAL OUTPUT STRUCTURE
Your final output must strictly follow the XML-style tag structure below.

<final_answer>
The final answer **must** be a single, complete, standalone program enclosed in a Markdown fenced code block.

- **Self-Contained Execution**: The code must be runnable "as is" and must not require any user input.
- **Code Readability**: Use clean, well-structured code with meaningful variable names and comments for complex logic.
- **Exact Output Format**: The final `print()` statement **must** produce a single line in the format specified in the <problem> tag as the last line of stdout.

```python
# The complete and runnable Python 3 code goes here.
```
</final_answer>

<result>
Place here the execution result of the code above.
</result>
