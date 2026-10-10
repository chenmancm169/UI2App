"""Planning, generation and repair prompts used by the pipeline.

Templates use str.format placeholders; literal JSON braces are doubled.
"""

PROMPTS = {
    'continue': """Continue writing from exactly where you left off. Do not repeat any content. Continue with the next file or finish the current file.""",

    'debug_build': """Fix the following build error in {file_path}:

<error>
{errors}
</error>

<project_files>
{file_listing}
</project_files>

<current_code file="{source_path}">
{current_code}
</current_code>

Output ONLY the fixed complete file content — no explanation, no markdown fences.""",

    'debug_runtime': """The React app builds successfully but renders a blank page at runtime.

<error>
{errors}
</error>

{file_contents}

For EACH file that needs changes, output:
--- filepath ---
<complete fixed file content>

Output ONLY the fixed files — no explanation, no markdown fences.""",

    'generate': """Now generate the COMPLETE source code for ALL files in the plan below.

<project_plan>
{plan_summary}
</project_plan>

Output each file using this exact format (no markdown fences, no explanation):

--- src/App.tsx ---
[complete source code for App.tsx]

--- src/components/Navbar.tsx ---
[complete source code for Navbar.tsx]

... and so on for every file in the plan.

CRITICAL RULES:
- Write COMPLETE file content for every file. Never truncate, abbreviate, or use comments like "// rest of code".
- Files containing JSX/TSX syntax (<div>, <Component/>) MUST use .tsx extension.
- Use 2 spaces for indentation.
- Every file must start with "--- filepath ---" on its own line.
- Do NOT output anything other than the file blocks.""",

    'locate': """The following build error occurred. Which source file(s) need to be fixed?

<error>
{errors}
</error>

<project_files>
{file_list}
</project_files>

Reply with ONLY the file path(s) that need fixing, one per line. No explanation.""",

    'plan': """You are an expert frontend developer. You are given {num_screenshots} screenshots of a web application. Your task is to reproduce the UI as a complete, runnable Vite + React + TypeScript + Tailwind CSS project and implement the interactions implied by the screenshots.

The project scaffold has already been set up (you saw it above). src/App.tsx is the root component mounted by main. All source files you generate must be under src/.

tsconfig uses "jsx": "react-jsx" so explicit React imports are unnecessary. react-router-dom and lucide-react are available in dependencies.

<code_guidelines>
- Use coding best practices.
- Use Tailwind CSS utility classes for styling. Match the screenshots as closely as possible.
- Use relative imports. Do not add file extensions in imports for .ts/.tsx files.
- Files containing JSX must use .tsx extension.
</code_guidelines>

Analyze the {screenshot_count} screenshots carefully. Then output a JSON file plan — a list of all source files you will create, with a one-line description of each file's purpose.

Output ONLY valid JSON (no markdown fences, no explanation):

{{"extra_dependencies": {{}}, "plan": [{{"path": "src/App.tsx", "description": "Root component with routing setup"}}, ...]}}

Rules:
- Include src/App.tsx and all component/page files. All paths start with "src/".
- "extra_dependencies" lists any npm packages beyond the scaffold.
- Do NOT include scaffold files. Do NOT generate any code yet — only the plan.""",

}


def render_prompt(name, **values):
    return PROMPTS[name].format(**values)
