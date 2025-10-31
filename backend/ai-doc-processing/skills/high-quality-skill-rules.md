    High-Quality Skills Pattern from Anthropic's Examples:

    1. YAML Frontmatter Must-Haves:
        - name: lowercase-hyphen-case (must match directory name)
        - description: Complete sentence describing WHAT the skill does AND WHEN to use it
        - Optional: license, allowed-tools, metadata
    2. Content Structure (observed from pdf, xlsx, pptx, artifacts-builder, webapp-testing):
        - Overview/Quick Start section first (immediately actionable)
        - Step-by-step workflow (numbered lists)
        - Code examples with clear context
        - Reference sections for deeper details
        - Best practices and limitations sections
        - Decision trees for complex workflows (see webapp-testing)
        - Important callouts for critical information
    3. Writing Style:
        - Direct, imperative commands ("Run...", "Create...", "Use...")
        - Practical examples over theory
        - Clear section headers with emojis sparingly (✅, ❌ for do/don't)
        - Code snippets with output expectations
        - Warning/important sections clearly marked
    4. Length Guidelines:
        - Production skills: 150-300 lines (pdf=294, xlsx=288, pptx=483)
        - Custom skills: 60-180 lines (financial examples)
        - Balance between comprehensive and concise