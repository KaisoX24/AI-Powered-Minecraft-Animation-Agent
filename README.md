# AI-Powered Minecraft Animation Agent

> **Status:** Planning
> **Version:** 0.2.0
> **Project type:** Agentic AI / Animation Automation
> **Initial target:** Mine-imator

## 1. Project Overview

### Objective

Build an AI-powered system capable of creating Minecraft animations and cinematic video sequences through natural-language instructions.

Instead of relying on generative video models to produce the entire animation, the system will interact with existing animation software, initially targeting Mine-imator.

An LLM will act as an animation director, reasoning about scenes, characters, camera movements, timelines and animation sequences.

The LLM will interact with Mine-imator through a custom Python-based Model Context Protocol (MCP) server.

The animation software remains responsible for actual scene construction, animation and rendering.

### Core Idea

**Use AI for reasoning and existing animation software for deterministic visual production.**

This approach should provide better control over:

- Character and texture consistency.
- Scene composition.
- Camera movements.
- Animation timing.
- Object placement.
- Reproducibility.

## 2. Problem Statement

AI-generated Minecraft videos often suffer from visual inconsistencies.

Common problems include:

- Distorted Minecraft textures and models.
- Inconsistent character appearances.
- Incorrect environmental details.
- Unpredictable character movements.
- Poor scene continuity.
- Limited control over specific animation events.

Traditional video-generation models generate visual output directly, making precise control difficult.

This project explores an alternative: using an LLM to control a deterministic animation environment through structured tools.

## 3. Technology Decisions

The following decisions have been established for the initial implementation.

| Component | Decision |
|---|---|
| Animation software | Official Mine-imator (2.0+) |
| MCP server language | Python |
| MCP implementation | Official Python MCP SDK |
| Application communication | `.miproject` JSON engine + optional Win32 IPC (live reload / viewport capture) |
| Agent framework | LangGraph |
| LLM providers | Pluggable |
| Initial application scope | Official Mine-imator only |

### Architectural reasoning

- **Python:** Provides a suitable ecosystem for agent development, LLM integration and application orchestration.
- **`.miproject` JSON + Win32 IPC:** Official Mine-imator has no native scripting API or socket server, but its `.miproject` / `.miobject` / `.mimodel` files are plain-text JSON. Manipulating project files directly gives deterministic control over scenes, characters, cameras, lighting, and keyframes, while optional Win32 IPC (`WM_DROPFILES` / `PrintWindow`) enables live reloading and viewport inspection for thumbnails and animations.
- **LangGraph:** Provides explicit control over agent state, execution flow, tool calls and iterative feedback.
- **Official Mine-imator only:** Keeps the first implementation focused on unmodified official builds rather than maintaining a custom C++/GML fork.

These decisions can be revisited if technical research reveals significant limitations.

## 4. Proposed Architecture

The system will consist of four major components.

### 4.1 Agent / LLM Layer

Implemented using LangGraph.

Responsible for interpreting natural-language instructions and planning animation sequences.

Responsibilities:

- Understand user instructions.
- Break down requests into scenes.
- Plan character actions.
- Determine camera positioning and movement.
- Decide animation timelines.
- Select and invoke appropriate tools.
- Inspect execution results and correct mistakes.
- Maintain scene and execution context.

The agent should not directly manipulate application internals.

It communicates with the MCP server through MCP client functionality.

### 4.2 Custom MCP Server

Implemented in Python using the official MCP SDK.

The central interface between the LangGraph agent and the Mine-imator integration.

Responsibilities:

- Expose structured animation tools.
- Validate tool arguments.
- Route tool execution requests.
- Manage communication with the application adapter.
- Return structured results and errors.
- Provide scene inspection capabilities.
- Handle application communication failures.

The MCP server should remain independent of the LLM provider and LangGraph implementation.

### 4.3 Mine-imator Project & Desktop Adapter

Responsible for reading, validating, and writing official Mine-imator `.miproject` JSON files, with optional Windows desktop IPC for live feedback.

Responsibilities:

- Parse and serialize `.miproject` / `.miobject` JSON schemas without corrupting unknown fields.
- Manage atomic writes, schema validation, and timestamped backups/undo.
- Discover local Mine-imator installation assets (`Data/Minecraft` blocks, items, characters, transitions).
- Optionally stage/reload projects in a running official Mine-imator window (`WM_DROPFILES` / `recent.midata`).
- Optionally capture the Direct3D viewport (`PrintWindow`) for visual inspection of thumbnails and framing.

The adapter isolates `.miproject` schema details and OS-specific desktop IPC from the MCP tool definitions.

### 4.4 Animation Software

Initial target: Mine-imator.

It handles:

- Minecraft models and assets.
- Scene construction.
- Character rigs.
- Animation.
- Camera systems.
- Lighting.
- Rendering.

The project will initially target Mine-imator exclusively.

## 5. Architecture Overview

```text
                 USER
                   |
                   v
            LANGGRAPH AGENT
                   |
          Scene Planning
          Animation Reasoning
          State Management
          Tool Selection
                   |
                   v
              MCP CLIENT
                   |
              MCP Protocol
                   |
                   v
          PYTHON MCP SERVER
                   |
          Tool Validation
          Execution Routing
          Error Handling
                   |
                   v
         MINE-IMATOR ADAPTER
                   |
        .miproject JSON + Win32 IPC
                   |
                   v
         OFFICIAL MINE-IMATOR
                   |
          Scene Construction
          Animation
          Rendering
                   |
                   v
              OUTPUT
```

The architecture separates reasoning, tool execution and application communication.

## 6. Development Roadmap

### Phase 0 — Research and Technical Feasibility

**Goal:** Document the official Mine-imator `.miproject` format and desktop integration mechanisms.

Tasks:

- [x] Research existing Mine-imator MCP approaches (`Mine-imator-extended`, `.miproject` JSON engines, Win32 IPC).
- [ ] Inspect real `.miproject` files from the local official Mine-imator installation (Format 34/46+ schema).
- [ ] Map object types, timeline hierarchies, body-part naming, keyframe values, and transition names.
- [ ] Inspect Mine-imator's `Data/Minecraft` asset catalog structure.
- [ ] Test Win32 live-reload (`WM_DROPFILES` / `recent.midata`) and viewport capture (`PrintWindow`) on official Mine-imator.
- [ ] Document coordinate conventions, camera framing math, and schema invariants.

Deliverable: Technical feasibility report and documented `.miproject` schema reference.

### Phase 1 — Mine-imator `.miproject` Engine & Desktop Adapter

**Goal:** Establish reliable, deterministic `.miproject` read/write and optional live-preview control in Python.

Tasks:

- [ ] Set up the Python project and dependencies (`mcp`, `pydantic`, `pytest`).
- [ ] Implement `.miproject` JSON parser, serializer, and unknown-field preservation.
- [ ] Implement atomic writes, timestamped backups, and undo/rollback.
- [ ] Implement project validation (orphaned parent links, invalid IDs, missing assets).
- [ ] Implement asset discovery from the local Mine-imator `Data/Minecraft` directory.
- [ ] Implement optional Windows live-reload and viewport screenshot capture.

Deliverable: Standalone Python library capable of safely creating, modifying, and validating `.miproject` scenes.

### Phase 2 — Custom Python MCP Server

**Goal:** Expose Mine-imator operations through our own MCP interface.

Initial tool categories:

**Project Management**
- Get project status.
- Open project.
- Save project.

**Scene Management**
- Inspect scene.
- Create objects.
- Create characters.
- Remove objects.
- Select objects.

**Transformations**
- Set position.
- Set rotation.
- Set scale.

**Camera**
- Create camera.
- Set camera position.
- Set camera rotation.
- Configure camera targeting.

**Animation**
- Set timeline frame.
- Create keyframes.
- Modify keyframes.
- Configure interpolation.
- Inspect animation state.

**Output & Thumbnails**
- Capture viewport screenshot (for visual inspection).
- Generate single-frame thumbnail scenes (character pose, lighting, camera framing).
- Stage and open/reload project in official Mine-imator for final render.

The initial implementation should expose only verified capabilities.

Deliverable: Functional Python MCP server with documented tools.

### Phase 3 — Deterministic Animation Testing

**Goal:** Verify that the application can be controlled reliably without an LLM.

Test scenarios:

1. Create a basic Minecraft scene.
2. Add a character.
3. Position and rotate the character.
4. Create a camera.
5. Animate character movement.
6. Animate camera movement.
7. Render a preview.

Additional validation:

- Invalid object references.
- Invalid coordinates.
- Missing assets.
- Invalid keyframe values.
- Application disconnection.
- Rendering failures.

Deliverable: A reproducible programmatically generated Minecraft animation.

### Phase 4 — LangGraph Agent Integration

**Goal:** Introduce an LLM capable of operating the animation environment.

Responsibilities:

- Interpret user requests.
- Convert instructions into animation plans.
- Select appropriate MCP tools.
- Execute operations in a logical order.
- Handle tool errors.
- Inspect the resulting scene.
- Revise incorrect operations.

Initial agent workflow:

```text
User Request
     |
     v
Understand Request
     |
     v
Plan Animation
     |
     v
Select MCP Tools
     |
     v
Execute Operations
     |
     v
Inspect Scene
     |
     v
Evaluate Result
     |
     +----> Correct / Retry
     |
     v
Complete
```

Initial example:

User instruction:

"Make Steve walk towards a village, stop, and look at a nearby creeper."

Expected workflow:

1. Inspect the existing scene.
2. Create or locate Steve.
3. Create or locate the village and creeper.
4. Position the characters.
5. Create the required animation keyframes.
6. Configure camera framing.
7. Preview the result.
8. Correct any issues identified during inspection.

Deliverable: Natural-language-controlled Minecraft scene creation.

### Phase 5 — Scene Planning and Animation Intelligence

**Goal:** Move beyond individual tool calls towards coordinated animation sequences.

Potential capabilities:

- Multi-character scene planning.
- Character choreography.
- Camera direction.
- Animation timing.
- Scene transitions.
- Dialogue and character interactions.
- Environment composition.
- Multi-scene continuity.

The system should understand the relationship between actions rather than treating every tool call independently.

Deliverable: A system capable of planning and producing multi-event animations.

### Phase 6 — Automated Shorts Production

**Goal:** Turn animation generation into a complete video production pipeline.

Potential features:

- Story and script generation.
- Scene breakdown.
- Animation generation.
- Dialogue and voiceovers.
- Sound effects.
- Background music.
- Subtitle generation.
- Scene transitions.
- Final video composition.
- Vertical video rendering.

Deliverable: Complete Minecraft Shorts generated from a user-provided idea.

## 7. Technical Design Principles

### Deterministic Execution

The LLM should issue structured operations rather than directly generating visual content.

### Separation of Responsibilities

Keep agent reasoning, MCP tool execution and application communication separate.

### Observability

The agent should be able to inspect application state and understand the outcome of its operations.

### Validation

Validate operations before execution wherever possible.

### Recoverability

Support errors, retries and recovery from partially completed scene operations.

### Incremental Development

Every phase should produce something independently testable.

Avoid introducing agentic complexity before the underlying integration works.

### Controlled Tool Access

The LLM should only receive explicitly exposed operations. Application internals should remain behind the adapter.

## 8. Initial Project Structure

Proposed structure, subject to revision during implementation:

```text
minecraft-animation-agent/
│
├── src/
│   ├── agent/
│   │   ├── graph.py
│   │   ├── state.py
│   │   ├── nodes.py
│   │   └── prompts.py
│   │
│   ├── mcp_server/
│   │   ├── server.py
│   │   └── tools/
│   │
│   ├── mineimator/
│   │   ├── adapter.py
│   │   ├── project.py
│   │   ├── schema.py
│   │   ├── assets.py
│   │   └── win32_ipc.py
│   │
│   └── config/
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── docs/
│   ├── research/
│   ├── architecture/
│   └── protocol.md
│
├── PROJECT_PLAN.md
├── README.md
└── pyproject.toml
```

This is an initial organizational proposal, not a requirement to create every module immediately.

## 9. Risks and Unknowns

| Risk | Investigation |
|---|---|
| `.miproject` schema undocumented / version drift | Inspect real projects from target Mine-imator version and preserve unknown fields |
| Corrupting user projects on write | Use atomic writes, schema validation, and automatic backups |
| No native headless render CLI | Generate/reload `.miproject` and use Win32 IPC or manual export in official Mine-imator |
| Viewport capture / Win32 IPC fragility | Test `PrintWindow` / `WM_DROPFILES` against Direct3D 11 / Qt window; keep fallback to file-only mode |
| Animation & pose precision | Validate coordinate conventions, body-part offsets, and keyframe transitions deterministically |
| LLM planning errors | Introduce structured validation and scene-overview inspection before edits |

## 10. Initial Success Criteria

The first major project milestone is achieved when:

- Mine-imator can be controlled externally.
- Our Python adapter can communicate with the application.
- Our MCP server exposes working animation tools.
- A Minecraft character can be created and manipulated.
- Keyframes can be generated programmatically.
- A camera can be configured.
- A short animation can be rendered without manually constructing the scene.

The LangGraph agent is not required for this milestone.

## 11. Future Possibilities

Potential future extensions:

- Reusable animation templates.
- Animation asset libraries.
- Scene-level memory.
- Automated animation quality evaluation.
- More sophisticated visual feedback and correction.
- Multi-agent animation workflows.

These are exploratory ideas, not initial development requirements.

---

## Current Development Direction

**Immediate priority: Phase 0 — `.miproject` Schema & Official Mine-imator Inspection.**

The selected integration approach is a Python `.miproject` JSON engine with optional Win32 IPC (live reload and viewport capture) targeting unmodified official Mine-imator.

The MCP server will be implemented in Python using the official MCP SDK, and LangGraph will be used for agent orchestration once deterministic scene and thumbnail generation is functional.

The initial project scope is restricted to official Mine-imator.

The first implementation milestone is a reliable Python layer capable of generating a valid `.miproject` thumbnail scene and a short keyframed animation without requiring an LLM.
