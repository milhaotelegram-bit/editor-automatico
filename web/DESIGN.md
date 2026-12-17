---
name: "AnimeForge Studio"
description: "Dark-mode animation studio design system for AnimeForge, a vertical shōnen anime fight video generator."
---

## Overview

AnimeForge uses a focused, high-contrast dark-mode studio aesthetic inspired by professional non-linear video editors and digital animation suites. Near-black graphite surfaces reduce eye strain during long creative sessions while letting vibrant shōnen energy accents—energy orange and electric blue—signal primary actions, active states, and rendering pipeline progress.

## Colors

The palette is anchored in deep graphite (`#0B0D12`) and elevated slate cards (`#141821`) with crisp, low-opacity structural borders.

- **Primary (Energy Orange `#FF6B2C`):** Reserved for primary generation actions, active combat aura highlights, and key studio CTAs. Paired with `#0B0D12` foreground text for maximum legibility.
- **Secondary (Electric Blue `#2BD9FE`):** Used for secondary actions, consistency lock indicators, Google Flow hybrid badges, and active pipeline status.
- **Surfaces:** Step outward from `#0B0D12` (canvas) to `#141821` (cards and panels) and `#1C222E` (elevated controls and hover states).

```yaml
colors:
  primary: "#FF6B2C"
  on-primary: "#0B0D12"
  primary-container: "#380D00"
  on-primary-container: "#FFB59A"
  secondary: "#2BD9FE"
  on-secondary: "#0B0D12"
  secondary-container: "#003641"
  on-secondary-container: "#AFECFF"
  surface: "#0B0D12"
  on-surface: "#F0F0F8"
  surface-container-low: "#0F1219"
  surface-container: "#141821"
  surface-container-high: "#1C222E"
  on-surface-variant: "#AAABB2"
  outline: "#2E3442"
  outline-variant: "#1F2430"
  success: "#22C55E"
  on-success: "#052E16"
  warning: "#F59E0B"
  on-warning: "#271500"
  error: "#FF5449"
  on-error: "#410002"
```

## Typography

**Mona Sans** drives geometric, assertive studio headings; **Commissioner** handles clean, legible UI labels and body copy in Brazilian Portuguese; **Reddit Mono** renders scene timestamps, FFmpeg pipeline codes, and copyable image/motion prompts.

```yaml
typography:
  display-lg:
    fontFamily: "Mona Sans"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Mona Sans"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Mona Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Mona Sans"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Mona Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Commissioner"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Commissioner"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Commissioner"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Commissioner"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.3px
  mono-sm:
    fontFamily: "Reddit Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop-first studio layout with a compact 72px–84px icon+label left navigation rail and fluid main workspace grid. Built on a strict 4px/8px spacing scale.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy is established through tonal surface stepping (`#0B0D12` → `#141821` → `#1C222E`) paired with subtle `1px` structural borders (`#1F2430` / `#2E3442`) rather than heavy drop shadows.

## Shapes

Crisp, technical corner radii suited for video editing timelines, 9:16 preview frames, and compact studio controls.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 20px
  full: 9999px
```

## Motion & Micro-interaction

Snappy, deterministic studio feedback. Interactive controls respond in 120ms; modal drawers enter in 220ms with deceleration easing.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

All interface copy is in Brazilian Portuguese (pt-BR), direct, technical yet energetic—matching an anime creator studio. Use action verbs on buttons ("Gerar Storyboard e Vídeo", "Gerar Ficha Visual", "Copiar prompt", "Baixar MP4") and tabular numbers for timestamps and scene counts.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
