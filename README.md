# .agentfile format

A `.agentfile` (or `.agentfile.zip`) is a ZIP archive containing one editable agent definition. An author can send the archive to another person, who can inspect it, use the skills their host supports, edit one instruction, and send the agent back without losing the rest of the package.

### Pack your current agent

Copy and send this prompt to an agent to pack itself into an `.agentfile`:

```text
Pack yourself into an agentfile following the specification at https://github.com/clride/.agentfile
```

Here's an example of an agentfile:

```text
editor.agentfile
├── manifest.json
└── soul.md
```

```json
{
  "specVersion": "0.1",
  "name": "Editor",
  "version": "1.0.0"
}
```

`soul.md` contains information on the personality of the agent.

## 1. Conformance

**MUST** marks a requirement, **SHOULD** marks a recommendation, and **MAY** marks a choice. A **writer** creates or re-exports archives. A **reader** imports them. A **host** activates an imported agent or skill. An application can implement any combination of these roles. Inspection and editing require no model or code runtime.

## 2. Archive

Writers MUST produce a single-volume, unencrypted ZIP with the extension `.agentfile`. Entries MUST use Store (method 0) or Deflate (method 8). Readers MUST support both. An archive MUST contain exactly one regular file at each of the case-sensitive paths `manifest.json` and `soul.md`. A wrapper directory is invalid. [ZIP format](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT)

- Paths MUST be relative and use `/` as the separator. Each component MUST contain only ASCII letters, digits, periods, underscores, and hyphens. Empty components, `.`, `..`, and components ending in a period are invalid. The single trailing slash on a directory entry is a delimiter.
- For cross-platform extraction, a component’s part before its first period MUST NOT equal `CON`, `PRN`, `AUX`, `NUL`, `COM1` through `COM9`, or `LPT1` through `LPT9`, ignoring case.
- Readers MUST reject duplicate entries, file/directory conflicts, and paths that differ only by ASCII case, including conflicting spellings of parent directories. The canonical root names `LICENSE`, `manifest.json`, `soul.md`, `skills`, `conversations`, and `memory` are reserved in every case variant. If present, `LICENSE` MUST be a regular file and `skills`, `conversations`, and `memory` MUST be directories.
- Regular files and directories are the only permitted entry types. Explicit directory entries are optional. Readers MUST reject links and special files, verify entry integrity before accepting an import, and ensure extraction stays inside a fresh or isolated package root.
- All regular files except the root `avatar.png` MUST contain UTF-8 text without NUL characters. Code MUST be supplied as source. Compiled executables, bytecode, native libraries, nested archives, other binary assets, and text encodings of binary payloads are prohibited. The language and filename extension of source files are unrestricted within the path rules. UTF-8 validation establishes the encoding only. A writer remains responsible for what it bundles.

### Optional profile picture

A package MAY include one profile picture at the archive root. The exact filename selects the format, so no manifest field is needed. Use `avatar.png` for a PNG image or `avatar.svg` for a self-contained UTF-8 SVG with the SVG namespace and no DOCTYPE declaration. Both names are reserved case-insensitively and MUST use the spelling shown. Readers MUST reject conflicting avatars and files whose contents do not match their format. Authors SHOULD use a square image with the subject centered for circular crops.

Hosts MUST display SVG only in an isolated image renderer with scripts, interaction, and external resource loading disabled. A host that cannot safely render a picture MUST use a fallback. Re-exporters MUST preserve the original bytes of an unedited picture even if the host only displays a thumbnail or fallback.

### Optional package license

A package SHOULD include a root `LICENSE` file containing nonblank license text, especially before sharing. When adding a license without an explicit choice, authors SHOULD use the MIT License and fill in the copyright year and holder. Authors MAY select another license. If `LICENSE` is present, it MUST be a nonblank regular file using the exact uppercase spelling. Re-exporters MUST preserve existing licenses and bundled third-party notices when unedited.

### Optional conversations and memory

A package MAY include `conversations/` and `memory/` directories at the archive root for bundled conversation history and persistent memory. Both names are reserved case-insensitively and MUST be directories using the exact lowercase spelling if present. Their files MUST follow the archive’s path and UTF-8 text rules (for example, Markdown or JSON files).

Because conversations and memory often contain personal data, writers MUST exclude them from default exports unless explicitly included by the user and MUST never include credentials or secrets. Readers and re-exporters MUST preserve unedited files in `conversations/` and `memory/` just like other package files.

## 3. Manifest

`manifest.json` MUST be a UTF-8 JSON object without a byte-order mark. Object keys MUST be unique at every depth. A reader MUST validate the fields below and accept additional fields. [JSON format](https://www.rfc-editor.org/rfc/rfc8259) · [Manifest schema](manifest.schema.json)

| Field | Required | Meaning |
|---|---|---|
| `specVersion` | Yes | Exact string `"0.1"` for this first version. Selects the format reader. |
| `name` | Yes | Nonblank display name. Different agents may share a name. |
| `version` | Yes | Nonblank author-assigned release string. Hosts MUST treat it as opaque. |
| `description` | No | Nonblank one-line summary for preview and discovery. |
| `requires` | No | Array of distinct, nonblank, case-sensitive feature identifiers. Omission means an empty array. |

Core 0.1 needs no feature identifiers. Extension authors SHOULD use identifiers under a domain they control, such as `org.example.review-mode`. An author MUST list an extension in `requires` when correct agent-wide behavior depends on it. Unknown optional fields are inert. A host that lacks a required feature MUST identify it and keep the agent inactive. The reader MUST still allow inspection and lossless re-export of an otherwise valid 0.1 package.

A reader encountering an unsupported `specVersion` MUST report that version and MUST NOT activate the package under 0.1 rules. It MAY offer to keep the original archive intact.

## 4. Instructions and skills

`soul.md` MUST contain nonblank Markdown text. It supplies the agent-wide instructions whenever the host uses the agent. The model, credentials, tools, and authority to use them come from the host.

Skills are optional. Each immediate child of `skills/` MUST be a directory containing a regular file named `SKILL.md`. The directory name is the package-local skill ID. Readers discover skills from these paths. No manifest index is required.

```text
editor.agentfile
├── LICENSE
├── manifest.json
├── soul.md
├── avatar.svg
└── skills/
    └── count-words/
        ├── SKILL.md
        └── scripts/
            └── count.py
```

Each `SKILL.md` begins with YAML front matter between lines containing exactly `---`, followed by Markdown instructions. Readers MUST accept LF and CRLF line endings and parse front matter as data. The header MUST be a mapping with unique string keys. The `name` and `description` fields follow the Agent Skills conventions below. Authors can reuse existing text-only skills that meet these package rules. [Agent Skills specification](https://agentskills.io/specification) · [YAML 1.2](https://yaml.org/spec/1.2.2/)

- `name` MUST equal the directory name and contain 1–64 lowercase ASCII letters, digits, or hyphens. Leading, trailing, and consecutive hyphens are invalid.
- `description` MUST be a nonblank string of at most 1,024 Unicode code points describing what the skill does and when to select it.
- `compatibility` MAY describe environment requirements in human-readable text. For a required interpreter, the author MUST also declare `agentfile-runtime` under the string-to-string `metadata` mapping. The initial identifiers are `python3` (Python 3) and `node` (Node.js). Other identifiers are permitted and compared exactly. Detailed version or library constraints belong in `compatibility`.

For the example above, `skills/count-words/SKILL.md` contains:

```markdown
---
name: count-words
description: Count words when the user asks for an exact whitespace-delimited count.
compatibility: Requires Python 3 and its standard library.
metadata:
  agentfile-runtime: python3
---
Pass the supplied text on standard input to `scripts/count.py`. Report the resulting count.
```

The example uses this complete `scripts/count.py` file.

```python
import sys

print(len(sys.stdin.read().split()))
```

A host MAY select a skill explicitly or automatically. Only a selected skill’s body supplies task-specific instructions. The soul continues to apply. Supporting files are read as needed. Local document references resolve relative to the referring file and MUST stay inside the package. Authors MUST bundle everything needed to load the instructions offline. A link to an external reference is allowed.

A host MUST identify a missing or unrecognized declared runtime and mark that skill unavailable. Other skills and the soul remain usable. A host MAY decline execution on additional compatibility or permission grounds. A file extension, executable bit, shebang, tool hint, or runtime declaration never grants execution permission.

## 5. Import, edit, and export

1. **Validate and preview.** Before activation, a reader MUST make the name, release, soul, skill list, runtime declarations, and unmet requirements available for inspection. Opening, importing, or previewing MUST NOT execute bundled code, install dependencies, fetch remote content, or grant permissions. Readers MAY impose documented resource limits and MUST report when a limit prevents import.
2. **Create an independent copy.** Import MUST leave the source archive intact. A matching name or filename MUST NOT silently overwrite an existing agent. A host MAY activate the copy once the user selects it and the package-wide requirements are met.
3. **Preserve edits precisely.** An import/export implementation MUST preserve the path and decompressed bytes of every unedited regular file, including unfamiliar source files and extension files. This includes `manifest.json` when it is untouched. Editing a known manifest field MUST preserve all other JSON values recursively, including number values and array order. Editing known skill metadata MUST likewise preserve unedited metadata values and the body. An implementation unable to preserve a value MUST decline the edit, explain which value it cannot preserve, and leave the imported copy intact.
4. **Write a portable archive.** Explicitly deleted files stay deleted. ZIP ordering, compression, timestamps, permissions, and empty directory entries MAY change provided the resulting package is still valid. Writers MUST assemble exports from package content. Host-held credentials, conversation history, memory, permission grants, and runtime caches MUST be excluded from default exports. When an agent exports itself, it SHOULD ask the user if it is unsure whether to include conversation history or memory (under `conversations/` and `memory/`) and warn that the resulting `.agentfile` may contain personal data.

## 6. Conformance cases

Each row starts with a fresh copy of the corresponding example. “Reject” means the reader reports the invalid package and commits no partial import.

| Input or operation | Required result |
|---|---|
| Import the two-file example. | Preview succeeds with zero skills. |
| Add either avatar and edit only the soul. | Preserve the original image bytes on export. |
| Include both avatars or rename a text file to `avatar.png`. | Reject each archive. |
| Include a blank `LICENSE` or lowercase `license`. | Reject each archive. |
| Include a regular file named `conversations` or `memory`, or uppercase `Memory/`. | Reject each archive. |
| Import the word-count example on a host without Python. | Preview succeeds. The host can activate the agent and identifies `count-words` as unavailable. |
| Add a valid, unfamiliar `.lua` source file and a nested unknown JSON field. Edit only `soul.md` and re-export. | The Lua file, manifest, and all other untouched files match the original bytes at their original paths. |
| Edit `name` in a manifest containing `"org.example.settings": {"levels": [3, 1]}`. | The extension object and its array order survive. |
| Add an unsupported identifier to `requires`. | Inspection and re-export succeed. Agent activation is blocked with the identifier reported. |
| Add both `notes/A.md` and `Notes/b.md`, or add a path with a `..` component. | Reject each archive. |
| Add a symlink, a compiled binary, or a duplicate manifest key. | Each violates the format. Reject detected violations. |
| Import the example with a script that would write a file if invoked. | Import and preview produce no script side effects. |
