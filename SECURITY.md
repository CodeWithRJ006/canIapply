# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in CanIApply, please report it responsibly by opening a private security advisory on GitHub (`Security` -> `Advisories` -> `New draft security advisory`) or contacting the maintainer directly.

Please **do not** open a public GitHub issue for security vulnerabilities.

## Scope & Privacy Guarantees

- **Resume Data:** Candidate resume text is never stored in the database, browser storage (`localStorage`, `sessionStorage`, cookies), or application logs. Only SHA-256 hashes are persisted.
- **Session Cookies:** The `sid` cookie contains only an opaque UUID.
- **Untrusted Input:** Job descriptions and resume text are treated as untrusted data, wrapped in delimiters in LLM prompts, and never used to bypass SQL `WHERE` filters or code-computed verdicts.
