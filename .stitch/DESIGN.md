---
name: SourceCheck
colors:
  background: '#0a0f17'
  surface: '#0c0f17'
  surface-container: '#111827'
  surface-container-high: '#171c28'
  on-surface: '#f7eef0'
  on-surface-variant: '#c9b8bd'
  outline: '#958086'
  outline-variant: 'rgba(190, 220, 255, 0.16)'
  primary: '#e04a70'
  on-primary: '#ffffff'
  primary-container: '#c2184a'
  secondary: '#e04a70'
  tertiary: '#8fb8d3'
  success: '#34d399'
  warning: '#fbbf24'
  error: '#fb7185'
  info: '#67e8f9'
typography:
  display-hero:
    fontFamily: Sora
    fontSize: 56px
    fontWeight: '650'
    lineHeight: 64px
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Sora
    fontSize: 27px
    fontWeight: '650'
    lineHeight: 32px
    letterSpacing: -0.025em
  headline-md:
    fontFamily: Sora
    fontSize: 24px
    fontWeight: '650'
    lineHeight: 28px
    letterSpacing: -0.025em
  title-md:
    fontFamily: Sora
    fontSize: 17px
    fontWeight: '650'
    lineHeight: 24px
    letterSpacing: -0.025em
  body-base:
    fontFamily: Geist
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 26px
    letterSpacing: '0'
  body-sm:
    fontFamily: Geist
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 22px
    letterSpacing: '0'
  label-mono:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.1em
rounded:
  sm: 14px
  DEFAULT: 20px
  lg: 28px
  full: 9999px
spacing:
  unit: 4px
  xs: 8px
  sm: 12px
  md: 18px
  lg: 26px
  xl: 36px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 24px
---

# Design System: SourceCheck

## 1. Visual Theme & Atmosphere

SourceCheck is a deterministic permission-receipt desk dressed in liquid glass. It should feel like a calm, trustworthy instrument: deep midnight navy with a cool sky-blue aurora in the top-left, a faint warm cream echo in the top-right, and a soft burgundy bloom in the bottom-right for dark mode; a soft sky-blue-to-cream pastel wash with film grain for light mode. Two blurred translucent "glass peaks" drift slowly at the bottom corners like liquid sheets refracting the backdrop.

Density is **Daily App Balanced (5/10)**, variance is **Offset Asymmetric (6/10)**, motion is **Fluid CSS (6/10)**. Every surface is a readable pane first and a glass effect second: content sits in translucent tinted panels with a crisp specular rim, a soft inset highlight, and a pointer-tracked light spot. Hierarchy comes from weight, color, and spatial separation — never from decorative noise. The mood is precise, editorial, and quietly premium; the interface is a verification tool, not a marketing landing page.

## 2. Color Palette & Roles

### Primary Foundation

- **Midnight Ink** (`#0a0f17`) — Dark-mode canvas base; off-black, never pure `#000000`.
- **Night Glass** (`rgba(12, 15, 23, 0.54)`) — Default dark glass panel fill; `rgba(11, 13, 20, 0.78)` when a panel needs stronger legibility (scrolled nav, footer, skeleton fallback).
- **Aurora Sky** (`rgba(62, 136, 186, 0.52)`) — Top-left radial glow echoing the light backdrop's blue corner.
- **Burgundy Bloom** (`rgba(176, 38, 86, 0.36)`) — Bottom-right radial glow anchoring the brand accent in dark mode.
- **Sky Mist** (`#e6eef3`) — Light-mode canvas base.
- **Milk Glass** (`rgba(255, 255, 255, 0.42)`) — Light-mode glass panel fill; `rgba(255, 255, 255, 0.68)` for stronger panes.
- **Specular Edge** (`rgba(190, 220, 255, 0.16)` dark / `rgba(255, 255, 255, 0.62)` light) — 1px glass borders; brightened to `rgba(200, 228, 255, 0.36)` / `rgba(255, 255, 255, 0.9)` on active or hovered panes.

### Accent & Interactive

- **Signal Rose** (`#e04a70` dark / `#c2185b` light) — Single accent. Primary CTA fill, active nav pill, focus glows, chips, and links. Saturation stays below 80%; no neon outer glows.
- **Rose Ember** (`#ff9db2` dark / `#a3124a` light) — Accent text on dark glass (eyebrows, links, digest values, step numbers); darkens to crimson in light mode for contrast.
- **Deep Rose** (`#c2184a` dark / `#a3124a` light) — End stop of the primary button gradient; completes the tactile pressed-plastic look.

### Typography & Text Hierarchy

- **Warm Porcelain** (`#f7eef0` dark) / **Slate Ink** (`#1e2833` light) — Primary text, headings, active labels.
- **Soft Mauve** (`#c9b8bd` dark) / **Slate Soft** (`#3f4c5a` light) — Body copy, descriptions, secondary buttons.
- **Muted Mauve** (`#958086` dark) / **Slate Muted** (`#66717e` light) — Metadata, timestamps, helper text, placeholders. Used for supporting information only, never for primary body copy.

### Functional States

- **Verified Green** (`#34d399` dark / `#047857` light) — Verified permission badges, success banners, published status.
- **Review Amber** (`#fbbf24` dark / `#b45309` light) — Review-needed badges, quarantined rows, queue reason strips.
- **Restricted Rose** (`#fb7185` dark / `#be123c` light) — Rejected/restricted badges and error banners.
- **Stale Slate** (`#cbd5e1`) — Evidence-stale verdict tone.
- **Info Cyan** (`#67e8f9` dark / `#0e7490` light) — Reserved informational accents.

## 3. Typography Rules

- **Display:** **Sora** (variable) — Track-tight (`-0.025em`), weight 650. Used for page titles, card headings, stat numbers, brand text. Controlled scale via `clamp()`; never scream.
- **Body:** **Geist** (variable) — Relaxed leading (1.6), weight 400–600. Body copy caps around 65–68ch. Replaced Inter to give the product a more distinctive, contemporary voice.
- **Mono:** **JetBrains Mono** (variable) — Digests, URLs, step numbers, eyebrow labels, timestamps, table sub-keys, code.
- **Eyebrows:** Mono, uppercase, 0.74–0.75rem, 0.1em tracking, accent color.
- **Banned:** Inter, generic serif fonts (`Times New Roman`, `Georgia`, `Garamond`), pure black, oversized decorative gradient text.

### Hierarchy & Weights

| Role | Family | Size | Weight | Tracking |
|:---|:---|:---|:---|:---|
| Hero h1 | Sora | `clamp(2.1rem, 4.6vw, 3.5rem)` | 650 | -0.025em |
| Page h1 | Sora | `clamp(1.9rem, 3.5vw, 2.7rem)` | 650 | -0.025em |
| Summary h1/h2 | Sora | 1.55rem | 650 | -0.025em |
| Lead principle h2 | Sora | `clamp(1.3rem, 2.2vw, 1.6rem)` | 650 | -0.025em |
| Card h2/h3 | Sora | 1.05–1.2rem | 650 | -0.025em |
| Lede / body | Geist | 1.04rem / 1rem | 400 | 0 |
| Secondary copy | Geist | 0.9–0.95rem | 400 | 0 |
| Metadata / chips | Geist / Mono | 0.75–0.82rem | 500–600 | 0 / 0.02em |
| Digest / code | JetBrains Mono | 0.84em | 500 | 0 |

### Spacing Principles

- Base unit 4px; spacing steps 8/12/18/26/36px.
- Card padding: 26–28px desktop, 20–24px mobile; hero 48px desktop, 28px mobile; receipts 32–36px desktop, 24px mobile.
- Section gaps: 22–26px between major blocks; 14–20px inside grids.
- Text hierarchy is expressed through weight, color, and space before size.

## 4. Component Stylings

### Buttons

- **Primary:** Rose gradient with a subtle top glass highlight, 14px radius, min-height 42px (44px on coarse pointers), white text, soft rose-tinted shadow. Tactile press scale to 0.955 in 120ms; hover lift of 2px in 230ms spring.
- **Ghost / Secondary:** Translucent glass fill with 1px glass border and inset top highlight; brightens on hover; same radius and height.
- **Small variants:** 10px radius, 7px/12px padding, 0.8rem text; still reach 44px tap height on touch devices.
- **No** neon outer glows, no custom cursors, no more than one primary CTA per region.

### Cards & Panels

- **Glass window / info card / state card:** 28px radius, 1px glass border, layered `backdrop-filter` blur (26px, 185–190% saturation), diagonal specular sheen, inset rim highlight, deep diffused shadow. Pointer position feeds a radial light spot through `--glass-x` / `--glass-y`.
- **Editorial cards** (hero how-it-works): stay still on hover; only the border brightens. **Collection cards** (directory resources, queue items, stat tiles) lift 2px in 230ms spring with a deeper shadow.
- **Hero specimen:** Nested glass ticket (22px radius) with a mono "Specimen receipt" label, verified pill, and three key/value rows. Clearly labeled illustrative so it never poses as live data.
- **Receipt summary:** Pops in with a 410ms spring scale from 0.95 to 1; all receipts use the same glass language.

### Navigation

- Floating sticky glass pill, max-width 1092px, 24px radius, centered with 12–16px outer inset. Transparent wrapper so content scrolls beneath.
- Brand: 36px squircle mark (rose gradient glass) with shield-check icon; mark tilts -6° and scales 1.06 on hover.
- Links: pill-shaped, muted to primary text on hover, active link gets a glass accent capsule. Press scales to 0.96.
- Theme toggle: 38px glass squircle, sun/moon icon rotates 24° and scales on hover.
- **Mobile (≤640px):** pill becomes two rows — brand + toggle on top, four evenly distributed nav links below — avoiding horizontal overflow.

### Inputs & Forms

- Search/check field: glass container with 16px radius, search icon, mono input, embedded primary button. Focus-within applies an accent border, 4px rose halo, and a 1px lift.
- Admin/review inputs and selects: glass fill, 12px radius, 1px glass border, accent border + halo on focus. Labels sit above inputs with helper/error text below.
- Error banners: rose-tinted glass strip with icon; success banners: green-tinted glass strip.

### Domain-Specific Components

- **Verdict badge:** Pill with tone-specific tinted background and border (verified / review / restricted / stale); never decorative.
- **Receipt badge preview:** Hosted SVG badge rendered as-is with 3px radius so it reads as an official artifact.
- **Digest row / digest code:** Mono, accent-colored, wrapped anywhere; framed in a recessed dark/white glass strip.
- **Evidence list:** Two-column definition list (170px label column) with hairline dividers; collapses to stacked label/value on mobile.
- **Skeletons:** Layout-matched glass cards with shimmering 12px bars (30/50/60/70/80/100% widths) while directory, queue, and receipt pages load; no circular spinners. Screen-reader-only loading text remains for accessibility.
- **Empty states:** Centered composed card with an icon/mark, heading, explanatory line, and a primary action where useful.

## 5. Layout Principles

### Grid & Structure

- Page shell max-width 1140px with 24px side padding (16px on mobile); content is a single vertical grid with 22–26px gaps.
- Hero is an asymmetric split: 1.4fr copy column / 0.6fr specimen ticket (min 250px), collapsing to one column at ≤860px.
- "How SourceCheck works" is an asymmetric bento: a tall lead card spans two rows on the left (1.2fr), two supporting cards stack on the right (0.8fr). Collapses to a single column at ≤860px.
- Directory uses `auto-fill` cards with 300px minimum; summary/evidence columns are 1fr/1fr and collapse at ≤860px.
- Admin stat grid is 4 columns desktop → 1 column ≤860px.
- CSS Grid handles all layout; no percentage flexbox math.

### Whitespace Strategy

- Page top padding 44px desktop / 28px mobile; bottom 72px / 56px.
- Section rhythm 18–26px inside pages. Generous internal card padding is intentional; avoid card soup by using rows and dividers for dense admin tables.

### Alignment & Visual Balance

- Hero and page headers are left-aligned with a max 16ch headline and 68ch lede; no centered marketing hero.
- Numerals, digests, and metadata align in mono columns; card actions sit at the bottom of each resource card.

### Responsive Behavior & Touch

- Strict single-column collapse at ≤860px for hero, bento, receipt columns, and stats.
- All interactive controls reach a 44px minimum tap target under `(pointer: coarse)`.
- No horizontal page overflow; dense admin tables scroll inside their own wrapper.
- **Full-height rule:** use `min-height: 100vh`/`dvh` on the shell, never `height: 100vh`.

## 6. Motion & Interaction

- **Tokens:** `--duration-fast: 175ms` for frequent hover/focus/color feedback, `--duration-medium: 410ms` for entrances, `--duration-slow: 975ms` baseline for ambient drift. Easing: `--ease-standard` / `--ease-entrance: cubic-bezier(0.24, 1, 0.4, 1)`, `--ease-exit: cubic-bezier(0.3, 0, 0.6, 0.6)`, plus iOS spring `cubic-bezier(0.34, 1.56, 0.64, 1)` for tactile press/lift.
- **Hover states stay fast (175–230ms).** Long 600ms+ transitions are reserved for ambient background drift, not for cursor feedback.
- **Entrance choreography:** page roots fade/rise in 410ms; page children rise in 410ms with 35/70/105/140ms stagger delays so content never blocks interaction. Receipt summary pops with a spring.
- **Perpetual micro-motion:** background glass peaks drift slowly (24s/28s alternate, transform only); skeleton bars shimmer; pointer light spot follows the cursor via requestAnimationFrame.
- **Performance:** animate `transform` and `opacity` only; grain lives on fixed pseudo-elements; glass blur is reduced on small screens and removed when `backdrop-filter` is unsupported.
- **Reduced motion:** all travel, scale, drift, and hover lifts are removed; state changes cross-fade in place, opacity only, over 200ms linear.

## 7. Design System Notes for Stitch Generation

### Language to Use

Describe surfaces as "translucent night-glass panes over a midnight aurora" in dark mode and "milk-glass panes over a sky-blue-to-cream pastel wash" in light mode. Emphasize deterministic trust: crisp mono metadata, honest specimens, plain-English verdicts, one rose accent, and calm spacing. Avoid "futuristic neon", "cyberpunk", "glowing purple", or "glassmorphism everywhere" fluff — glass is a legibility treatment, not a gimmick.

### Color References

- Canvas: Midnight Ink `#0a0f17` (dark) / Sky Mist `#e6eef3` (light)
- Glass: Night Glass `rgba(12, 15, 23, 0.54)` / Milk Glass `rgba(255, 255, 255, 0.42)`
- Accent: Signal Rose `#e04a70` (dark) / `#c2185b` (light)
- Success: Verified Green `#34d399` / `#047857`
- Warning: Review Amber `#fbbf24` / `#b45309`
- Error: Restricted Rose `#fb7185` / `#be123c`
- Text: Warm Porcelain `#f7eef0` / Slate Ink `#1e2833`

### Component Prompts

1. "A floating sticky glass navigation pill on a midnight aurora background with a rose squircle shield logo, four pill links with an active glass capsule, and a sun icon theme toggle; on mobile it becomes two tidy rows inside the pill."
2. "An asymmetric hero on dark glass: left column with a mono eyebrow, Sora headline 'Permission receipts you can verify.' with the second phrase in rose, a Geist lede, and a glass search field with embedded rose 'Check permission' button; right column has a nested glass specimen receipt ticket with a verified green pill and mono rows for Resource, License, and Digest."
3. "A directory of resource receipt cards on translucent glass: each card has a small mono GitHub/URL chip, an MIT license chip, a Sora title, a two-line Geist description, mono metadata, and a primary 'View receipt' button; loading state shows six glass skeleton cards with shimmering bars."

### Incremental Iteration

- Keep one accent (rose) and one functional status family per verdict; never add a second competing CTA in the hero.
- When adding a page, reuse `glass-window` / `info-card` / `page-head` for surfaces, `eyebrow` + `h1` + `lede` for headers, and `page-enter`/`ios-rise` for entrance motion.
- Before shipping, verify both dark and light themes, mobile width (375px), keyboard focus rings, and `prefers-reduced-motion`.

## 8. Anti-Patterns (Banned)

- No emojis anywhere in the UI.
- No Inter font; no generic serifs.
- No pure black (`#000000`); use Midnight Ink.
- No neon or outer-glow shadows; no purple/blue neon gradients.
- No custom mouse cursors.
- No overlapping text or absolutely stacked content.
- No three equal feature cards in a row; use asymmetric bento or zig-zag layouts.
- No fake metrics, invented uptime/statistics, or unlabeled fake sample data.
- No centered marketing hero for this product.
- No "Elevate", "Seamless", "Unleash", "Next-Gen", "Scroll to explore", or bouncing chevrons.
- No slow hover transitions on high-frequency controls; no motion that blocks interaction.
- No generic circular spinners; use layout-matched skeletons.
