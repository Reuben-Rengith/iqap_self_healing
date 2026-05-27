"""
GoJS clipboard helpers for Playwright keyboard actions (Ctrl+C / Ctrl+V).

When the page hosts GoJS diagrams, copy/paste must use commandHandler APIs;
synthetic keyboard events alone often do not update the diagram clipboard.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_COPY_COMBOS = frozenset({"control+c", "ctrl+c"})
_PASTE_COMBOS = frozenset({"control+v", "ctrl+v"})

# Errors where falling back to Playwright keyboard is still reasonable.
_KEYBOARD_FALLBACK_ERRORS = frozenset(
    {
        "gojs_not_found",
        "no_diagrams",
    }
)

GOJS_STORE_MULTISELECT_SCRIPT = """() => {
    const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
    if (!goLib || !goLib.Diagram || !goLib.Diagram.fromDiv) {
        return { stored: false, error: 'gojs_not_found' };
    }

    const diagrams = [];
    document.querySelectorAll('canvas').forEach(canvas => {
        try {
            const parentDiv = canvas.parentElement;
            if (!parentDiv) return;
            const diag = goLib.Diagram.fromDiv(parentDiv);
            if (diag && !diagrams.includes(diag)) diagrams.push(diag);
        } catch (e) {}
    });

    const diagramWidth = (diagram) => {
        if (!diagram || !diagram.div) return 0;
        return diagram.div.getBoundingClientRect().width || 0;
    };

    const isPaletteDiagram = (diagram) => {
        const id = ((diagram && diagram.div && diagram.div.id) || '').toLowerCase();
        return id.includes('palette') || diagramWidth(diagram) < 120;
    };

    const isGroupPart = (part) => {
        if (!part || !part.data) return false;
        if (part.data.isGroup === true) return true;
        return false;
    };

    const collectNonGroupSelectionKeys = (diagram) => {
        const keys = [];
        diagram.selection.each(part => {
            if (!part || isGroupPart(part)) return;
            const key = part.data && part.data.key != null ? String(part.data.key) : '';
            if (key) keys.push(key);
        });
        return keys;
    };

    let storeDiagram = null;
    let keys = [];
    for (const diagram of diagrams) {
        if (isPaletteDiagram(diagram)) continue;
        const diagramKeys = collectNonGroupSelectionKeys(diagram);
        if (diagramKeys.length > keys.length) {
            keys = diagramKeys;
            storeDiagram = diagram;
        }
    }

    if (!storeDiagram) return { stored: false, error: 'no_main_diagram' };

    if (keys.length >= 2) {
        const diagramId = storeDiagram.div ? storeDiagram.div.id : 'unknown';
        window._iqapMultiselectKeys = keys;
        window._iqapMultiselectDiagramId = diagramId;
        return { stored: true, keys, count: keys.length, diagram: diagramId };
    }
    return { stored: false, count: keys.length, diagram: storeDiagram.div ? storeDiagram.div.id : 'unknown' };
}"""

GOJS_COPY_SCRIPT = """() => {
    const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
    if (!goLib || !goLib.Diagram || !goLib.Diagram.fromDiv) {
        return { success: false, error: 'gojs_not_found' };
    }

    const diagrams = [];
    document.querySelectorAll('canvas').forEach(canvas => {
        try {
            const parentDiv = canvas.parentElement;
            if (!parentDiv) return;
            const diag = goLib.Diagram.fromDiv(parentDiv);
            if (diag && !diagrams.includes(diag)) diagrams.push(diag);
        } catch (e) {}
    });

    if (!diagrams.length) {
        return { success: false, error: 'no_diagrams' };
    }

    const diagramWidth = (diagram) => {
        if (!diagram || !diagram.div) return 0;
        const rect = diagram.div.getBoundingClientRect();
        return rect.width || 0;
    };

    const isPaletteDiagram = (diagram) => {
        const id = ((diagram && diagram.div && diagram.div.id) || '').toLowerCase();
        return id.includes('palette') || diagramWidth(diagram) < 120;
    };

    const isGroupPart = (part) => {
        if (!part || !part.data) return false;
        return part.data.isGroup === true;
    };

    const findNode = (diagram, targetKey) => {
        const key = String(targetKey);
        let node = diagram.findNodeForKey(key);
        if (!node) {
            diagram.nodes.each(n => {
                if (!node && n.data && String(n.data.key) === key) node = n;
            });
        }
        return node;
    };

    const diagramId = (diagram) => (diagram && diagram.div ? diagram.div.id : '');

    const resolveDiagramForKeys = (keys) => {
        const storedId = window._iqapMultiselectDiagramId;
        if (storedId) {
            for (const diagram of diagrams) {
                if (diagramId(diagram) === storedId) return diagram;
            }
        }

        let bestDiagram = null;
        let bestMatches = 0;
        for (const diagram of diagrams) {
            if (isPaletteDiagram(diagram)) continue;
            let matches = 0;
            for (const targetKey of keys) {
                if (findNode(diagram, targetKey)) matches += 1;
            }
            if (matches > bestMatches) {
                bestMatches = matches;
                bestDiagram = diagram;
            }
        }
        return bestDiagram;
    };

    const restoreMultiselect = (diagram, keys) => {
        if (!diagram || !Array.isArray(keys) || keys.length < 2) return 0;

        const parts = [];
        for (const targetKey of keys) {
            const node = findNode(diagram, targetKey);
            if (node) parts.push(node);
        }
        if (!parts.length) return 0;

        diagram.startTransaction('iqapRestoreMultiselect');
        diagram.clearSelection();
        if (diagram.selectCollection) {
            diagram.selectCollection(parts);
        } else {
            for (const part of parts) {
                part.isSelected = true;
            }
        }
        diagram.commitTransaction('iqapRestoreMultiselect');
        return parts.length;
    };

    const prepareSelectionForCopy = (diagram) => {
        const selected = [];
        diagram.selection.each(part => selected.push(part));
        if (selected.length < 2) return diagram.selection.count;

        const groups = selected.filter(isGroupPart);
        const nonGroups = selected.filter(part => !isGroupPart(part));
        if (groups.length > 0 && nonGroups.length > 0) {
            diagram.clearSelection();
            nonGroups.forEach(part => diagram.select(part));
        }
        return diagram.selection.count;
    };

    const pickDiagramWithSelection = () => {
        let bestDiagram = null;
        let bestWidth = -1;
        let bestCount = 0;

        const consider = (diagram) => {
            const count = diagram.selection ? diagram.selection.count : 0;
            if (count <= 0) return;
            const width = diagramWidth(diagram);
            if (width > bestWidth || (width === bestWidth && count > bestCount)) {
                bestDiagram = diagram;
                bestWidth = width;
                bestCount = count;
            }
        };

        diagrams.filter(d => !isPaletteDiagram(d)).forEach(consider);
        if (!bestDiagram) {
            diagrams.forEach(consider);
        }
        return { bestDiagram, bestWidth, bestCount };
    };

    const storedKeys = Array.isArray(window._iqapMultiselectKeys) ? window._iqapMultiselectKeys : [];
    const storedKeyCount = storedKeys.length;
    let restoredFromStore = 0;

    let targetDiagram = storedKeyCount >= 2 ? resolveDiagramForKeys(storedKeys) : null;
    if (targetDiagram && storedKeyCount >= 2) {
        restoredFromStore = restoreMultiselect(targetDiagram, storedKeys);
    }

    let bestWidth = targetDiagram ? diagramWidth(targetDiagram) : 0;
    let bestCount = targetDiagram ? targetDiagram.selection.count : 0;

    if (!targetDiagram || targetDiagram.selection.count === 0) {
        const picked = pickDiagramWithSelection();
        targetDiagram = picked.bestDiagram;
        bestWidth = picked.bestWidth;
        bestCount = picked.bestCount;
    }

    if (!targetDiagram) {
        return { success: false, error: 'no_selection', diagramCount: diagrams.length, storedKeyCount, restoredFromStore };
    }

    try {
        prepareSelectionForCopy(targetDiagram);
        if (targetDiagram.div && targetDiagram.div.focus) {
            targetDiagram.div.focus();
        }
        const selectionCount = targetDiagram.selection.count;
        if (selectionCount <= 0) {
            return { success: false, error: 'no_selection_after_filter', storedKeyCount, restoredFromStore };
        }

        if (storedKeyCount >= 2 && selectionCount < storedKeyCount) {
            if (restoredFromStore < storedKeyCount) {
                restoredFromStore = restoreMultiselect(targetDiagram, storedKeys);
                prepareSelectionForCopy(targetDiagram);
                selectionCount = targetDiagram.selection.count;
            }
        }

        if (storedKeyCount >= 2 && selectionCount < 2) {
            return {
                success: false,
                error: 'copy_selection_collapsed',
                selectionCount,
                storedKeyCount,
                restoredFromStore,
                storedKeys,
                diagram: targetDiagram.div ? targetDiagram.div.id : 'unknown',
            };
        }

        const handler = targetDiagram.commandHandler;
        if (!handler || !handler.copySelection) {
            return { success: false, error: 'copy_handler_unavailable' };
        }

        handler.copySelection();
        try {
            window._gojsCopiedData = targetDiagram.model.toJson();
        } catch (storeErr) {}

        const canPaste = !!(
            handler.canPasteSelection && handler.canPasteSelection()
        );

        return {
            success: true,
            selectionCount,
            canPaste,
            diagram: targetDiagram.div ? targetDiagram.div.id : 'unknown',
            diagramWidth: bestWidth,
            filteredGroupFromSelection: bestCount > selectionCount,
            storedKeyCount,
            restoredFromStore,
        };
    } catch (e) {
        return { success: false, error: String(e.message || e), storedKeyCount, restoredFromStore };
    }
}"""

GOJS_PASTE_SCRIPT = """() => {
    const goLib = typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null);
    if (!goLib || !goLib.Diagram || !goLib.Diagram.fromDiv) {
        return { success: false, error: 'gojs_not_found' };
    }

    const diagrams = [];
    document.querySelectorAll('canvas').forEach(canvas => {
        try {
            const parentDiv = canvas.parentElement;
            if (!parentDiv) return;
            const diag = goLib.Diagram.fromDiv(parentDiv);
            if (diag && !diagrams.includes(diag)) diagrams.push(diag);
        } catch (e) {}
    });

    if (!diagrams.length) {
        return { success: false, error: 'no_diagrams' };
    }

    const diagramWidth = (diagram) => {
        if (!diagram || !diagram.div) return 0;
        const rect = diagram.div.getBoundingClientRect();
        return rect.width || 0;
    };

    const isPaletteDiagram = (diagram) => {
        const id = ((diagram && diagram.div && diagram.div.id) || '').toLowerCase();
        return id.includes('palette') || diagramWidth(diagram) < 120;
    };

    const tryPaste = (diagram, reason) => {
        if (!diagram || !diagram.commandHandler) {
            return null;
        }
        try {
            if (diagram.div && diagram.div.focus) {
                diagram.div.focus();
            }
            const handler = diagram.commandHandler;
            const canPasteBefore = !!(
                handler.canPasteSelection && handler.canPasteSelection()
            );
            const pasted = handler.pasteSelection();
            return {
                success: pasted !== false,
                pasted: pasted !== false,
                canPasteBefore,
                reason,
                diagram: diagram.div ? diagram.div.id : 'unknown',
                diagramWidth: diagramWidth(diagram),
            };
        } catch (e) {
            return { success: false, error: String(e.message || e), reason };
        }
    };

    // Prefer diagram that already has a selection (paste target).
    let targetWithSelection = null;
    let targetWidth = -1;
    for (const diagram of diagrams) {
        const count = diagram.selection ? diagram.selection.count : 0;
        if (count <= 0) continue;
        const width = diagramWidth(diagram);
        if (width > targetWidth) {
            targetWithSelection = diagram;
            targetWidth = width;
        }
    }

    if (targetWithSelection) {
        const result = tryPaste(targetWithSelection, 'selection_target');
        if (result && result.success) {
            return result;
        }
    }

    // Fallback: widest non-palette diagram (main canvas).
    let mainDiagram = null;
    let maxWidth = 0;
    for (const diagram of diagrams) {
        if (isPaletteDiagram(diagram)) continue;
        const width = diagramWidth(diagram);
        if (width > maxWidth) {
            maxWidth = width;
            mainDiagram = diagram;
        }
    }
    if (!mainDiagram) {
        for (const diagram of diagrams) {
            const width = diagramWidth(diagram);
            if (width > maxWidth) {
                maxWidth = width;
                mainDiagram = diagram;
            }
        }
    }

    if (mainDiagram) {
        const result = tryPaste(mainDiagram, 'main_diagram');
        if (result) return result;
    }

    return { success: false, error: 'paste_failed', diagramCount: diagrams.length };
}"""


def normalize_key_combo(keys: str) -> str:
    """Normalize Playwright-style combos for comparison."""
    normalized = re.sub(r"\s+", "", (keys or "").strip().lower())
    return normalized.replace("cmd+", "meta+")


def classify_clipboard_combo(keys: str) -> Optional[str]:
    """Return 'copy' or 'paste' when keys is a clipboard shortcut, else None."""
    normalized = normalize_key_combo(keys)
    if normalized in _COPY_COMBOS:
        return "copy"
    if normalized in _PASTE_COMBOS:
        return "paste"
    return None


def page_has_gojs(page: Any) -> bool:
    try:
        return bool(
            page.evaluate(
                "() => !!(typeof go !== 'undefined' ? go : (typeof window.go !== 'undefined' ? window.go : null))"
            )
        )
    except Exception:
        return False


def _should_fallback_to_keyboard(error: Optional[str]) -> bool:
    return (error or "") in _KEYBOARD_FALLBACK_ERRORS


def store_canvas_multiselect_keys(page: Any) -> Dict[str, Any]:
    """Persist non-group canvas selection keys for a later copy step."""
    try:
        result = page.evaluate(GOJS_STORE_MULTISELECT_SCRIPT)
        if result.get("stored"):
            logger.info(
                "Stored %s multiselect key(s) on diagram '%s' for copy: %s",
                result.get("count"),
                result.get("diagram"),
                result.get("keys"),
            )
        return result
    except Exception as exc:
        logger.debug("Failed to store multiselect keys: %s", exc)
        return {"stored": False, "error": str(exc)}


def gojs_copy(page: Any) -> Tuple[bool, Dict[str, Any]]:
    """Copy current GoJS selection. Returns (success, result_data)."""
    page.wait_for_timeout(150)
    result = page.evaluate(GOJS_COPY_SCRIPT)
    if result.get("success"):
        if result.get("restoredFromStore"):
            logger.info(
                "Restored %s/%s multiselect node(s) from store before copy",
                result.get("restoredFromStore"),
                result.get("storedKeyCount"),
            )
        logger.info(
            "GoJS copy succeeded (%s node(s), diagram=%s, canPaste=%s)",
            result.get("selectionCount"),
            result.get("diagram"),
            result.get("canPaste"),
        )
        if result.get("canPaste") is False:
            logger.info(
                "GoJS copy: canPasteSelection is false (common for PAPM until paste target is selected)"
            )
        return True, result

    logger.warning("GoJS copy failed: %s", result.get("error"))
    return False, result


def gojs_paste(page: Any) -> Tuple[bool, Dict[str, Any]]:
    """Paste into GoJS diagram. Returns (success, result_data)."""
    result = page.evaluate(GOJS_PASTE_SCRIPT)
    if result.get("success"):
        logger.info(
            "GoJS paste succeeded (diagram=%s, reason=%s)",
            result.get("diagram"),
            result.get("reason"),
        )
        return True, result

    logger.warning("GoJS paste failed: %s", result.get("error"))
    return False, result


def try_gojs_clipboard_via_keyboard(
    page: Any,
    keys: str,
    *,
    selector: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    If keys are Ctrl+C/V and the page has GoJS, run API copy/paste.

    Returns result dict for ActionResult when handled; None to use normal keyboard press.
    """
    operation = classify_clipboard_combo(keys)
    if not operation:
        return None

    if not page_has_gojs(page):
        return None

    if selector:
        try:
            page.focus(selector)
        except Exception as focus_error:
            logger.debug("Could not focus %s before GoJS clipboard: %s", selector, focus_error)

    page.wait_for_timeout(100)

    if operation == "copy":
        ok, data = gojs_copy(page)
    else:
        ok, data = gojs_paste(page)
        if not ok and data.get("error") not in _KEYBOARD_FALLBACK_ERRORS:
            try:
                page.keyboard.press(keys)
                page.wait_for_timeout(150)
                ok, data = gojs_paste(page)
                if ok:
                    data = {**data, "keyboardFallback": True}
            except Exception as keyboard_err:
                logger.debug("Keyboard paste fallback failed: %s", keyboard_err)

    if ok:
        return {
            "handled": True,
            "success": True,
            "operation": operation,
            "gojs": data,
            "keys": keys,
            "selector": selector,
        }

    if _should_fallback_to_keyboard(data.get("error")):
        logger.info(
            "GoJS %s unavailable (%s); falling back to keyboard",
            operation,
            data.get("error"),
        )
        return None

    return {
        "handled": True,
        "success": False,
        "operation": operation,
        "gojs": data,
        "keys": keys,
        "selector": selector,
        "message": _clipboard_failure_message(operation, data),
    }


def _clipboard_failure_message(operation: str, data: Dict[str, Any]) -> str:
    error = data.get("error") or "unknown"
    if operation == "copy":
        if error == "no_selection":
            return "GoJS copy failed: no nodes are selected on the modeling canvas"
        if error == "copy_selection_collapsed":
            return (
                "GoJS copy failed: multiselect collapsed to a single node before copy "
                f"(expected {data.get('storedKeyCount', 0)} nodes)"
            )
        return f"GoJS copy failed: {error}"
    if error == "nothing_to_paste":
        return "GoJS paste failed: diagram clipboard is empty (copy may not have run)"
    return f"GoJS paste failed: {error}"
