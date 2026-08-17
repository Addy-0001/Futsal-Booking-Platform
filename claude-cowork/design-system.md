# Booksal Design System

Locked 2026-08-17. All three UI surfaces consume `claude-cowork/design/tokens.css`
(copied into each app as `src/assets/tokens.css` / `app/assets/tokens.css`).

## Design read

- **frontend/** (Nuxt): consumer marketplace, Nepal, mobile-first. Players book a court in
  under a minute, often on a phone, often on a slow connection. Trust and speed over spectacle.
  Dials: VARIANCE 6, MOTION 4, DENSITY 3.
- **admin/** + **superadmin/** (Vue): dense operational UI. Out of scope for landing-page
  taste rules. Governed by Emil Kowalski's craft principles: fast, quiet, no decoration.
  Dials: VARIANCE 3, MOTION 2, DENSITY 6.

## Color

One brand, one accent, applied identically everywhere. No section inverts.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--paper` | `#FAFAF7` | `#0F1412` | page background |
| `--surface` | `#FFFFFF` | `#161D1A` | cards, inputs, sheets |
| `--surface-2` | `#F2F2ED` | `#1E2724` | hover, subtle fills |
| `--line` | `#E3E3DC` | `#2A3531` | hairlines, borders |
| `--ink` | `#12180F` | `#F4F5F0` | primary text |
| `--ink-2` | `#5A625B` | `#A4AEA8` | secondary text |
| `--brand` | `#16624A` | `#2E9270` | brand, links, active nav |
| `--accent` | `#D9531E` | `#F2703A` | primary CTA, focus ring |
| `--danger` | `#B3261E` | `#F2685E` | destructive, errors |

Deep pine + burnt orange. Sports without the neon-gym cliché, and no AI-purple.
No pure `#000` or `#fff`. Dark mode follows `prefers-color-scheme` on the public site;
the panels are light-first with a dark override since they're used in daylight offices.

## Type

`Geist` (UI + display) and `Geist Mono` (numbers, times, IDs). Self-hosted via
`@fontsource-variable/geist`. Never `Inter`.

Times, prices, and phone numbers always render in `Geist Mono` with `font-variant-numeric:
tabular-nums` so a schedule grid doesn't shift as digits change.

Devanagari is not covered by Geist. When Nepali copy lands, pair with `Noto Sans Devanagari`
under the same scale.

## Shape

One radius scale, no exceptions: inputs and buttons `8px`, cards and sheets `12px`,
pills and avatars full. Never mix sharp and soft in one view.

## Motion

Emil's rules, encoded as tokens:

```
--ease-out:    cubic-bezier(0.23, 1, 0.32, 1)
--ease-in-out: cubic-bezier(0.77, 0, 0.175, 1)
--dur-press:   120ms   button feedback
--dur-fast:    160ms   tooltips, inline errors
--dur-base:    200ms   dropdowns, selects
--dur-slow:    260ms   modals, drawers
```

Rules that are not negotiable:

- Only `transform` and `opacity` animate. Never `height`, `width`, `top`, `left`.
- Never `ease-in` on UI. Never `transition: all`.
- Never animate from `scale(0)`. Entry starts at `scale(0.97)` with `opacity: 0`.
- Every pressable element gets `transform: scale(0.98)` on `:active`.
- Keyboard-initiated actions do not animate.
- Everything collapses to opacity-only under `prefers-reduced-motion: reduce`.
- Hover effects gated behind `@media (hover: hover) and (pointer: fine)`.

## Forms

Booking is a money path, so form craft is load-bearing:

- Label above input, always. Placeholder is never the label.
- Error text below the input, inline, tied via `aria-describedby`. Toasts only for transient.
- Focus ring is `2px` `--accent` at `2px` offset. Visible on keyboard, never removed.
- Every state ships: idle, focus, filled, loading, error, disabled.
- Submit buttons show a spinner in place and keep their width, so the layout never jumps.

## Accessibility floor

WCAG AA on every text/background pair, AAA on body copy where reachable. Every interactive
element reachable by keyboard with a visible focus state. Phone input is `type="tel"` with
`inputmode="numeric"` and `autocomplete="tel"`.
