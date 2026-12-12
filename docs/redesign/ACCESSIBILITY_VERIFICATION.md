# Accessibility Verification

## Keyboard Navigation & Roles
- Secondary navigation uses semantic `role="tablist"` and `role="tab"` with `aria-selected` on `/mission`, `/simulation`, `/hazards`, and `/explorer`.
- `PresentationShowcase` uses `role="dialog"`, `aria-modal="true"`, `aria-label="LUNARIS Presentation Mode"`, and supports `ArrowLeft`, `ArrowRight`, and `Escape`.
- `CommandPalette` opens on `Ctrl/Cmd + K` and closes on `Escape`.
- `GuidedExperienceBar` uses `role="region"` with `aria-label="Guided Experience Stepper"`.

## Reduced Motion
- `AppShell` sets `data-reduced-motion` on `<html>` from `reducedMotionPref` (`system` | `reduce` | `normal`).
- `globals.css` enforces reduced-motion media rules; `AppShell` bypasses `motion.div` transitions when `reducedMotionPref === "reduce"`.
- Verified via Vitest (`tests/obsidianUi07Ui10.test.tsx`) and Settings Accessibility section.
