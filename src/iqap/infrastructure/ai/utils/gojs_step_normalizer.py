"""
Normalize LLM-generated steps for GoJS canvas node selection.

Used during batch parse, single-step generation, step persistence, and execution
so regenerated steps do not stay as DOM clicks on non-visible [title=...] selectors.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def extract_gojs_node_identifier_from_description(description: Optional[str]) -> Optional[str]:
    """Best-effort extraction of a GoJS node name from step description text."""
    if not description:
        return None

    quoted_target_patterns = [
        r"[Cc]lick\s+(?:on\s+)?(?:the\s+)?['\"]([^'\"]+)['\"]",
        r"[Ss]elect\s+(?:the\s+)?['\"]([^'\"]+)['\"]",
        r"[Cc]hoose\s+(?:the\s+)?['\"]([^'\"]+)['\"]",
        r"[Cc]trl[-\s]*click\s+(?:on\s+)?(?:the\s+)?['\"]([^'\"]+)['\"]",
    ]
    for pattern in quoted_target_patterns:
        quoted_match = re.search(pattern, description)
        if quoted_match:
            return quoted_match.group(1).strip()

    patterns = [
        r"[Cc]lick\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+node|\s+element|\s+button)?$",
        r"[Ss]elect\s+(?:the\s+)?(.+?)(?:\s+node|\s+element|\s+checkbox)?$",
        r"[Cc]hoose\s+(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
        r"[Cc]trl[-\s]*click\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+node|\s+element)?$",
    ]
    location_splits = [
        " inside ",
        " inside the ",
        " within ",
        " in ",
        " from ",
        " on ",
        " into ",
    ]

    for pattern in patterns:
        match = re.search(pattern, description.strip())
        if not match:
            continue

        extracted = match.group(1).strip()
        if extracted.lower().startswith("row with "):
            return None
        for split in location_splits:
            lower = extracted.lower()
            if split in lower:
                extracted = extracted[: lower.find(split)].strip()
                break

        for suffix in [" checkbox", " node", " element", " from", " in", " on"]:
            if extracted.lower().endswith(suffix):
                extracted = extracted[:- len(suffix)].strip()

        if extracted:
            return extracted

    return None


# Trailing words often captured when unquoted group names are parsed from
# descriptions like "...inside the expanded Product Material Table 1 to copy".
_TRAILING_GROUP_NOISE_RE = re.compile(
    r"\s+(?:to|in|for|and|with|from|by|then)(?:\s+\w+){0,4}$",
    re.IGNORECASE,
)


def normalize_expanded_group_name(name: Optional[str]) -> Optional[str]:
    """Strip trailing noise from expanded-group names (e.g. 'Table 1 to' -> 'Table 1')."""
    if not name:
        return None
    cleaned = name.strip()
    for _ in range(4):
        previous = cleaned
        cleaned = _TRAILING_GROUP_NOISE_RE.sub("", cleaned).strip()
        if cleaned.lower().endswith(" to"):
            cleaned = cleaned[:-3].strip()
        if cleaned == previous:
            break
    return cleaned or None


def extract_expanded_group_context(description: Optional[str]) -> Optional[str]:
    """Extract shared expanded-group context phrase from a description."""
    if not description:
        return None

    patterns = [
        r"(inside\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
        r"(within\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
        r"(in\s+(?:the\s+)?expanded\s+['\"][^'\"]+['\"])",
        r"(inside\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
        r"(within\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
        r"(in\s+(?:the\s+)?expanded\s+[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
    ]

    for pattern in patterns:
        match = re.search(pattern, description, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def extract_expanded_group_name(description: Optional[str]) -> Optional[str]:
    """Extract just the expanded group name from a description."""
    if not description:
        return None

    patterns = [
        r"inside\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
        r"within\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
        r"in\s+(?:the\s+)?expanded\s+['\"]([^'\"]+)['\"]",
        r"inside\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
        r"within\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
        r"in\s+(?:the\s+)?expanded\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})(?=\s+(?:to|in|for|and|with|from|by)\b|$|[.,])",
    ]
    for pattern in patterns:
        match = re.search(pattern, description, re.IGNORECASE)
        if match:
            return normalize_expanded_group_name(match.group(1).strip())
    return None


def extract_node_from_title_selector(selector: Optional[str]) -> Optional[str]:
    """Parse GoJS-style [title=\"Node Name\"] selectors produced by DOM scraping."""
    if not selector:
        return None
    match = re.search(r"\[title=['\"]([^'\"]+)['\"]\]", selector)
    return match.group(1).strip() if match else None


def is_prerequisite_step(step: Dict[str, Any]) -> bool:
    """Prerequisite/login/setup steps must stay as regular DOM actions."""
    if step.get("is_prerequisite"):
        return True
    group = (step.get("test_case_group") or "").lower()
    return "prerequisite" in group or "login" in group


def is_dom_ui_step(step: Dict[str, Any]) -> bool:
    """
    Detect steps that target regular HTML UI, not GoJS canvas nodes.

    Examples: login table rows, inspector expander, form fields, toolbars.
    """
    description = (step.get("description") or "").lower()
    selector = (step.get("selector") or "").lower()

    dom_keywords = (
        "row with",
        "table row",
        "sign in",
        "sign-in",
        "login",
        "password",
        "username",
        "user name",
        "inspector expand",
        "inspector panel",
        "expander panel",
        "function id",
        "function description",
        "input function",
        "dropdown",
        "textbox",
        "text box",
        "input field",
        "checkbox",
        "banner",
        "environment selection",
        "select environment",
    )
    if any(keyword in description for keyword in dom_keywords):
        return True

    if selector and not extract_node_from_title_selector(step.get("selector")):
        return True

    # Title-only selectors on non-canvas pages still look like [title="..."], but
    # phrases such as "row with" indicate a data grid, not a diagram node.
    title_node = extract_node_from_title_selector(step.get("selector"))
    if title_node and description.startswith(("click row", "select row", "click the row", "select the row")):
        return True

    return False


def is_title_only_selector(selector: Optional[str]) -> bool:
    """True when the selector is only a GoJS-style [title=\"...\"] reference."""
    if not selector:
        return False
    stripped = selector.strip()
    return bool(re.fullmatch(r"\[title=['\"][^'\"]+['\"]\]", stripped))


def nearby_expanded_group_context(steps: List[Dict[str, Any]], step_index: int, window: int = 3) -> Optional[str]:
    """Return expanded-group context only from immediate neighboring canvas steps."""
    for offset in range(1, window + 1):
        for neighbor_idx in (step_index - offset, step_index + offset):
            if neighbor_idx < 0 or neighbor_idx >= len(steps):
                continue
            neighbor = steps[neighbor_idx]
            if is_prerequisite_step(neighbor) or is_dom_ui_step(neighbor):
                continue
            borrowed = extract_expanded_group_context(neighbor.get("description"))
            if borrowed:
                return borrowed
            group_name = infer_expanded_group_name_from_step(neighbor)
            if group_name:
                return f'inside the expanded "{group_name}"'
    return None


def infer_expanded_group_name_from_step(step: Dict[str, Any]) -> Optional[str]:
    """Infer which group was expanded from a prior expand/double-click step."""
    description = step.get("description") or ""
    desc_lower = description.lower()
    node_identifier = (step.get("node_identifier") or "").strip()
    action = str(step.get("action", "")).lower()
    click_type = str(step.get("click_type", "")).lower()

    is_expand_action = (
        "expand" in desc_lower
        or click_type == "double"
        or (action == "gojs_click" and "expand" in desc_lower)
    )
    if not is_expand_action:
        return None

    patterns = [
        r"expand(?:ed)?\s+['\"]([^'\"]+)['\"]",
        r"double\s+click\s+['\"]([^'\"]+)['\"]",
        r"double\s+click\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})\s+(?:to\s+)?expand",
        r"expand\s+([A-Za-z0-9_]+(?:\s+[A-Za-z0-9_]+){0,7})\s+in\s+canvas",
    ]
    for pattern in patterns:
        match = re.search(pattern, description, re.IGNORECASE)
        if match:
            return match.group(1).strip()

    if node_identifier:
        return node_identifier
    return None


def is_expand_only_gojs_step(step: Dict[str, Any]) -> bool:
    """True for expand/double-click steps that must not participate in multiselect chains."""
    action = str(step.get("action", "")).lower()
    description = (step.get("description") or "").lower()
    click_type = str(step.get("click_type", "")).lower()
    if action != "gojs_click":
        return False
    # Selecting inside an already-expanded group is NOT an expand action.
    if any(
        marker in description
        for marker in ("inside the expanded", "within the expanded", "in the expanded")
    ):
        return False
    return (
        click_type == "double"
        or "double click" in description
        or bool(re.search(r"\bto\s+expand\b", description))
        or bool(re.search(r"\bexpand(?:ed)?\s+['\"]", description))
    )


def is_gojs_selection_step(step: Dict[str, Any]) -> bool:
    """Detect selection-like steps that should target GoJS nodes."""
    action = str(step.get("action", "")).lower()
    description = str(step.get("description", "")).lower()
    if action not in {"click", "select", "gojs_click"}:
        return False
    if is_expand_only_gojs_step(step):
        return False
    if action == "gojs_click":
        return (
            description.startswith(
                ("select ", "click ", "choose ", "ctrl-click ", "ctrl click ")
            )
            or "inside the expanded" in description
            or "within the expanded" in description
            or "in the expanded" in description
        )
    return description.startswith(
        ("select ", "click ", "choose ", "ctrl-click ", "ctrl click ")
    )


def normalize_gojs_selection_steps(
    steps: List[Dict[str, Any]],
    user_prompt: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Normalize expanded-group selection steps into consistent gojs_click actions.

  Fixes mixed generations such as:
    - Step N: click [title='Product Code'] without expanded-group context
    - Step N+1: gojs_click inside expanded group
    """
    del user_prompt  # reserved for future prompt-aware rules

    if not steps:
        return steps

    normalized_steps = [dict(step) for step in steps]

    def _borrow_context(step_index: int) -> Optional[str]:
        step = normalized_steps[step_index]
        if is_prerequisite_step(step) or is_dom_ui_step(step):
            return None

        description = step.get("description") or ""
        existing = extract_expanded_group_context(description)
        if existing:
            return existing

        return nearby_expanded_group_context(normalized_steps, step_index)

    # Pass 1: propagate expanded-group context from nearby steps (execution-only field).
    for idx, step in enumerate(normalized_steps):
        if is_prerequisite_step(step) or is_dom_ui_step(step):
            continue
        if not is_gojs_selection_step(step):
            continue
        borrowed_context = _borrow_context(idx)
        if not borrowed_context:
            continue
        description = step.get("description") or ""
        if borrowed_context.lower() in description.lower():
            continue
        step["expanded_group_context"] = borrowed_context

    # Pass 2: convert to gojs_click and set additive selection for same group.
    previous_group_name: Optional[str] = None
    converted_count = 0

    for idx, step in enumerate(normalized_steps):
        if is_prerequisite_step(step) or is_dom_ui_step(step):
            previous_group_name = None
            continue

        description = step.get("description") or ""
        description_lower = description.lower()
        group_context = extract_expanded_group_context(description)
        if not group_context:
            group_context = step.get("expanded_group_context") or nearby_expanded_group_context(normalized_steps, idx)
        group_name = extract_expanded_group_name(description)
        if not group_name and group_context:
            group_name = extract_expanded_group_name(group_context)

        node_identifier = step.get("node_identifier") or extract_gojs_node_identifier_from_description(description)
        title_selector_node = extract_node_from_title_selector(step.get("selector"))
        if not node_identifier and title_selector_node and group_context:
            node_identifier = title_selector_node

        has_dom_selector = bool(step.get("selector")) and not is_title_only_selector(step.get("selector"))
        should_use_gojs = (
            is_gojs_selection_step(step)
            and bool(group_context)
            and bool(node_identifier)
            and not has_dom_selector
        )

        if should_use_gojs and node_identifier:
            step["action"] = "gojs_click"
            step["node_identifier"] = node_identifier
            step.pop("selector", None)

            group_name = normalize_expanded_group_name(group_name)
            previous_group_name = normalize_expanded_group_name(previous_group_name)
            if group_name and previous_group_name and previous_group_name.lower() == group_name.lower():
                step["selection_mode"] = step.get("selection_mode") or "add"
            else:
                step.pop("selection_mode", None)

            previous_group_name = group_name
            converted_count += 1
            continue

        if str(step.get("action", "")).lower() == "gojs_click" and node_identifier:
            step["node_identifier"] = node_identifier
            if not is_expand_only_gojs_step(step) and group_name:
                group_name = normalize_expanded_group_name(group_name)
                previous_group_name = normalize_expanded_group_name(previous_group_name)
                if previous_group_name and group_name and previous_group_name.lower() == group_name.lower():
                    step["selection_mode"] = step.get("selection_mode") or "add"
                previous_group_name = group_name
            continue

        if not description_lower.startswith(
            ("select ", "click ", "choose ", "ctrl-click ", "ctrl click ")
        ):
            previous_group_name = None
        elif not group_name:
            previous_group_name = None

    if converted_count:
        logger.info("Normalized %d step(s) to gojs_click for expanded-group selection", converted_count)

    normalized_steps = infer_multiselect_selection_modes(normalized_steps)
    normalized_steps = clear_borrowed_expanded_group_context_after_copy(normalized_steps)
    return normalized_steps


def is_canvas_multiselect_candidate(step: Dict[str, Any]) -> bool:
    """A gojs_click step that selects a node (part of a copy/multiselect sequence)."""
    if is_prerequisite_step(step) or is_dom_ui_step(step):
        return False
    if str(step.get("action", "")).lower() != "gojs_click":
        return False
    if is_expand_only_gojs_step(step):
        return False
    description = (step.get("description") or "").lower()
    return (
        description.startswith(("select ", "ctrl-click ", "ctrl click "))
        or bool(step.get("node_identifier"))
    )


def resolve_expanded_group_name(steps: List[Dict[str, Any]], step_index: int) -> Optional[str]:
    """Resolve expanded group name for a step, including from immediate neighbors."""
    step = steps[step_index]
    description = step.get("description")
    group_name = normalize_expanded_group_name(extract_expanded_group_name(description))
    if group_name:
        return group_name
    context = step.get("expanded_group_context") or extract_expanded_group_context(description)
    if context:
        group_name = normalize_expanded_group_name(extract_expanded_group_name(context))
        if group_name:
            return group_name
    context = nearby_expanded_group_context(steps, step_index, window=5)
    if context:
        return normalize_expanded_group_name(extract_expanded_group_name(context))
    return None


def _normalize_clipboard_keys(step: Dict[str, Any]) -> str:
    keys = step.get("keys") or step.get("value") or ""
    return re.sub(r"\s+", "", str(keys)).lower()


def clear_borrowed_expanded_group_context_after_copy(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Drop execution-only expanded_group_context after copy (and through paste).

    Prevents destination clicks (e.g. Query Elements) from inheriting the source
  group's context via nearby_expanded_group_context.
    """
    if not steps:
        return steps

    normalized_steps = [dict(step) for step in steps]
    after_copy = False
    cleared = 0

    for step in normalized_steps:
        action = str(step.get("action", "")).lower()
        keys = _normalize_clipboard_keys(step)

        if action == "press_key_combination" and keys in {"control+c", "ctrl+c"}:
            after_copy = True
            continue

        if after_copy:
            description = (step.get("description") or "").lower()
            has_explicit_expanded = any(
                marker in description
                for marker in (
                    "inside the expanded",
                    "within the expanded",
                    "in the expanded",
                )
            )
            if step.get("expanded_group_context") and not has_explicit_expanded:
                step.pop("expanded_group_context", None)
                cleared += 1

            if action == "press_key_combination" and keys in {"control+v", "ctrl+v"}:
                after_copy = False

    if cleared:
        logger.info(
            "Cleared borrowed expanded_group_context from %d post-copy step(s)",
            cleared,
        )

    return normalized_steps


def infer_multiselect_selection_modes(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Mark selection_mode='add' for 2nd+ nodes in the same expanded-group multiselect run.

    Step 28 may say only "Select Product Code" while steps 29-30 include
    "inside the expanded 'Product Material Table 1'". Treat them as one run when
    they are consecutive gojs_click selections in the same group.
    """
    if not steps:
        return steps

    normalized_steps = [dict(step) for step in steps]
    inferred_count = 0
    index = 0

    while index < len(normalized_steps):
        if not is_canvas_multiselect_candidate(normalized_steps[index]):
            index += 1
            continue

        group_name = normalize_expanded_group_name(
            resolve_expanded_group_name(normalized_steps, index)
        )
        if not group_name:
            index += 1
            continue

        run_indices = []
        cursor = index
        while cursor < len(normalized_steps):
            step = normalized_steps[cursor]
            if not is_canvas_multiselect_candidate(step):
                break
            step_group = normalize_expanded_group_name(
                resolve_expanded_group_name(normalized_steps, cursor) or group_name
            )
            if not step_group or step_group.lower() != group_name.lower():
                break
            run_indices.append(cursor)
            cursor += 1

        if len(run_indices) >= 2:
            for position, step_index in enumerate(run_indices):
                step = normalized_steps[step_index]
                if position == 0:
                    step.pop("selection_mode", None)
                else:
                    if not step.get("selection_mode"):
                        step["selection_mode"] = "add"
                        inferred_count += 1

        index = cursor if cursor > index else index + 1

    if inferred_count:
        logger.info("Inferred selection_mode='add' for %d multiselect step(s)", inferred_count)

    return normalized_steps
