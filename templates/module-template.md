# Module Template

> Template for creating shared module files in `modules/`

## Overview

Modules are reusable knowledge resources loaded by Claude via Read tool only when needed. They follow consistent structure, naming conventions, and sizing constraints to optimize Progressive Disclosure.

---

## Module Structure Template

```markdown
# {Module Name}

> {One-line purpose describing what this module provides}

## {Core Content Section 1}
{Tables, procedures, patterns, or reference data}

## {Core Content Section 2}
{Additional structured content as needed}

## 설계 원칙
- {이 모듈을 고칠 때 지킬 것 — 없으면 절을 두지 않는다}
```

---

## Module Naming Convention

| Pattern | Example | Use |
|---------|---------|-----|
| `{domain}-core.md` | fz-gpt-subcommands-core.md | Core protocols, absolute rules |
| `{domain}-registry.md` | intent-registry.md | Agent/capability registries |
| `{domain}-guide.md` | memory-guide.md | Policies, rules, constraints |
| `{function}.md` | mode-gate.md, pipelines.md | Functional modules, domain knowledge |
| `{reference}-refs.md` | domains/<언어>/plugin-refs.md | Reference collections, lookup tables |

---

## Pre-completion Checklist

- [ ] No list of the skills that read this module? (it drifts — search the path instead)
- [ ] Module content under 500 lines?
- [ ] Table of contents included if content is 100+ lines?
- [ ] Explicit absolute paths when referencing other files?
- [ ] One-line purpose clearly states module value?
- [ ] Each section has clear, descriptive heading?
- [ ] No skill-specific implementation details (only shared reference)?

---

## Guidelines

**When to Create a Module:**
- Knowledge needed across multiple skills
- Reference data larger than inline documentation
- Shared procedures or design patterns
- Domain-specific policies or constraints

**When NOT to Create a Module:**
- Skill-specific implementation details
- Content used by only one skill
- Frequently changing operational data
- Integration-specific configurations

**Best Practices:**
- Keep modules focused and single-purpose
- Use Korean for the 설계 원칙 section
- Structure with tables for lookup efficiency
- Reference modules by their full path: `modules/{module-name}.md`
