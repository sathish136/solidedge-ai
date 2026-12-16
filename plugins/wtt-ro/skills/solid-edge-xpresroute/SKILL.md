---
name: "solid-edge-xpresroute"
description: Build and troubleshoot Siemens Solid Edge XpresRoute automation for both piping and bent tubing, especially WTT treatment-plant and skid assemblies. Use for 3D sketch creation, piping routes, fitting insertion with assembly mates, nozzle connections, fittings placement, tube bends, assembly updates, BOMs, cut lists, bend tables, and version-verified Solid Edge API or assisted UI workflows. Exclude unrelated PLC automation and building architecture.
---

# Solid Edge XpresRoute Automation

## WTT default workflow

**MANDATORY first:** read [wtt-mandatory-rules.md](references/wtt-mandatory-rules.md) before any WTT piping work. Its rules (sketch linked to equipment, screen-method driving dims, WTT library only, inline fittings by relationships, flange/valve rules, one correction at a time) override everything below.

Use Solid Edge 2026 and RO skid piping as the current user-confirmed starting context; verify the build and available capabilities at execution time. Do not ask again for the major release or first application unless the user changes them.

Then use [wtt-central-skillset.md](references/wtt-central-skillset.md): task -> command -> module -> proving test, verified SE 2026 facts, library paths, test catalog and open items. Start every WTT test route with `python -m pipeapi.quick_route spec.json`.

Implement the user's sequence as three distinct stages: **3D sketch → piping route → fitting insertion using assembly relationships (mates)**. Read [three-stage-routing.md](references/three-stage-routing.md) for all three stages and their acceptance criteria. The user's own designer procedure (fixed start, fixed/open end, Piping Options browse `Z:\WTT-SE NEW LIBRARY`, butt weld, Pipe on the sketch) is in [wtt-xpresroute-procedure.md](references/wtt-xpresroute-procedure.md) and wins over generic guidance. Keep each stage independently runnable and inspectable inside this single coordinated skill. Follow subsequent user explanations as the authoritative process, incorporating their concrete selections, offsets, and mate sequence rather than imposing a different workflow.

Use [open-source-references.md](references/open-source-references.md) to discover reusable community code. Do not claim that a linked sample is integrated, tested, or compatible with 2026 until inspected and verified.

## After every chat (mandatory, user 04-12-2026)

Before finishing, add the chat's learnings (facts, failures, workarounds, user decisions, new tests/open items) to `references/wtt-central-skillset.md` (session log) and new rules to `references/wtt-mandatory-rules.md`, then deliver the updated skill to the user. Results are shown in the user's visible Solid Edge 2026.

## Establish the job

Treat this as an automation-building workflow, not an already-connected CAD controller. Distinguish code prepared, code compiled, CAD execution tested, and manufacturing output checked. Never claim Solid Edge execution without evidence from a connected Windows installation.

Cover both rigid piping with separate fittings and continuously bent tubing. Infer the branch from the task; ask only when ambiguous. Read existing project inputs before requesting information already supplied.

Collect the minimum blocking inputs: Solid Edge release/build; XpresRoute availability; Windows execution access; source assembly and referenced parts; one example desired result. For a first conversation, ask for the release and first assembly/use case together. Progress with specifications and input validation while CAD access is unavailable.

Read [implementation.md](references/implementation.md) before generating code or designing an integration. Consult [inputs-and-checks.md](references/inputs-and-checks.md) for route data and acceptance checks.

## Build the workflow

1. Inspect the assembly, project rules and available component library. Preserve WTT tags, naming, equipment positions, coordinate system and drawing conventions. Do not infer missing geometry from a P&ID alone.
2. Create a compact capability table for this installation: operation, verified API member or UI command, source/version, and execution status. Verify members and signatures against installed SDK/type libraries or release-matched Siemens documentation. Treat older documentation as discovery guidance only.
3. Separate input loading, normalization, geometric route planning, CAD adapter, reporting and validation. Make route IDs stable so reruns update intended objects instead of duplicating them. Provide a dry-run plan before CAD mutation.
4. For piping, establish nozzle ports and route waypoints, select exact compatible pipe and fitting records, account for fitting take-outs and joint allowances, then create paths/components using verified capabilities. Retain flange and valve access envelopes and required slope.
5. For tubes, establish OD, wall thickness, material, centreline bend radius, end directions, tangent lengths and machine constraints. Build continuous tangent geometry and verify adjacent bends fit. Keep model-derived bend data separate from machine-specific corrected instructions.
6. Prefer a verified supported API for automation. If a needed routing operation is not exposed or cannot be verified, provide an explicit assisted UI step or a clearly marked unimplemented adapter. Do not invent API methods or silently substitute generic swept solids for native XpresRoute features.
7. Run a small route first in a copied assembly with its referenced files. Check rerun behavior, then expand to the requested batch. Preserve source assemblies and avoid changing shared catalog parts.
8. Regenerate and inspect results; export the requested BOM, cut list, bend data or drawings only through verified capabilities. Include unresolved items and evidence of validation.

## Output

Deliver concise setup and run instructions, complete source files, configuration/input examples and a test result summary when code is requested. Use the user's requested language and packaging; for WTT, offer source as .txt when appropriate, and ZIP only if requested. Persist normal deliverables using the available file workflow. Do not bundle credentials, machine-specific confidential paths or unlicensed catalog content.

Report limitations precisely: a successful syntax check is not a successful CAD run; a valid centreline is not proof of clearance; a geometric bend table is not a validated CNC program. Ask for engineering or machine data only when required to resolve a concrete gap.
