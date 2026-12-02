# DESIGN.md: SmartPOS (Swiss Ledger)

Design Read: Reading this as: Point of Sale and inventory management web app for Indonesian retail/UMKM cashiers, in a Minimalist Swiss Ledger style, dial ENERGY 2 / RHYTHM 2 / MOTION 1.

## Dials

- **ENERGY: 2 (Balanced)**: Crisp monochrome structure with a single deep-teal accent (`#0F766E`), generous breathing room, and tactile cashier controls.
- **RHYTHM: 2 (Consistent with deliberate breaks)**: Dominant hero revenue metric paired with quiet supporting counters, sticky split-pane Kasir workspace, and clean data tables.
- **MOTION: 1 (Restrained)**: 120ms ease micro-transitions on hover, focus, and drawer slide. Respects `prefers-reduced-motion: reduce`.

## Identity Motif

- **Precision Cashbook**: Hairline `1px solid #E6E5E0` borders, `0 1px 2px rgba(17, 22, 21, 0.04)` subtle top-lit elevation, and `tabular-nums` alignment across every Rupiah figure and SKU code.

## Color Tokens (WCAG AA Verified)

- **Canvas (`--bg-canvas`)**: `#F8F8F6`
- **Surface (`--bg-surface`)**: `#FFFFFF`
- **Surface Subdued (`--bg-subtle`)**: `#F2F1EC`
- **Sidebar (`--bg-sidebar`)**: `#111615`
- **Sidebar Text (`--text-sidebar`)**: `#D4DFDC`
- **Primary Ink (`--text-primary`)**: `#161816`
- **Muted Ink (`--text-muted`)**: `#525651`
- **Primary Accent (`--accent`)**: `#0F766E`
- **Accent Hover (`--accent-hover`)**: `#0D5E58`
- **Accent Tint (`--accent-soft`)**: `#EBF6F4`
- **Border (`--border`)**: `#E6E5E0`
- **Border Strong (`--border-strong`)**: `#CBC9C0`
- **Semantic Danger**: `#B91C1C` on `#FEF2F2`
- **Semantic Warning**: `#92400E` on `#FEF3C7`
- **Semantic Success**: `#166534` on `#DCFCE7`

## Major Decisions (R-31)

1. **Color**: Obsidian-slate rail + alabaster canvas + single deep-teal accent keeps focus on cashier speed and numeric legibility without visual noise.
2. **Hierarchy**: `Pendapatan Hari Ini` uses larger typographic scale and soft `#EBF6F4` surface instead of an AI-style left border stripe (U23/U24).
3. **Kasir Ergonomics**: Sticky cart panel, 1-click category filter pills, live in-cart product badges, `/` search shortcut, and quick cash presets (`Uang Pas`, `Rp20.000`, `Rp50.000`, `Rp100.000`) cut checkout clicks in half.
4. **Copy Discipline**: Removed redundant subtitles and decorative chrome (`unslop-ui` U3/U4/U24); tables hide headers when empty (`refactoring-ui` §8.4).
