"""
GoJS Palette & Canvas Scroll Actions

Actions for scrolling within GoJS palette panels and the main canvas to find elements.
"""
import time
import logging
from typing import Any, Optional
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class GoJSScrollPaletteAction(IBrowserAction):
    """
    Scroll within a GoJS palette to find and bring an element into view.
    
    This is useful when palette elements are virtualized and not visible
    until scrolled into the viewport.
    
    Parameters:
        element_text: Text/name of the element to scroll to
        direction: 'down', 'up', or 'to_element' (default: 'to_element')
        scroll_amount: Pixels to scroll (for 'down'/'up' modes)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        # element_text is optional - can scroll by direction only
        pass
    
    def _extract_element_from_description(self, description: str) -> Optional[str]:
        """
        Extract element name from description if element_text wasn't provided.
        
        Examples:
            "Scroll palette to find Model Table" -> "Model Table"
            "Scroll to 'Characteristic' in palette" -> "Characteristic"
        """
        import re
        
        if not description:
            return None
        
        # Pattern 1: Text in quotes
        quoted_match = re.search(r"['\"]([^'\"]+)['\"]", description)
        if quoted_match:
            return quoted_match.group(1)
        
        # Pattern 2: "to find X" pattern
        find_match = re.search(r"to\s+find\s+([A-Za-z][A-Za-z\s]+)", description, re.IGNORECASE)
        if find_match:
            return find_match.group(1).strip()
        
        # Pattern 3: "scroll to X" pattern
        scroll_to_match = re.search(r"scroll\s+(?:palette\s+)?to\s+([A-Za-z][A-Za-z\s]+)", description, re.IGNORECASE)
        if scroll_to_match:
            result = scroll_to_match.group(1).strip()
            result = re.sub(r'\s+in\s+palette.*$', '', result, flags=re.IGNORECASE)
            return result
        
        return None
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        element_text = kwargs.get('element_text') or kwargs.get('node_identifier') or ''
        direction = kwargs.get('direction', 'to_element')
        scroll_amount = kwargs.get('scroll_amount', 200)
        description = kwargs.get('description', '')
        start_time = time.time()
        
        # If element_text is empty, try to extract from description
        if not element_text and description:
            extracted = self._extract_element_from_description(description)
            if extracted:
                element_text = extracted
                logger.info(f"Extracted element_text from description: '{element_text}'")
        
        logger.info(f"Scroll palette params: element_text='{element_text}', direction='{direction}'")
        
        scroll_script = f"""
        () => {{
            const targetText = {repr(element_text)}.toLowerCase();
            const direction = '{direction}';
            const scrollAmount = {scroll_amount};
            
            const goLib = typeof go !== 'undefined' ? go : null;
            if (!goLib) {{
                return {{ error: 'GoJS library not found' }};
            }}
            
            // Collect ALL diagrams
            const allDiagrams = [];
            const seenDivs = new Set();
            
            // Method 1: Common variable names
            const names = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette', 'componentPalette'];
            for (const name of names) {{
                try {{
                    const d = eval(name);
                    if (d && d instanceof goLib.Diagram && d.div && !seenDivs.has(d.div.id || d.div)) {{
                        seenDivs.add(d.div.id || d.div);
                        allDiagrams.push({{ diagram: d, name: name }});
                    }}
                }} catch(e) {{}}
            }}
            
            // Method 2: Search window object
            for (const key in window) {{
                try {{
                    const val = window[key];
                    if (val && val instanceof goLib.Diagram && val.div && !seenDivs.has(val.div.id || val.div)) {{
                        seenDivs.add(val.div.id || val.div);
                        allDiagrams.push({{ diagram: val, name: key }});
                    }}
                }} catch(e) {{}}
            }}
            
            // Method 3: Find diagrams by canvas elements
            const canvases = document.querySelectorAll('canvas');
            canvases.forEach(canvas => {{
                const parent = canvas.parentElement;
                if (parent) {{
                    try {{
                        const d = goLib.Diagram.fromDiv(parent);
                        if (d && !seenDivs.has(parent.id || parent)) {{
                            seenDivs.add(parent.id || parent);
                            allDiagrams.push({{ diagram: d, name: parent.id || 'canvas-diagram' }});
                        }}
                    }} catch(e) {{}}
                }}
            }});
            
            // Find the palette
            let paletteDiagram = null;
            
            for (const info of allDiagrams) {{
                const d = info.diagram;
                const div = d.div;
                if (!div) continue;
                
                const rect = div.getBoundingClientRect();
                const name = info.name.toLowerCase();
                
                const isPalette = name.includes('palette') || 
                                 (rect.width < 400 && rect.left < 400);
                
                if (isPalette) {{
                    paletteDiagram = d;
                    break;
                }}
            }}
            
            // Fallback: use narrowest diagram
            if (!paletteDiagram && allDiagrams.length > 0) {{
                let minWidth = Infinity;
                for (const info of allDiagrams) {{
                    const div = info.diagram.div;
                    if (div) {{
                        const rect = div.getBoundingClientRect();
                        if (rect.width < minWidth && rect.width > 50) {{
                            minWidth = rect.width;
                            paletteDiagram = info.diagram;
                        }}
                    }}
                }}
            }}
            
            if (!paletteDiagram) {{
                return {{ error: 'No palette diagram found' }};
            }}
            
            // Helper to get visible text from rendered elements
            function getNodeVisibleText(node) {{
                const texts = [];
                function findText(obj) {{
                    if (!obj) return;
                    if (obj.text && typeof obj.text === 'string') texts.push(obj.text);
                    if (obj.elements) try {{ obj.elements.each(el => findText(el)); }} catch(e) {{}}
                }}
                findText(node);
                for (const t of texts) if (t && t.length > 1) return t;
                return '';
            }}
            
            // Helper to extract text from node data (handles TreeItems and nested structures)
            function extractNodeText(data) {{
                if (!data) return '';
                
                // Direct text properties (most common)
                if (data.text && typeof data.text === 'string') return data.text;
                if (data.name && typeof data.name === 'string') return data.name;
                if (data.label && typeof data.label === 'string') return data.label;
                if (data.title && typeof data.title === 'string') return data.title;
                
                // TreeItem specific properties
                if (data.header && typeof data.header === 'string') return data.header;
                if (data.content && typeof data.content === 'string') return data.content;
                
                // Check for nested item structure (common in TreeItems)
                if (data.item) {{
                    if (typeof data.item === 'string') return data.item;
                    if (typeof data.item === 'object') {{
                        if (data.item.text) return data.item.text;
                        if (data.item.name) return data.item.name;
                        if (data.item.label) return data.item.label;
                    }}
                }}
                
                // Check for source property (sometimes used in palettes)
                if (data.source) {{
                    if (typeof data.source === 'string' && !data.source.includes('/') && !data.source.includes('.')) return data.source;
                    if (typeof data.source === 'object' && data.source.text) return data.source.text;
                }}
                
                // DO NOT use key as fallback - it often contains paths like 'icons/envf.svg'
                // Let the visual text extraction handle these cases
                return '';
            }}
            
            const scrollResults = {{
                scrolled: false,
                found_element: false,
                available_after_scroll: [],
                scroll_direction: direction
            }};
            
            if (direction === 'down') {{
                paletteDiagram.scroll('pixel', 'down', scrollAmount);
                scrollResults.scrolled = true;
            }} else if (direction === 'up') {{
                paletteDiagram.scroll('pixel', 'up', scrollAmount);
                scrollResults.scrolled = true;
            }} else if (direction === 'to_element' && targetText) {{
                let maxScrollAttempts = 20;
                let scrollAttempt = 0;
                let found = false;
                
                while (scrollAttempt < maxScrollAttempts && !found) {{
                    paletteDiagram.nodes.each(node => {{
                        if (found) return;
                        const data = node.data || {{}};
                        
                        // Use enhanced text extraction for TreeItems
                        let text = extractNodeText(data).toLowerCase();
                        const visualText = getNodeVisibleText(node).toLowerCase();
                        const key = (data.key || '').toLowerCase();
                        
                        if (text.includes(targetText) || visualText.includes(targetText) || key.includes(targetText)) {{
                            found = true;
                            scrollResults.found_element = true;
                            scrollResults.matched_text = text || visualText || key;
                            paletteDiagram.scrollToRect(node.actualBounds);
                        }}
                    }});
                    
                    if (!found) {{
                        paletteDiagram.scroll('pixel', 'down', 100);
                        scrollResults.scrolled = true;
                        scrollAttempt++;
                    }}
                }}
            }}
            
            // Collect available nodes after scrolling
            paletteDiagram.nodes.each(node => {{
                const data = node.data || {{}};
                
                // Use enhanced text extraction
                const dataText = extractNodeText(data);
                const visualText = getNodeVisibleText(node);
                const key = data.key || '';
                
                const displayText = dataText || visualText;
                if (displayText || key) {{
                    const displayInfo = displayText ? (key ? key + ' "' + displayText + '"' : '"' + displayText + '"') : key;
                    scrollResults.available_after_scroll.push(displayInfo);
                }}
            }});
            
            return scrollResults;
        }}
        """
        
        try:
            if element_text:
                logger.info(f"Scrolling GoJS palette to find element: '{element_text}'")
            else:
                logger.info(f"Scrolling GoJS palette in direction: '{direction}'")
            result = page.evaluate(scroll_script)
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result.get('error'):
                logger.error(f"Palette scroll failed: {result['error']}")
                return ActionResult.failure_result(
                    message=result['error'],
                    execution_time_ms=execution_time_ms
                )
            
            # Wait for virtualized nodes to load
            page.wait_for_timeout(300)
            
            if element_text and not result.get('found_element'):
                available = result.get('available_after_scroll', [])[:20]
                logger.error(f"Element '{element_text}' not found in palette after scrolling")
                return ActionResult.failure_result(
                    message=f"Element '{element_text}' not found in palette. Available nodes: {', '.join(available[:10])}",
                    data=result,
                    execution_time_ms=execution_time_ms
                )
            
            msg = f"Scrolled palette"
            if element_text and result.get('found_element'):
                msg = f"Scrolled palette to '{element_text}'"
            
            logger.info(f"{msg} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=msg,
                data=result,
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Palette scroll failed: {e}")
            return ActionResult.failure_result(
                message=f"Failed to scroll palette: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class GoJSScrollCanvasAction(IBrowserAction):
    """
    Scroll within the main GoJS canvas/diagram to find and bring a node into view.
    
    Unlike GoJSScrollPaletteAction which targets the palette (side panel),
    this action scrolls the MAIN CANVAS diagram to find nodes that may be
    off-screen (e.g., nodes below the visible viewport area).
    
    Parameters:
        element_text: Text/name of the element to scroll to
        direction: 'down', 'up', or 'to_element' (default: 'to_element')
        scroll_amount: Pixels to scroll (for 'down'/'up' modes)
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass
    
    def _extract_element_from_description(self, description: str) -> Optional[str]:
        """
        Extract element name from description if element_text wasn't provided.
        
        Examples:
            "Scroll canvas to find Multilevel Rule" -> "Multilevel Rule"
            "Scroll to 'Product Code' in canvas" -> "Product Code"
            "Scroll down to find 'Multilevel Rule'" -> "Multilevel Rule"
        """
        import re
        
        if not description:
            return None
        
        # Pattern 1: Text in quotes
        quoted_match = re.search(r"['\"]([^'\"]+)['\"]", description)
        if quoted_match:
            return quoted_match.group(1)
        
        # Pattern 2: "to find X" pattern
        find_match = re.search(r"to\s+find\s+([A-Za-z][A-Za-z0-9\s()]+)", description, re.IGNORECASE)
        if find_match:
            result = find_match.group(1).strip()
            # Remove trailing "in canvas" or similar
            result = re.sub(r'\s+in\s+(canvas|diagram).*$', '', result, flags=re.IGNORECASE)
            return result
        
        # Pattern 3: "scroll to X" pattern
        scroll_to_match = re.search(r"scroll\s+(?:canvas\s+)?to\s+([A-Za-z][A-Za-z0-9\s()]+)", description, re.IGNORECASE)
        if scroll_to_match:
            result = scroll_to_match.group(1).strip()
            result = re.sub(r'\s+in\s+(canvas|diagram).*$', '', result, flags=re.IGNORECASE)
            return result
        
        return None
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        element_text = kwargs.get('element_text') or kwargs.get('node_identifier') or ''
        direction = kwargs.get('direction', 'to_element')
        scroll_amount = kwargs.get('scroll_amount', 300)
        description = kwargs.get('description', '')
        start_time = time.time()
        
        # If element_text is empty, try to extract from description
        if not element_text and description:
            extracted = self._extract_element_from_description(description)
            if extracted:
                element_text = extracted
                logger.info(f"Extracted element_text from description: '{element_text}'")
        
        logger.info(f"Scroll canvas params: element_text='{element_text}', direction='{direction}'")
        
        scroll_script = f"""
        () => {{
            const targetText = {repr(element_text)}.toLowerCase();
            const direction = '{direction}';
            const scrollAmount = {scroll_amount};
            
            const goLib = typeof go !== 'undefined' ? go : null;
            if (!goLib) {{
                return {{ error: 'GoJS library not found' }};
            }}
            
            // Collect ALL diagrams
            const allDiagrams = [];
            const seenDivs = new Set();
            
            // Method 1: Common variable names
            const names = ['myDiagram', 'diagram', 'mainDiagram', 'myPalette', 'palette', 'componentPalette'];
            for (const name of names) {{
                try {{
                    const d = eval(name);
                    if (d && d instanceof goLib.Diagram && d.div && !seenDivs.has(d.div.id || d.div)) {{
                        seenDivs.add(d.div.id || d.div);
                        allDiagrams.push({{ diagram: d, name: name }});
                    }}
                }} catch(e) {{}}
            }}
            
            // Method 2: Search window object
            for (const key in window) {{
                try {{
                    const val = window[key];
                    if (val && val instanceof goLib.Diagram && val.div && !seenDivs.has(val.div.id || val.div)) {{
                        seenDivs.add(val.div.id || val.div);
                        allDiagrams.push({{ diagram: val, name: key }});
                    }}
                }} catch(e) {{}}
            }}
            
            // Method 3: Find diagrams by canvas elements
            const canvases = document.querySelectorAll('canvas');
            canvases.forEach(canvas => {{
                const parent = canvas.parentElement;
                if (parent) {{
                    try {{
                        const d = goLib.Diagram.fromDiv(parent);
                        if (d && !seenDivs.has(parent.id || parent)) {{
                            seenDivs.add(parent.id || parent);
                            allDiagrams.push({{ diagram: d, name: parent.id || 'canvas-diagram' }});
                        }}
                    }} catch(e) {{}}
                }}
            }});
            
            // Find the MAIN CANVAS (not palette) - opposite logic from palette action
            let mainDiagram = null;
            let mainDiagramName = '';
            
            // First: look for diagrams named 'myDiagram', 'diagram', 'mainDiagram'
            for (const info of allDiagrams) {{
                const name = info.name.toLowerCase();
                if (name === 'mydiagram' || name === 'diagram' || name === 'maindiagram') {{
                    mainDiagram = info.diagram;
                    mainDiagramName = info.name;
                    break;
                }}
            }}
            
            // Second: find the widest non-palette diagram
            if (!mainDiagram) {{
                let maxWidth = 0;
                for (const info of allDiagrams) {{
                    const d = info.diagram;
                    const div = d.div;
                    if (!div) continue;
                    
                    const rect = div.getBoundingClientRect();
                    const name = info.name.toLowerCase();
                    
                    // Skip palettes
                    const isPalette = name.includes('palette') || 
                                     (rect.width < 400 && rect.left < 400 && name !== 'mydiagram');
                    
                    if (!isPalette && rect.width > maxWidth) {{
                        maxWidth = rect.width;
                        mainDiagram = d;
                        mainDiagramName = info.name;
                    }}
                }}
            }}
            
            // Fallback: use widest diagram overall
            if (!mainDiagram && allDiagrams.length > 0) {{
                let maxWidth = 0;
                for (const info of allDiagrams) {{
                    const div = info.diagram.div;
                    if (div) {{
                        const rect = div.getBoundingClientRect();
                        if (rect.width > maxWidth) {{
                            maxWidth = rect.width;
                            mainDiagram = info.diagram;
                            mainDiagramName = info.name;
                        }}
                    }}
                }}
            }}
            
            if (!mainDiagram) {{
                return {{ error: 'No main canvas diagram found' }};
            }}
            
            console.log('[SCROLL_CANVAS] Using main diagram:', mainDiagramName);
            
            // Helper to get visible text from rendered elements
            function getNodeVisibleText(node) {{
                const texts = [];
                function findText(obj) {{
                    if (!obj) return;
                    if (obj.text && typeof obj.text === 'string') texts.push(obj.text);
                    if (obj.elements) try {{ obj.elements.each(el => findText(el)); }} catch(e) {{}}
                }}
                findText(node);
                for (const t of texts) if (t && t.length > 1) return t;
                return '';
            }}
            
            // Helper to extract text from node data
            function extractNodeText(data) {{
                if (!data) return '';
                if (data.text && typeof data.text === 'string') return data.text;
                if (data.name && typeof data.name === 'string') return data.name;
                if (data.label && typeof data.label === 'string') return data.label;
                if (data.title && typeof data.title === 'string') return data.title;
                if (data.header && typeof data.header === 'string') return data.header;
                if (data.content && typeof data.content === 'string') return data.content;
                if (data.item) {{
                    if (typeof data.item === 'string') return data.item;
                    if (typeof data.item === 'object') {{
                        if (data.item.text) return data.item.text;
                        if (data.item.name) return data.item.name;
                        if (data.item.label) return data.item.label;
                    }}
                }}
                return '';
            }}
            
            const scrollResults = {{
                scrolled: false,
                found_element: false,
                available_after_scroll: [],
                scroll_direction: direction,
                diagram_name: mainDiagramName
            }};
            
            if (direction === 'down') {{
                mainDiagram.scroll('pixel', 'down', scrollAmount);
                scrollResults.scrolled = true;
            }} else if (direction === 'up') {{
                mainDiagram.scroll('pixel', 'up', scrollAmount);
                scrollResults.scrolled = true;
            }} else if (direction === 'to_element' && targetText) {{
                // Search through all nodes in the main canvas diagram
                let found = false;
                
                mainDiagram.nodes.each(node => {{
                    if (found) return;
                    const data = node.data || {{}};
                    
                    let text = extractNodeText(data).toLowerCase();
                    const visualText = getNodeVisibleText(node).toLowerCase();
                    const key = (data.key || '').toLowerCase();
                    
                    if (text.includes(targetText) || visualText.includes(targetText) || key.includes(targetText)) {{
                        found = true;
                        scrollResults.found_element = true;
                        scrollResults.matched_text = text || visualText || key;
                        
                        // Scroll the diagram to bring this node's bounds into view
                        const bounds = node.actualBounds;
                        if (bounds && !isNaN(bounds.x) && !isNaN(bounds.y)) {{
                            mainDiagram.scrollToRect(bounds);
                            scrollResults.scrolled = true;
                            scrollResults.node_bounds = {{
                                x: bounds.x, y: bounds.y,
                                width: bounds.width, height: bounds.height
                            }};
                        }}
                    }}
                }});
                
                // If not found by direct search, try searching in group members (expanded groups)
                if (!found) {{
                    mainDiagram.nodes.each(node => {{
                        if (found) return;
                        // Check if this is a group with member parts
                        if (node instanceof goLib.Group && node.memberParts) {{
                            try {{
                                node.memberParts.each(member => {{
                                    if (found) return;
                                    const data = member.data || {{}};
                                    let text = extractNodeText(data).toLowerCase();
                                    const visualText = getNodeVisibleText(member).toLowerCase();
                                    
                                    if (text.includes(targetText) || visualText.includes(targetText)) {{
                                        found = true;
                                        scrollResults.found_element = true;
                                        scrollResults.matched_text = text || visualText;
                                        
                                        const bounds = member.actualBounds;
                                        if (bounds && !isNaN(bounds.x) && !isNaN(bounds.y)) {{
                                            mainDiagram.scrollToRect(bounds);
                                            scrollResults.scrolled = true;
                                        }}
                                    }}
                                }});
                            }} catch(e) {{}}
                        }}
                    }});
                }}
            }}
            
            // Collect available nodes after scrolling (top-level and group names)
            const seen = new Set();
            mainDiagram.nodes.each(node => {{
                const data = node.data || {{}};
                const dataText = extractNodeText(data);
                const visualText = getNodeVisibleText(node);
                const displayText = dataText || visualText;
                if (displayText && !seen.has(displayText)) {{
                    seen.add(displayText);
                    scrollResults.available_after_scroll.push('"' + displayText + '"');
                }}
            }});
            
            return scrollResults;
        }}
        """
        
        try:
            if element_text:
                logger.info(f"Scrolling GoJS canvas to find element: '{element_text}'")
            else:
                logger.info(f"Scrolling GoJS canvas in direction: '{direction}'")
            result = page.evaluate(scroll_script)
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result.get('error'):
                logger.error(f"Canvas scroll failed: {result['error']}")
                return ActionResult.failure_result(
                    message=result['error'],
                    execution_time_ms=execution_time_ms
                )
            
            # Wait for any layout updates
            page.wait_for_timeout(300)
            
            if element_text and not result.get('found_element'):
                available = result.get('available_after_scroll', [])[:20]
                logger.error(f"Element '{element_text}' not found in canvas after scrolling")
                return ActionResult.failure_result(
                    message=f"Element '{element_text}' not found in canvas. Available nodes: {', '.join(available[:15])}",
                    data=result,
                    execution_time_ms=execution_time_ms
                )
            
            msg = f"Scrolled canvas"
            if element_text and result.get('found_element'):
                msg = f"Scrolled canvas to '{element_text}'"
                matched = result.get('matched_text', '')
                if matched:
                    logger.info(f"   Matched text: '{matched}'")
            
            logger.info(f"{msg} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=msg,
                data=result,
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Canvas scroll failed: {e}")
            return ActionResult.failure_result(
                message=f"Failed to scroll canvas: {str(e)}",
                execution_time_ms=execution_time_ms
            )
