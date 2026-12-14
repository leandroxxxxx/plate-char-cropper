# Specifications Guide (`specs/`)

## Purpose

This folder organizes the evolution of **PlateChar Annotator** into **one short, self-contained Markdown file per stage**. The goal is to keep history clean and provide direct, contradiction-free context for both human review and new AI sessions.

## Structure & Naming

- `README.md`: this organization guide and the permanent project assumptions.
- `NN-short-name.md`: specification for a single stage/task, lowercase and hyphenated (e.g., `01-disable-rectangles.md`, `02-next-feature.md`).

**Golden rule:** never append new tasks inside a finished stage's specification. Whenever a new block of work arises, create the next numbered file (`NN-...md`) and, at most, update the status or outcome notes of the previous stage.

## Permanent Project Assumptions

- **Language & style:** all specs, code, and comments must be written in **English**. Always prefer the smallest change that fulfills the scope; when ambiguous, adopt the simplest option and document the assumption.
- **Architecture:** PySide6 desktop GUI (`src/platechar_annotator/ui/`) is separated from GUI-free `models/` and `services/` (Pillow image loading and cropping).
- **Coordinates & positions:** rectangles use original-image pixel coordinates (1:1 scene) and fixed 1-based character positions (`1..7`, left to right).

## How to Create a New Task (Template)

Copy the template below when creating a new `specs/NN-short-name.md` file:

````markdown
# NN - <Short task name>

Status: Planned | In Progress | Done

## Goal
<2 to 3 lines explaining the problem this stage solves.>

## Decisions & Assumptions
- <Stage-specific decisions, measurements, or constraints.>
- <Reference to permanent assumptions in `README.md` that apply here.>

## Scope (What to Do)
1. ...
2. ...

## Out of Scope
- ...

## How to Validate
1. ...
2. ...

## Notes & Results
*(Optional — fill in after execution with measurements, observed failures, and adjustments.)*
````

## Best Practices

- **One clear goal per file:** if a task grows too large or mixes independent deliverables, split it into `NN` and `NN+1`.
- **Make "Out of Scope" explicit:** this avoids unrequested extra work and keeps the focus on rapid prototyping.
- **Use concrete numbers:** specify dimensions, thresholds, aspect ratios, file names, and expected CLI flags.
- **State simple assumptions:** when a detail is open, record the chosen default rather than leaving it ambiguous.
- **Keep the index below up to date:** when creating or completing a stage, add it or update its status in the index.

## Stage Index

*(Stages are listed below starting from `01` as they are created; prior ad-hoc work, if any, is tracked outside `specs/`.)*

| Stage | Specification | Status |
| :---: | :--- | :--- |
| 01 | [01-disable-rectangles.md](01-disable-rectangles.md) | Done |
