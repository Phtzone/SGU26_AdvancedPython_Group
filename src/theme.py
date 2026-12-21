"""Centralized institutional banking color tokens (single source of truth)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ColorPalette:
    """Colorblind-safe banking palette grounded in restrained neutrals + semantic accents."""

    # Neutrals (~90% of visual area)
    bg_page: str = "#F8FAFC"
    bg_surface: str = "#FFFFFF"
    border: str = "#E2E8F0"
    track: str = "#E2E8F0"
    grid: str = "#EDF2F7"
    text_primary: str = "#0F172A"
    text_secondary: str = "#475569"
    text_muted: str = "#64748B"

    # Brand & primary accents
    navy: str = "#0F2942"
    navy_elevated: str = "#1B3A57"
    teal: str = "#0D7A6F"
    teal_soft: str = "#ECFDF5"
    teal_pale: str = "#CCFBF1"
    teal_mint: str = "#5EEAD4"

    # Semantic status (colorblind-safe: Teal/Blue vs Amber/Rust)
    info: str = "#2B5B9E"
    info_soft: str = "#EFF6FF"
    warning: str = "#D97706"
    warning_soft: str = "#FFFBEB"
    risk: str = "#C2410C"
    risk_soft: str = "#FFF7ED"

    # Ordered 4-segment semantic palette:
    # C0 High-Spend (Teal), C1 Infrequent (Slate), C2 Cash-Advance (Amber), C3 Installment (Cobalt)
    segments: tuple[str, str, str, str] = ("#0D7A6F", "#64748B", "#D97706", "#2B5B9E")
    risk_bands: tuple[str, str, str, str] = ("#94A3B8", "#2B5B9E", "#D97706", "#C2410C")
    period_compare: tuple[str, str] = ("#94A3B8", "#0D7A6F")
    campaign_stack: tuple[str, str] = ("#0D7A6F", "#CBD5E1")
    heatmap_scale: tuple[str, str] = ("#F1F5F9", "#0D7A6F")


PALETTE = ColorPalette()
SEGMENT_COLORS: list[str] = list(PALETTE.segments)
