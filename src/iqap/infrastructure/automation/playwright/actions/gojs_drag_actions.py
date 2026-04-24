"""
GoJS Drag and Drop Actions

Actions for drag and drop operations in GoJS diagrams.
Supports dragging from palette to canvas and between nodes.
"""
import time
import logging
from typing import Any, Dict, Optional, Tuple
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class GoJSDragAndDropAction(IBrowserAction):
    """
    Drag and drop action for GoJS diagrams.
    
    Supports dragging:
    - From palette (DOM or GoJS) to canvas (GoJS)
    - From GoJS node to GoJS node
    
    Parameters:
        source_identifier: Name/text of the source element to drag
        target_identifier: Name/text of the target element to drop on
        source_type: 'palette' or 'canvas' (default: 'palette')
        target_type: 'palette' or 'canvas' (default: 'canvas')
        description: Optional description for logging
    
    Example test instruction:
        "Drag 'Characteristic' from palette to 'Fields' in canvas"
    """
    
    def _extract_source_and_target_from_description(self, description: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Extract source and target identifiers from drag description.
        
        Handles formats like:
        - "Drag 'Characteristic' from palette to 'Fields' in canvas"
        - "Drag 'Key Figure' to 'Fields'"
        - "Connect 'Employees' to 'Salary Increment'"
        
        Returns:
            Tuple of (source_identifier, target_identifier)
        """
        import re
        
        if not description:
            return None, None
        
        logger.debug(f"Extracting source/target from description: '{description}'")
        
        source = None
        target = None
        
        # Source patterns
        source_patterns = [
            r"(?:[Dd]rag|[Cc]onnect|[Ll]ink)\s+['\"]([^'\"]+)['\"]",
            r"(?:[Dd]rag|[Dd]raw)\s+(?:an?\s+)?(?:arrow|line|connection|link)\s+from\s+['\"]([^'\"]+)['\"]",
            r"\bfrom\s+['\"]([^'\"]+)['\"](?:\s+inside\s+['\"][^'\"]+['\"])?\s+to\b",
            r"\bfrom\s+['\"]([^'\"]+)['\"]\s+to\b",
            r"(?:[Dd]rag|[Cc]onnect|[Ll]ink)\s+(\w+(?:\s+\w+)?)\s+from\s+(?:palette|the\s+palette)",
            r"(?:[Dd]rag|[Cc]onnect|[Ll]ink)\s+(\w+)\s+to\s+",
        ]
        
        for pattern in source_patterns:
            source_match = re.search(pattern, description)
            if source_match:
                source = source_match.group(1)
                logger.info(f"Found source from pattern: '{source}'")
                break
        
        # Target patterns
        target_patterns = [
            r"(?:below|under|above|next\s+to|beside)\s+['\"]([^'\"]+)['\"]",
            # Handle "below/under/above Target in canvas" (unquoted, multi-word target)
            r"(?:below|under|above|next\s+to|beside)\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)\s+in\s+(?:the\s+)?(?:canvas|palette)",
            r"\bto\s+['\"]([^'\"]+)['\"](?:\s+in\s+(?:canvas|palette))?",
            r"drop\s+(?:it\s+)?(?:\w+\s+)?['\"]([^'\"]+)['\"]",
            r"\band\s+['\"]([^'\"]+)['\"]",
            # Handle "inside 'Target' in canvas" (quoted)
            r"\binside\s+['\"]([^'\"]+)['\"](?:\s+in\s+(?:canvas|palette))?",
            # Handle "inside Target in canvas" (unquoted, multi-word target before "in canvas/palette")
            r"\binside\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)\s+in\s+(?:the\s+)?(?:canvas|palette)",
            # Handle "to Target in canvas" (unquoted, multi-word target)
            r"\bto\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)\s+in\s+(?:the\s+)?(?:canvas|palette)",
            r"\bto\s+(\w+(?:\s+\w+)?)\s+in\s+(?:the\s+)?canvas",
            r"\bto\s+(\w+)\s*$",
            # Handle "drop it inside Target in canvas" (unquoted)
            r"drop\s+(?:it\s+)?inside\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)",
            # Handle "drop below/under/above Target in canvas" (unquoted, after drop keyword)
            r"drop\s+(?:it\s+)?(?:below|under|above|next\s+to|beside)\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)\s+in\s+(?:the\s+)?(?:canvas|palette)",
            # Handle "drop it in Target in canvas" (unquoted, "in" used instead of "to"/"inside")
            r"drop\s+(?:it\s+)?in\s+([A-Z][\w]+(?:\s+[A-Z][\w]+)*)\s+in\s+(?:the\s+)?(?:canvas|palette)",
        ]
        
        for pattern in target_patterns:
            target_match = re.search(pattern, description, re.IGNORECASE)
            if target_match:
                target = target_match.group(1)
                logger.info(f"Extracted from description: source='{source}', target='{target}'")
                return source, target
        
        # Fallback: Find all quoted strings
        if source:
            all_quoted = re.findall(r"['\"]([^'\"]+)['\"]", description)
            if len(all_quoted) >= 2:
                for quoted in all_quoted[1:]:
                    if quoted.lower() != source.lower():
                        target = quoted
                        logger.info(f"Extracted from description (second quoted): source='{source}', target='{target}'")
                        return source, target
        
        logger.warning(f"Could not extract source/target from description: '{description}'")
        return source, target
    
    def validate_parameters(self, **kwargs: Any) -> None:
        logger.info(f"GoJSDragAndDropAction received kwargs: {list(kwargs.keys())}")
        
        source_keys = ['source_identifier', 'source', 'from', 'from_element', 'drag_element', 'node_identifier']
        target_keys = ['target_identifier', 'target', 'to', 'to_element', 'drop_element', 'drop_target']
        
        has_source = any(k in kwargs and kwargs[k] for k in source_keys)
        has_target = any(k in kwargs and kwargs[k] for k in target_keys)
        
        if not has_source or not has_target:
            description = kwargs.get('description', '')
            extracted_source, extracted_target = self._extract_source_and_target_from_description(description)
            
            if not has_source and extracted_source:
                kwargs['source_identifier'] = extracted_source
                has_source = True
            
            if not has_target and extracted_target:
                kwargs['target_identifier'] = extracted_target
                has_target = True
        
        if not has_source:
            raise ValueError("GoJSDragAndDropAction requires 'source_identifier' parameter")
        if not has_target:
            raise ValueError("GoJSDragAndDropAction requires 'target_identifier' parameter")
    
    def _get_source_identifier(self, **kwargs: Any) -> str:
        source_keys = ['source_identifier', 'source', 'from', 'from_element', 'drag_element', 'node_identifier']
        for key in source_keys:
            if key in kwargs and kwargs[key]:
                return kwargs[key]
        return ''
    
    def _get_target_identifier(self, **kwargs: Any) -> str:
        target_keys = ['target_identifier', 'target', 'to', 'to_element', 'drop_element', 'drop_target']
        for key in target_keys:
            if key in kwargs and kwargs[key]:
                return kwargs[key]
        return ''
    
    def _find_element_coordinates(self, page: Page, identifier: str, element_type: str, from_expanded: bool = False, for_drop: bool = False, exact_match_only: bool = False) -> Optional[Dict]:
        """
        Find element coordinates by identifier.
        
        Args:
            page: Playwright page
            identifier: Text/name of the element to find
            element_type: 'palette' or 'canvas'
            from_expanded: Whether to look in expanded group
            for_drop: If True and target is a Group with children, return coordinates
                      below the last child (for proper PaPM drop behavior)
            exact_match_only: If True, only match exact text matches (no partial matches).
                             Use this for source elements in drag operations to prevent
                             "Model Table" from matching "Model Table HANA"
        """
        wants_palette = element_type == 'palette'
        wants_canvas = element_type == 'canvas'
        
        find_script = f"""
        () => {{
            const nodeId = '{identifier}';
            const wantsPalette = {str(wants_palette).lower()};
            const wantsCanvas = {str(wants_canvas).lower()};
            const fromExpanded = {str(from_expanded).lower()};
            const forDrop = {str(for_drop).lower()};
            const exactMatchOnly = {str(exact_match_only).lower()};
            
            const categoryNameMap = {{
                'envf': 'fields', 'cha': 'characteristic', 'kyf': 'key figure', 'uni': 'unit'
            }};
            
            // Find all GoJS diagrams
            let allDiagrams = [];
            const globalVars = ['diagram', 'myDiagram', 'myPalette', 'palette', 'mainDiagram'];
            for (const varName of globalVars) {{
                try {{
                    const diag = window[varName];
                    if (diag && diag.nodes && typeof diag.nodes.each === 'function') {{
                        if (!allDiagrams.some(d => d.diagram === diag)) {{
                            allDiagrams.push({{ name: varName, diagram: diag }});
                        }}
                    }}
                }} catch(e) {{}}
            }}
            
            // Find via canvas elements
            if (typeof go !== 'undefined' && go.Diagram) {{
                document.querySelectorAll('canvas').forEach((canvas, idx) => {{
                    try {{
                        const parent = canvas.parentElement;
                        if (parent) {{
                            const diag = go.Diagram.fromDiv(parent);
                            if (diag && !allDiagrams.some(d => d.diagram === diag)) {{
                                allDiagrams.push({{ name: 'canvas_' + idx, diagram: diag }});
                            }}
                        }}
                    }} catch(e) {{}}
                }});
            }}
            
            // Identify diagram types
            const diagramsWithPosition = allDiagrams.map((d, idx) => {{
                try {{
                    const div = d.diagram.div;
                    const rect = div ? div.getBoundingClientRect() : {{ x: 0, width: 1000 }};
                    const isPalette = d.name.toLowerCase().includes('palette') || 
                                     (rect.width < 350 && rect.left < 350);
                    return {{
                        ...d,
                        x: rect.x || rect.left || 0,
                        width: rect.width || 1000,
                        diagramType: isPalette ? 'palette' : 'canvas'
                    }};
                }} catch(e) {{
                    return {{ ...d, x: 0, width: 1000, diagramType: 'canvas' }};
                }}
            }});
            
            // Filter by requested type
            let diagramsToSearch = diagramsWithPosition;
            if (wantsPalette) {{
                const palettes = diagramsWithPosition.filter(d => d.diagramType === 'palette');
                if (palettes.length > 0) diagramsToSearch = palettes;
            }} else if (wantsCanvas) {{
                const canvases = diagramsWithPosition.filter(d => d.diagramType === 'canvas');
                if (canvases.length > 0) diagramsToSearch = canvases;
            }}
            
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
            
            // FIX: For SAP PaPM, certain nodes require dropping near the LAST child element
            // Find the last element inside the group and drop slightly below it (y+5)
            function getGroupDropPosition(groupNode, diag) {{
                if (!(groupNode instanceof go.Group)) {{
                    return null;  // Not a group, use normal coordinates
                }}
                
                // Collect all children and find the one with maximum Y (lowest on screen)
                let childCount = 0;
                let lastChild = null;
                let maxY = -Infinity;
                
                try {{
                    groupNode.memberParts.each(member => {{
                        if (member instanceof go.Node || member instanceof go.Group) {{
                            childCount++;
                            const memberBounds = member.actualBounds;
                            // Find the child with the largest Y (bottom-most element)
                            const memberBottomY = memberBounds.y + memberBounds.height;
                            if (memberBottomY > maxY) {{
                                maxY = memberBottomY;
                                lastChild = member;
                            }}
                        }}
                    }});
                }} catch(e) {{}}
                
                let dropX, dropY;
                
                if (lastChild && childCount > 0) {{
                    // Drop below the last child element (x stays same, y = lastChild.bottom + 50)
                    // Using 50px offset to clear text labels/areas inside nodes
                    const lastChildBounds = lastChild.actualBounds;
                    const groupBounds = groupNode.actualBounds;
                    
                    dropX = lastChildBounds.centerX;
                    let targetY = lastChildBounds.y + lastChildBounds.height + 50;
                    
                    // Bounds check: ensure we don't go outside the group
                    const groupBottom = groupBounds.y + groupBounds.height - 10;  // 10px margin from bottom
                    if (targetY > groupBottom) {{
                        // If 50px would go out of bounds, use the safe area near bottom of group
                        targetY = groupBottom;
                        console.log(' [DROP] Adjusted to stay within bounds: y=' + targetY);
                    }}
                    
                    dropY = targetY;
                    console.log(' [DROP] Dropping below last child at y=' + dropY + ' (+50px), group has ' + childCount + ' children');
                }} else {{
                    // No children yet - use group center
                    const bounds = groupNode.actualBounds;
                    dropX = bounds.centerX;
                    dropY = bounds.centerY;
                    console.log(' [DROP] No children - dropping at group center');
                }}
                
                return {{
                    x: dropX,
                    y: dropY,
                    childCount: childCount,
                    adjusted: true
                }};
            }}
            
            // Search for matches
            const allMatches = [];
            const searchLower = nodeId.toLowerCase();
            
            for (const diagInfo of diagramsToSearch) {{
                const diag = diagInfo.diagram;
                try {{
                    diag.nodes.each(node => {{
                        const data = node.data || {{}};
                        const key = String(data.key || '').toLowerCase();
                        const text = String(data.text || data.name || getNodeVisibleText(node) || '').toLowerCase();
                        const cat = (data.category || '').toLowerCase();
                        
                        if (fromExpanded && key.endsWith('_palette')) return;
                        
                        let matchType = null;
                        let priority = 0;
                        
                        // FIX: Determine if this is a Group node and if it contains other nodes
                        const isGroupNode = node instanceof go.Group;
                        const hasContainingGroup = node.containingGroup !== null;
                        const isLeafNode = !isGroupNode || (isGroupNode && node.memberParts && node.memberParts.count === 0);
                        
                        // FIX: Check if this node's key indicates it's an "instance" item vs a "palette group"
                        // SAP PaPM uses patterns like .mt_env (instance) vs .mt_palette (group header)
                        const isInstanceNode = key.includes('_env') || key.includes('_instance') || key.includes('_item');
                        const isPaletteGroupHeader = key.includes('_palette') || key.endsWith('_group');
                        
                        if (text === searchLower) {{ matchType = 'exact'; priority = 100; }}
                        else if (key === searchLower) {{ matchType = 'key'; priority = 90; }}
                        else if (!exactMatchOnly && text.includes(searchLower)) {{ 
                            // FIX: Skip partial matches when exactMatchOnly is true
                            // This prevents "Model Table" from matching "Model Table HANA"
                            matchType = 'partial'; 
                            priority = 50; 
                        }}
                        else if (!exactMatchOnly && key.includes(searchLower)) {{ matchType = 'key_partial'; priority = 30; }}
                        
                        // FIX: For palette source elements, use sophisticated priority adjustments
                        if (wantsPalette && !forDrop) {{
                            // Strongly prefer instance nodes (actual draggable items)
                            if (isInstanceNode) {{
                                priority += 50;  // Boost instance nodes
                                console.log('[GoJS Search] Boosted instance node: ' + key + ' (priority +50)');
                            }}
                            
                            // Strongly deprioritize palette group headers
                            if (isPaletteGroupHeader) {{
                                priority -= 80;  // Strong reduction for group headers
                                console.log('[GoJS Search] Deprioritized palette group header: ' + key + ' (priority -80)');
                            }}
                            
                            // Prefer nodes that are INSIDE groups (leaf items) over group containers
                            if (hasContainingGroup && !isPaletteGroupHeader) {{
                                priority += 30;  // Boost nodes inside groups
                                console.log('[GoJS Search] Boosted contained node: ' + key + ' (inside group, priority +30)');
                            }}
                            
                            // Deprioritize Group nodes that contain other nodes (they're containers)
                            if (isGroupNode && !isLeafNode) {{
                                priority -= 40;
                                console.log('[GoJS Search] Deprioritized Group container: ' + text + ' (has children, priority -40)');
                            }}
                        }}
                        
                        if (matchType) {{
                            let dropX, dropY;
                            let dropAdjusted = false;
                            let childCount = 0;
                            
                            // NEW: If this is a drop target, check if it's a group with children
                            if (forDrop) {{
                                const dropPos = getGroupDropPosition(node, diag);
                                if (dropPos) {{
                                    dropX = dropPos.x;
                                    dropY = dropPos.y;
                                    dropAdjusted = dropPos.adjusted;
                                    childCount = dropPos.childCount;
                                }}
                            }}
                            
                            // Default to node center if not adjusted
                            if (!dropAdjusted) {{
                                const bounds = node.actualBounds;
                                dropX = bounds.centerX;
                                dropY = bounds.centerY;
                            }}
                            
                            if (!isNaN(dropX) && !isNaN(dropY)) {{
                                const docPoint = diag.transformDocToView(new go.Point(dropX, dropY));
                                const divRect = diag.div.getBoundingClientRect();
                                const finalX = divRect.left + docPoint.x;
                                const finalY = divRect.top + docPoint.y;
                                
                                if (!isNaN(finalX) && !isNaN(finalY)) {{
                                    allMatches.push({{
                                        node: node,
                                        text: text,
                                        priority: priority,
                                        x: finalX,
                                        y: finalY,
                                        diagramType: diagInfo.diagramType,
                                        isGroup: node instanceof go.Group,
                                        dropAdjusted: dropAdjusted,
                                        childCount: childCount
                                    }});
                                }}
                            }}
                        }}
                    }});
                }} catch(e) {{}}
            }}
            
            if (allMatches.length > 0) {{
                allMatches.sort((a, b) => b.priority - a.priority);
                const best = allMatches[0];
                
                // FIX: Log all matches found for debugging
                if (allMatches.length > 1) {{
                    console.log('[GoJS Search] Found ' + allMatches.length + ' matches for "' + nodeId + '":');
                    allMatches.forEach((m, i) => {{
                        console.log('  [' + i + '] text="' + m.text + '", priority=' + m.priority + ', isGroup=' + m.isGroup);
                    }});
                }}
                
                return {{
                    found: true,
                    x: best.x,
                    y: best.y,
                    node_key: best.node.data.key,
                    node_text: best.text,  // FIX: Include matched text for debugging
                    diagram_type: best.diagramType,
                    is_group: best.isGroup,
                    drop_adjusted: best.dropAdjusted,
                    child_count: best.childCount,
                    match_count: allMatches.length  // FIX: Include how many matches were found
                }};
            }}
            
            return {{ found: false }};
        }}
        """
        
        try:
            result = page.evaluate(find_script)
            if result.get('found'):
                x_coord = result.get('x')
                y_coord = result.get('y')
                if x_coord is not None and y_coord is not None:
                    drop_info = ""
                    if result.get('drop_adjusted'):
                        drop_info = f" (adjusted: below {result.get('child_count')} existing children)"
                    logger.info(f"   Found GoJS node '{identifier}' at ({x_coord:.0f}, {y_coord:.0f}){drop_info}")
                    return {
                        'x': x_coord, 
                        'y': y_coord, 
                        'source': 'gojs', 
                        'node_key': result.get('node_key'),
                        'is_group': result.get('is_group', False),
                        'drop_adjusted': result.get('drop_adjusted', False),
                        'child_count': result.get('child_count', 0)
                    }
        except Exception as e:
            logger.warning(f"   GoJS search failed: {e}")
        
        return None
    
    def _try_api_based_drop(self, page: Page, source_palette_key: str, target_canvas_key: str, source_text: str, children_before: int) -> bool:
        """
        Fallback: Use GoJS API to programmatically add a node from palette to canvas.
        After adding, fires ExternalObjectsDropped event to trigger the application's
        initialization logic (which sets default values like rule IDs).
        
        Returns True if the API-based drop succeeded, False otherwise.
        """
        try:
            result = page.evaluate("""
            (params) => {
                const sourcePaletteKey = params.sourcePaletteKey;
                const targetCanvasKey = params.targetCanvasKey;
                const childrenBefore = params.childrenBefore;
                
                const goLib = typeof go !== 'undefined' ? go : window.go;
                if (!goLib) return { success: false, reason: 'gojs_not_found' };
                
                // Find palette and canvas diagrams
                let paletteDiagram = null;
                let canvasDiagram = null;
                
                // Check global variables first
                for (const varName of ['myPalette', 'palette']) {
                    try {
                        if (window[varName] && window[varName].nodes && typeof window[varName].nodes.each === 'function') {
                            paletteDiagram = window[varName];
                            break;
                        }
                    } catch(e) {}
                }
                for (const varName of ['diagram', 'myDiagram', 'mainDiagram']) {
                    try {
                        if (window[varName] && window[varName].nodes && typeof window[varName].nodes.each === 'function') {
                            const div = window[varName].div;
                            const rect = div ? div.getBoundingClientRect() : { width: 1000 };
                            if (rect.width >= 350) {
                                canvasDiagram = window[varName];
                                break;
                            }
                        }
                    } catch(e) {}
                }
                
                // Fallback: find via canvas elements
                if (!paletteDiagram || !canvasDiagram) {
                    document.querySelectorAll('canvas').forEach(canvas => {
                        try {
                            const parent = canvas.parentElement;
                            if (!parent) return;
                            const diag = goLib.Diagram.fromDiv(parent);
                            if (!diag) return;
                            const div = diag.div;
                            const rect = div.getBoundingClientRect();
                            const isPalette = rect.width < 350 && rect.left < 350;
                            if (isPalette && !paletteDiagram) paletteDiagram = diag;
                            else if (!isPalette && !canvasDiagram) canvasDiagram = diag;
                        } catch(e) {}
                    });
                }
                
                if (!paletteDiagram) return { success: false, reason: 'palette_diagram_not_found' };
                if (!canvasDiagram) return { success: false, reason: 'canvas_diagram_not_found' };
                
                // Find source node in palette
                const sourceNode = paletteDiagram.findNodeForKey(sourcePaletteKey);
                if (!sourceNode) return { success: false, reason: 'source_not_found: ' + sourcePaletteKey };
                
                // Find target group in canvas
                const targetGroup = canvasDiagram.findNodeForKey(targetCanvasKey);
                if (!targetGroup) return { success: false, reason: 'target_not_found: ' + targetCanvasKey };
                if (!(targetGroup instanceof goLib.Group)) return { success: false, reason: 'target_not_a_group' };
                
                // Deep copy source node data
                const sourceData = sourceNode.data;
                const newData = JSON.parse(JSON.stringify(sourceData));
                
                // Generate a UUID-style key (matching PaPM's key format)
                function generateUUID() {
                    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
                        const r = Math.random() * 16 | 0;
                        const v = c === 'x' ? r : (r & 0x3 | 0x8);
                        return v.toString(16);
                    });
                }
                newData.key = generateUUID();
                newData.group = targetCanvasKey;
                
                // Transform palette category to canvas category if needed
                const originalCategory = newData.category || '';
                if (originalCategory.includes('_palette')) {
                    const baseCat = originalCategory.split('_palette')[0];
                    newData.category = baseCat;
                    console.log('[API Drop] Transformed category: ' + originalCategory + ' → ' + baseCat);
                }
                
                // Calculate position inside the target group
                const targetBounds = targetGroup.actualBounds;
                let dropX = targetBounds.centerX;
                let dropY = targetBounds.centerY;
                
                // If group has children, place below the last one
                let lastChildBottom = targetBounds.y;
                targetGroup.memberParts.each(member => {
                    if (member instanceof goLib.Node || member instanceof goLib.Group) {
                        const memberBottom = member.actualBounds.y + member.actualBounds.height;
                        if (memberBottom > lastChildBottom) {
                            lastChildBottom = memberBottom;
                            dropX = member.actualBounds.centerX;
                        }
                    }
                });
                if (lastChildBottom > targetBounds.y) {
                    dropY = lastChildBottom + 30;
                }
                
                newData.loc = dropX + ' ' + dropY;
                
                // Add the node to the model
                try {
                    canvasDiagram.startTransaction('api_palette_drop');
                    canvasDiagram.model.addNodeData(newData);
                    canvasDiagram.commitTransaction('api_palette_drop');
                    console.log('[API Drop] Added node with key: ' + newData.key + ' to group: ' + targetCanvasKey);
                } catch(e) {
                    return { success: false, reason: 'add_node_failed: ' + e.message };
                }
                
                // Verify by checking children count
                const childrenAfter = targetGroup.memberParts.count;
                if (childrenAfter > childrenBefore) {
                    const newNode = canvasDiagram.findNodeForKey(newData.key);
                    
                    if (newNode) {
                        // Select the new node so inspector will work
                        canvasDiagram.select(newNode);
                        
                        // CRITICAL: Fire ExternalObjectsDropped event to trigger
                        // the application's initialization logic (sets default values
                        // like rule IDs, descriptions, etc.)
                        try {
                            // Build a Set of the newly dropped parts (as GoJS expects)
                            const droppedParts = new goLib.Set();
                            droppedParts.add(newNode);
                            
                            // Try to raise the ExternalObjectsDropped DiagramEvent
                            // GoJS uses this event to notify the app about palette drops
                            if (typeof canvasDiagram.raiseDiagramEvent === 'function') {
                                canvasDiagram.raiseDiagramEvent('ExternalObjectsDropped', droppedParts);
                                console.log('[API Drop] Raised ExternalObjectsDropped event');
                            }
                        } catch(eventErr) {
                            console.log('[API Drop] ExternalObjectsDropped event error: ' + eventErr.message);
                            
                            // Alternative: Try to find and call the listener directly
                            try {
                                const listeners = canvasDiagram.modelChangedListeners || canvasDiagram._diagramListeners;
                                if (listeners) {
                                    console.log('[API Drop] Trying direct listener invocation...');
                                }
                            } catch(e2) {}
                        }
                        
                        // Also try triggering a "Modified" event to let the app know
                        // the model has changed (some apps listen for this)
                        try {
                            canvasDiagram.isModified = true;
                            canvasDiagram.raiseDiagramEvent('Modified');
                            console.log('[API Drop] Raised Modified event');
                        } catch(modErr) {
                            // Not critical
                        }
                    }
                    
                    return { 
                        success: true, 
                        newKey: newData.key,
                        childrenBefore: childrenBefore,
                        childrenAfter: childrenAfter,
                        eventFired: true
                    };
                }
                
                return { 
                    success: false, 
                    reason: 'children_unchanged_after_api',
                    childrenBefore: childrenBefore,
                    childrenAfter: childrenAfter
                };
            }
            """, {
                "sourcePaletteKey": source_palette_key,
                "targetCanvasKey": target_canvas_key,
                "childrenBefore": children_before
            })
            
            if result.get('success'):
                logger.info(f"   API-based drop SUCCEEDED: {result.get('childrenBefore')} → {result.get('childrenAfter')} children (key: {result.get('newKey')})")
                if result.get('eventFired'):
                    logger.info(f"   ExternalObjectsDropped event fired for application initialization")
                
                # Wait for the application to process the event and initialize defaults
                page.wait_for_timeout(1000)
                return True
            else:
                logger.warning(f"   API-based drop FAILED: {result.get('reason')}")
                return False
        except Exception as e:
            logger.warning(f"   API-based drop error: {e}")
            return False
    
    def _is_link_creation(self, description: str) -> bool:
        """Detect if the drag operation is for creating a link/arrow between nodes."""
        if not description:
            return False
        desc_lower = description.lower()
        link_keywords = ['arrow', 'link', 'connection', 'connect', 'draw a line']
        return any(kw in desc_lower for kw in link_keywords)
    
    def _create_link(self, page: Page, source_id: str, target_id: str,
                     source_context: str, target_context: str,
                     description: str) -> ActionResult:
        """
        Create a GoJS link (arrow/connection) between two nodes.
        
        Uses the GoJS API to find nodes by text within their parent context
        and creates a link between them.
        """
        start_time = time.time()
        
        logger.info(f"GoJS Link Creation: '{source_id}' (in {source_context}) → '{target_id}' (in {target_context})")
        
        # JavaScript to find nodes by text within parent context and create a link
        create_link_script = """
        (params) => {
            const { sourceText, targetText, sourceContext, targetContext } = params;
            const goLib = typeof go !== 'undefined' ? go : window.go;
            if (!goLib) return { error: 'GoJS library not found' };
            
            // Helper to extract text from node data
            function extractText(data) {
                if (!data) return '';
                return data.text || data.name || data.label || data.title || data.DESCR || '';
            }
            
            // Helper to get visual text from rendered node
            function getVisualText(node) {
                if (!node || !node.findMainElement) return '';
                try {
                    let texts = [];
                    node.elements.each(el => {
                        if (el instanceof goLib.TextBlock && el.text) {
                            texts.push(el.text);
                        }
                    });
                    return texts.join(' ').trim();
                } catch(e) { return ''; }
            }
            
            // Helper to get text for a node
            function getNodeText(node) {
                const data = node.data || {};
                let text = extractText(data);
                if (!text) text = getVisualText(node);
                return text;
            }
            
            // Find all diagrams
            let mainDiagram = null;
            const canvases = document.querySelectorAll('canvas');
            for (const canvas of canvases) {
                const parent = canvas.parentElement;
                if (!parent) continue;
                try {
                    const diag = goLib.Diagram.fromDiv(parent);
                    if (diag && !diag.isReadOnly) {
                        // Prefer non-palette (main canvas)
                        const divId = parent.id || '';
                        if (!divId.toLowerCase().includes('palette') && divId !== 'canvas_0') {
                            mainDiagram = diag;
                            break;
                        }
                        if (!mainDiagram) mainDiagram = diag;
                    }
                } catch(e) {}
            }
            // Also check global vars
            if (!mainDiagram) {
                for (const varName of ['diagram', 'myDiagram', 'mainDiagram']) {
                    try {
                        const d = window[varName];
                        if (d && d.model && d.nodes) { mainDiagram = d; break; }
                    } catch(e) {}
                }
            }
            
            if (!mainDiagram) return { error: 'No GoJS diagram found' };
            
            // Find a node matching text within a parent context
            // Skips collapsed/non-visible nodes and uses strict context matching
            // Also uses _lastClickedNodeContext for "sticky context" disambiguation
            function findNodeInContext(diagram, text, context) {
                const textLower = text.toLowerCase().trim();
                const ctxLower = context ? context.toLowerCase().trim().replace(/\\s+\\d+\\s*$/, '').trim() : '';
                
                // STICKY CONTEXT: When no explicit context, use last clicked node's group
                const stickyCtx = (!ctxLower && window._lastClickedNodeContext) 
                    ? window._lastClickedNodeContext : null;
                const stickyAge = stickyCtx ? (Date.now() - (stickyCtx.timestamp || 0)) : Infinity;
                const useStickyCtx = stickyCtx && stickyAge < 120000; // within 2 minutes
                
                if (useStickyCtx) {
                    console.log('[STICKY] Using last clicked context for "' + text + '": group="' + stickyCtx.groupText + '" key=' + stickyCtx.groupKey);
                }
                
                let bestMatch = null;
                let bestPriority = -1;
                const allMatches = [];
                
                diagram.nodes.each(node => {
                    const nodeText = getNodeText(node);
                    if (!nodeText) return;
                    if (nodeText.toLowerCase().trim() !== textLower) return;
                    
                    // Skip nodes that are not visible (collapsed groups, hidden nodes)
                    // These have NaN or zero-size actualBounds
                    const bounds = node.actualBounds;
                    if (!bounds || isNaN(bounds.centerX) || isNaN(bounds.centerY)) return;
                    if (bounds.width === 0 && bounds.height === 0) return;
                    
                    // Also skip nodes inside collapsed groups
                    if (!node.isVisible()) return;
                    
                    // This node matches the text and is visible. Now check context.
                    let priority = 1;  // Base priority for visible nodes
                    
                    if (ctxLower) {
                        // Check if this node's containing group matches the context
                        let group = node.containingGroup;
                        let depth = 0;
                        while (group) {
                            const groupText = getNodeText(group);
                            if (groupText) {
                                const gt = groupText.toLowerCase().trim();
                                // Strict match: exact or strip trailing numbers
                                const gtBase = gt.replace(/\\s+\\d+\\s*$/, '').trim();
                                if (gt === ctxLower || gtBase === ctxLower) {
                                    // Closer parent = higher priority
                                    priority = 200 - depth;
                                    break;
                                }
                            }
                            group = group.containingGroup;
                            depth++;
                        }
                    } else if (useStickyCtx) {
                        // No explicit context - use sticky context to boost priority
                        const stickyGroupKey = stickyCtx.groupKey;
                        const stickyGroupText = (stickyCtx.groupText || '').toLowerCase();
                        let group = node.containingGroup;
                        let depth = 0;
                        while (group) {
                            const gData = group.data || {};
                            const gKey = String(gData.key || group.key || '');
                            const gText = (gData.text || gData.name || gData.label || gData.title || gData.DESCR || '').toLowerCase();
                            if (gKey === stickyGroupKey || (stickyGroupText && gText === stickyGroupText)) {
                                priority = 150 - depth;  // Higher than base but lower than explicit context
                                console.log('[STICKY] Boosted "' + nodeText + '" priority to ' + priority + ' (in sticky group)');
                                break;
                            }
                            group = group.containingGroup;
                            depth++;
                        }
                    }
                    
                    if (priority > bestPriority) {
                        bestPriority = priority;
                        bestMatch = node;
                    }
                });
                
                return bestMatch;
            }
            
            // Find source and target nodes
            const sourceNode = findNodeInContext(mainDiagram, sourceText, sourceContext);
            const targetNode = findNodeInContext(mainDiagram, targetText, targetContext);
            
            if (!sourceNode) {
                return { error: 'Source node "' + sourceText + '" not found in context "' + sourceContext + '"' };
            }
            if (!targetNode) {
                return { error: 'Target node "' + targetText + '" not found in context "' + targetContext + '"' };
            }
            
            const sourceKey = sourceNode.key || (sourceNode.data ? sourceNode.data.key : null);
            const targetKey = targetNode.key || (targetNode.data ? targetNode.data.key : null);
            
            if (sourceKey === targetKey) {
                return { error: 'Source and target are the same node (key: ' + sourceKey + ')' };
            }
            
            console.log('Found source: key=' + sourceKey + ' text=' + getNodeText(sourceNode));
            console.log('Found target: key=' + targetKey + ' text=' + getNodeText(targetNode));
            
            // Compute viewport (page) coordinates for both nodes
            const canvasEl = mainDiagram.div ? mainDiagram.div.querySelector('canvas') : null;
            if (!canvasEl) return { error: 'Canvas element not found' };
            
            const canvasRect = canvasEl.getBoundingClientRect();
            
            const srcDocCenter = sourceNode.actualBounds.center;
            const srcViewPt = mainDiagram.transformDocToView(srcDocCenter);
            const srcPageX = canvasRect.left + srcViewPt.x;
            const srcPageY = canvasRect.top + srcViewPt.y;
            
            const tgtDocCenter = targetNode.actualBounds.center;
            const tgtViewPt = mainDiagram.transformDocToView(tgtDocCenter);
            const tgtPageX = canvasRect.left + tgtViewPt.x;
            const tgtPageY = canvasRect.top + tgtViewPt.y;
            
            console.log('Source viewport: (' + srcPageX.toFixed(1) + ', ' + srcPageY.toFixed(1) + ')');
            console.log('Target viewport: (' + tgtPageX.toFixed(1) + ', ' + tgtPageY.toFixed(1) + ')');
            
            // Count existing links for later verification
            let existingLinkCount = 0;
            mainDiagram.links.each(function() { existingLinkCount++; });
            
            // Model info for diagnostics and fallback
            const model = mainDiagram.model;
            const modelType = model.constructor.name || 'unknown';
            const fromProp = model.linkFromKeyProperty || 'from';
            const toProp = model.linkToKeyProperty || 'to';
            
            console.log('Model type:', modelType, 'fromProp:', fromProp, 'toProp:', toProp, 'existing links:', existingLinkCount);
            
            return {
                success: true,
                sourceKey: String(sourceKey),
                targetKey: String(targetKey),
                sourceX: srcPageX,
                sourceY: srcPageY,
                targetX: tgtPageX,
                targetY: tgtPageY,
                existingLinkCount: existingLinkCount,
                modelType: modelType,
                fromProp: fromProp,
                toProp: toProp
            };
        }
        """
        
        try:
            # Phase 1: Find nodes and get viewport coordinates
            find_result = page.evaluate(create_link_script, {
                'sourceText': source_id,
                'targetText': target_id,
                'sourceContext': source_context,
                'targetContext': target_context
            })
            
            if find_result.get('error'):
                logger.error(f"   Node finding error: {find_result['error']}")
                return ActionResult.failure_result(
                    message=f"Link creation failed: {find_result['error']}",
                    execution_time_ms=int((time.time() - start_time) * 1000)
                )
            
            sx = find_result['sourceX']
            sy = find_result['sourceY']
            tx = find_result['targetX']
            ty = find_result['targetY']
            source_key = find_result['sourceKey']
            target_key = find_result['targetKey']
            existing_link_count = find_result.get('existingLinkCount', 0)
            
            logger.info(f"   Source key: {source_key}, Target key: {target_key}")
            
            # ═══════════════════════════════════════════════════════════════
            # Phase 2: Native LinkingTool drag
            # 
            # CRITICAL: The SAP PaPM app tracks unsaved changes through 
            # GoJS's native LinkingTool event chain. API-based link creation
            # (model.addLinkData) bypasses this — the app's React state never
            # knows there are changes, so the Save button never gets its 
            # onClick handler. We MUST create links through the LinkingTool.
            #
            # STRATEGY: Temporarily disable the DraggingTool so the 
            # LinkingTool can activate on mouse drag. DraggingTool normally 
            # has higher priority and intercepts the drag (copying the node
            # with Ctrl or moving it without). By disabling it, the ToolManager
            # falls through to LinkingTool which activates when the mouse is 
            # over a fromLinkable port.
            # ═══════════════════════════════════════════════════════════════
            link_created_via_drag = False
            
            try:
                # Step 1: Disable DraggingTool so LinkingTool can activate
                page.evaluate("""() => {
                    const goLib = typeof go !== 'undefined' ? go : window.go;
                    if (!goLib) return;
                    const canvases = document.querySelectorAll('canvas');
                    for (const canvas of canvases) {
                        const parent = canvas.parentElement;
                        if (!parent) continue;
                        try {
                            const d = goLib.Diagram.fromDiv(parent);
                            if (d && !d.isReadOnly) {
                                d.toolManager.draggingTool.isEnabled = false;
                                console.log('[LinkingTool] Disabled DraggingTool to let LinkingTool activate');
                                return;
                            }
                        } catch(e) {}
                    }
                }""")
                
                logger.info(f"   Attempting native LinkingTool drag: ({sx:.0f},{sy:.0f}) → ({tx:.0f},{ty:.0f})...")
                
                # Step 2: Hover over source node to activate port handles
                page.mouse.move(sx, sy)
                page.wait_for_timeout(500)
                
                # Step 3: Mouse down on source node (LinkingTool will activate
                # because DraggingTool is disabled and the port is fromLinkable)
                page.mouse.down()
                page.wait_for_timeout(300)
                
                # Step 4: Smooth drag to target (GoJS needs to track each move)
                num_steps = 20
                for i in range(1, num_steps + 1):
                    ix = sx + (tx - sx) * i / num_steps
                    iy = sy + (ty - sy) * i / num_steps
                    page.mouse.move(ix, iy)
                    page.wait_for_timeout(30)
                
                # Step 5: Pause briefly at target for GoJS to recognize the drop
                page.wait_for_timeout(300)
                
                # Step 6: Release at target
                page.mouse.up()
                page.wait_for_timeout(500)
                
            except Exception as drag_err:
                logger.warning(f"   LinkingTool drag error: {drag_err}")
                try:
                    page.mouse.up()
                except Exception:
                    pass
            finally:
                # Step 7: ALWAYS re-enable DraggingTool (even on error)
                try:
                    page.evaluate("""() => {
                        const goLib = typeof go !== 'undefined' ? go : window.go;
                        if (!goLib) return;
                        const canvases = document.querySelectorAll('canvas');
                        for (const canvas of canvases) {
                            const parent = canvas.parentElement;
                            if (!parent) continue;
                            try {
                                const d = goLib.Diagram.fromDiv(parent);
                                if (d && !d.isReadOnly) {
                                    d.toolManager.draggingTool.isEnabled = true;
                                    console.log('[LinkingTool] Re-enabled DraggingTool');
                                    return;
                                }
                            } catch(e) {}
                        }
                    }""")
                except Exception:
                    pass
            
            # Step 8: Verify if LinkingTool created a new link
            new_count = page.evaluate("""() => {
                const goLib = typeof go !== 'undefined' ? go : window.go;
                if (!goLib) return 0;
                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {
                    const parent = canvas.parentElement;
                    if (!parent) continue;
                    try {
                        const d = goLib.Diagram.fromDiv(parent);
                        if (d && !d.isReadOnly && d.model && d.model.linkDataArray) {
                            return d.model.linkDataArray.length;
                        }
                    } catch(e) {}
                }
                return 0;
            }""")
            
            if new_count > existing_link_count:
                link_created_via_drag = True
                elapsed = int((time.time() - start_time) * 1000)
                logger.info(f"   Link created via native LinkingTool! ({existing_link_count} → {new_count} links, {elapsed}ms)")
                return ActionResult.success_result(
                    message=f"Created link from '{source_id}' to '{target_id}' via native LinkingTool",
                    execution_time_ms=elapsed
                )
            else:
                logger.warning(f"   Native LinkingTool drag didn't create link (count still {new_count}), falling back to API...")
            
            # ═══════════════════════════════════════════════════════════════
            # Phase 3: API fallback as last resort
            # NOTE: API-created links may not trigger the app's change 
            # tracking, which could leave the Save button non-functional.
            # This is a best-effort fallback.
            # ═══════════════════════════════════════════════════════════════
            if not link_created_via_drag:
                page.wait_for_timeout(500)
                
                logger.warning(f"   Mouse-based drag failed, falling back to API link creation...")
                return self._create_link_via_api(page, source_key, target_key,
                                                  find_result.get('fromProp', 'from'),
                                                  find_result.get('toProp', 'to'),
                                                  existing_link_count,
                                                  source_id, target_id, start_time)
            
        except Exception as e:
            logger.error(f"   Link creation exception: {e}")
            import traceback
            logger.error(f"   {traceback.format_exc()}")
            return ActionResult.failure_result(
                message=f"Link creation failed: {e}",
                execution_time_ms=int((time.time() - start_time) * 1000)
            )
    
    def _create_link_via_api(self, page: Page, source_key: str, target_key: str,
                             from_prop: str, to_prop: str, existing_link_count: int,
                             source_id: str, target_id: str, start_time: float) -> ActionResult:
        """
        Fallback: Create a link using the GoJS model API (addLinkData).
        Used when Ctrl+drag doesn't create a link.
        
        IMPORTANT: Do NOT touch UndoManager. The app initialized it as disabled
        for a reason. Enabling it resets/corrupts the app's internal change 
        tracking state, which breaks the Save button for ALL changes (including
        palette drops from earlier steps). Just use a simple transaction like
        the palette drop API fallback does.
        """
        logger.info(f"   API fallback: creating link via addLinkData ({from_prop}/{to_prop})...")
        
        api_script = """
        (params) => {
            const { sourceKey, targetKey, fromProp, toProp, previousLinkCount } = params;
            const goLib = typeof go !== 'undefined' ? go : window.go;
            if (!goLib) return { error: 'GoJS library not found' };
            
            let mainDiagram = null;
            const canvases = document.querySelectorAll('canvas');
            for (const canvas of canvases) {
                const parent = canvas.parentElement;
                if (!parent) continue;
                try {
                    const diag = goLib.Diagram.fromDiv(parent);
                    if (diag && !diag.isReadOnly) {
                        const divId = parent.id || '';
                        if (!divId.toLowerCase().includes('palette') && divId !== 'canvas_0') {
                            mainDiagram = diag;
                            break;
                        }
                        if (!mainDiagram) mainDiagram = diag;
                    }
                } catch(e) {}
            }
            if (!mainDiagram) return { error: 'No diagram found' };
            
            try {
                // First, log existing link data to understand the required structure
                const existingLink = mainDiagram.links.first();
                let sampleData = null;
                if (existingLink && existingLink.data) {
                    sampleData = {};
                    for (const key of Object.keys(existingLink.data)) {
                        const val = existingLink.data[key];
                        sampleData[key] = typeof val === 'object' ? JSON.stringify(val) : val;
                    }
                    console.log('API: Existing link data structure:', JSON.stringify(sampleData));
                }
                
                // Simple transaction — do NOT touch UndoManager
                mainDiagram.startTransaction('createLink');
                
                // Clone ALL properties from an existing link to ensure the app
                // recognizes the new link. Only override from/to keys.
                let linkData = {};
                if (existingLink && existingLink.data) {
                    for (const key of Object.keys(existingLink.data)) {
                        if (key === fromProp || key === toProp) continue;
                        if (key === '__gohashid') continue;
                        if (key === 'key' || key === '__key') continue;
                        const val = existingLink.data[key];
                        if (val !== undefined && val !== null) {
                            if (typeof val === 'object') {
                                try { linkData[key] = JSON.parse(JSON.stringify(val)); }
                                catch(e) { linkData[key] = val; }
                            } else {
                                linkData[key] = val;
                            }
                        }
                    }
                }
                linkData[fromProp] = sourceKey;
                linkData[toProp] = targetKey;
                
                console.log('API: Adding link data:', JSON.stringify(linkData));
                mainDiagram.model.addLinkData(linkData);
                mainDiagram.commitTransaction('createLink');
                
                // Verify AND find the newly created link object
                let newLinkCount = 0;
                let linkFound = false;
                let newLink = null;
                mainDiagram.links.each(function(link) {
                    newLinkCount++;
                    if (link.data) {
                        const from = String(link.data[fromProp] || '');
                        const to = String(link.data[toProp] || '');
                        if (from === sourceKey && to === targetKey) {
                            linkFound = true;
                            newLink = link;
                        }
                    }
                });
                
                // Raise DiagramEvents so the app's change tracking detects the new link
                if (newLink) {
                    try {
                        mainDiagram.raiseDiagramEvent('LinkDrawn', newLink);
                        console.log('API: Raised LinkDrawn event for new link');
                    } catch(e) {
                        console.log('API: LinkDrawn event error (non-fatal): ' + e.message);
                    }
                    
                    try {
                        mainDiagram.isModified = true;
                        mainDiagram.raiseDiagramEvent('Modified');
                        console.log('API: Raised Modified event, isModified=' + mainDiagram.isModified);
                    } catch(e) {
                        console.log('API: Modified event error (non-fatal): ' + e.message);
                    }
                    
                    try {
                        mainDiagram.select(newLink);
                        console.log('API: Selected new link');
                    } catch(e) {}
                }
                
                return { success: linkFound, linksBefore: previousLinkCount, linksAfter: newLinkCount };
            } catch(e) {
                mainDiagram.rollbackTransaction();
                return { error: e.message };
            }
        }
        """
        
        try:
            result = page.evaluate(api_script, {
                'sourceKey': source_key,
                'targetKey': target_key,
                'fromProp': from_prop,
                'toProp': to_prop,
                'previousLinkCount': existing_link_count
            })
            
            if result.get('success'):
                method = result.get('method', 'unknown')
                logger.info(f"   Link created via {method}: {source_key} → {target_key}")
                return ActionResult.success_result(
                    message=f"Created link (via {method}) from '{source_id}' to '{target_id}'",
                    execution_time_ms=int((time.time() - start_time) * 1000)
                )
            
            error = result.get('error', 'API link creation did not produce a visible link')
            logger.error(f"   API fallback failed: {error}")
            return ActionResult.failure_result(
                message=f"Link creation failed (both Ctrl+drag and API): {error}",
                execution_time_ms=int((time.time() - start_time) * 1000)
            )
            
        except Exception as e:
            logger.error(f"   API fallback exception: {e}")
            return ActionResult.failure_result(
                message=f"Link creation failed: {e}",
                execution_time_ms=int((time.time() - start_time) * 1000)
            )
    
    def _cleanup_unwanted_nodes(self, page: Page, original_node_keys: list) -> None:
        """
        Remove any nodes that were added by DraggingTool's copy operation.
        
        During Ctrl+drag, the DraggingTool may activate instead of the LinkingTool
        and copy the source node. We clean up these unwanted copied nodes.
        
        IMPORTANT: Do NOT touch UndoManager. The app has it disabled intentionally.
        Enabling it corrupts the app's change tracking state and breaks Save.
        Simple transactions work fine without UndoManager.
        
        Args:
            page: Playwright page
            original_node_keys: List of node key strings captured before the drag
        """
        if not original_node_keys:
            return
            
        try:
            cleanup_result = page.evaluate("""(originalKeys) => {
                const goLib = typeof go !== 'undefined' ? go : window.go;
                if (!goLib) return { removed: 0 };
                const canvases = document.querySelectorAll('canvas');
                for (const canvas of canvases) {
                    const parent = canvas.parentElement;
                    if (!parent) continue;
                    try {
                        const d = goLib.Diagram.fromDiv(parent);
                        if (d && !d.isReadOnly && d.model && d.model.nodeDataArray) {
                            const originalKeySet = new Set(originalKeys);
                            const toRemove = d.model.nodeDataArray.filter(
                                n => !originalKeySet.has(String(n.key || ''))
                            );
                            if (toRemove.length > 0) {
                                // Simple transaction — do NOT touch UndoManager
                                d.startTransaction('cleanupCopiedNodes');
                                const removedNames = [];
                                for (const nodeData of toRemove) {
                                    removedNames.push(nodeData.text || String(nodeData.key));
                                    console.log('[Link Creation] Removing unwanted copied node: ' + 
                                        (nodeData.text || nodeData.key));
                                    d.model.removeNodeData(nodeData);
                                }
                                d.commitTransaction('cleanupCopiedNodes');
                                
                                console.log('[Link Creation] Cleanup done, isModified=' + d.isModified);
                                return { removed: toRemove.length, names: removedNames };
                            }
                            return { removed: 0 };
                        }
                    } catch(e) {
                        return { error: e.message };
                    }
                }
                return { removed: 0 };
            }""", original_node_keys)
            
            removed_count = cleanup_result.get('removed', 0)
            if removed_count > 0:
                names = cleanup_result.get('names', [])
                logger.info(f"   Cleaned up {removed_count} unwanted node(s): {names}")
            if cleanup_result.get('error'):
                logger.warning(f"   Node cleanup error: {cleanup_result['error']}")
        except Exception as e:
            logger.warning(f"   Node cleanup exception: {e}")
    
    def _extract_link_contexts(self, kwargs: dict, description: str, source_id: str, target_id: str) -> Tuple[str, str]:
        """
        Extract parent context for source and target nodes in link creation.
        
        Tries multiple sources in order of reliability:
        1. source_type/target_type kwargs (if they contain meaningful group names)
        2. source_node/target_node kwargs
        3. Parsing the description for "inside 'X'" patterns
        """
        generic_values = {'palette', 'canvas', 'node', ''}
        
        # Try source_type / target_type first
        source_ctx = kwargs.get('source_type', '')
        target_ctx = kwargs.get('target_type', '')
        
        if source_ctx.lower() in generic_values:
            source_ctx = ''
        if target_ctx.lower() in generic_values:
            target_ctx = ''
        
        # Try source_node / target_node
        if not source_ctx:
            sn = kwargs.get('source_node', '')
            if sn and sn.lower() not in generic_values:
                source_ctx = sn
        if not target_ctx:
            tn = kwargs.get('target_node', '')
            if tn and tn.lower() not in generic_values:
                target_ctx = tn
        
        # Parse description for "inside 'X'" patterns
        # E.g. "Drag an arrow from 'Product Code' inside 'Product Material 1' to 'Product Code' inside 'Product' node"
        if description and (not source_ctx or not target_ctx):
            import re
            desc = description
            
            # Split at " to " to separate source and target parts
            # Find the "to" that separates source from target (after the source identifier)
            to_pattern = re.search(
                r"['\"]?" + re.escape(source_id) + r"['\"]?"
                r"(?:\s+(?:inside|in|within)\s+['\"]?[^'\"]+['\"]?)?"
                r"\s+to\s+",
                desc, re.IGNORECASE
            )
            
            if to_pattern:
                source_part = desc[:to_pattern.end()]
                target_part = desc[to_pattern.end():]
            else:
                # Simple split on " to "
                parts = re.split(r'\s+to\s+', desc, maxsplit=1)
                source_part = parts[0] if len(parts) > 0 else desc
                target_part = parts[1] if len(parts) > 1 else ''
            
            # Extract "inside 'X'" from source part
            if not source_ctx:
                m = re.search(r"(?:inside|in|within)\s+['\"]?([^'\"]+?)['\"]?\s*(?:to\s|$)", source_part, re.IGNORECASE)
                if not m:
                    m = re.search(r"(?:inside|in|within)\s+['\"]([^'\"]+)['\"]", source_part, re.IGNORECASE)
                if m:
                    source_ctx = m.group(1).strip()
            
            # Extract "inside 'X'" from target part
            if not target_ctx:
                m = re.search(r"(?:inside|in|within)\s+['\"]?([^'\"]+?)['\"]?\s*(?:node|group|$)", target_part, re.IGNORECASE)
                if not m:
                    m = re.search(r"(?:inside|in|within)\s+['\"]([^'\"]+)['\"]", target_part, re.IGNORECASE)
                if m:
                    target_ctx = m.group(1).strip()
        
        logger.debug(f"   Extracted link contexts: source='{source_ctx}', target='{target_ctx}'")
        return source_ctx, target_ctx
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        description = kwargs.get('description', '')
        source_keys = ['source_identifier', 'source', 'from', 'from_element', 'drag_element', 'node_identifier']
        target_keys = ['target_identifier', 'target', 'to', 'to_element', 'drop_element', 'drop_target']
        
        has_source = any(k in kwargs and kwargs[k] for k in source_keys)
        has_target = any(k in kwargs and kwargs[k] for k in target_keys)
        
        if not has_source or not has_target:
            extracted_source, extracted_target = self._extract_source_and_target_from_description(description)
            if not has_source and extracted_source:
                kwargs['source_identifier'] = extracted_source
            if not has_target and extracted_target:
                kwargs['target_identifier'] = extracted_target
        
        self.validate_parameters(**kwargs)
        
        source_id = self._get_source_identifier(**kwargs)
        target_id = self._get_target_identifier(**kwargs)
        
        # Link/Arrow creation: detect and route to link creation logic
        # When description says "Drag an arrow from X to Y", create a GoJS Link.
        # Uses context-aware node finding + Ctrl+drag via native LinkingTool.
        if self._is_link_creation(description):
            source_ctx, target_ctx = self._extract_link_contexts(kwargs, description, source_id, target_id)
            return self._create_link(page, source_id, target_id, source_ctx, target_ctx, description)
        
        # Detect source_type and target_type from description
        source_type = kwargs.get('source_type', 'palette')
        target_type = kwargs.get('target_type', 'canvas')
        
        if description:
            import re
            desc_lower = description.lower()
            
            # --- Source type detection ---
            if 'from canvas' in desc_lower or re.search(rf"['\"]?{re.escape(source_id)}['\"]?\s+(?:in|from)\s+canvas", description, re.IGNORECASE):
                source_type = 'canvas'
            elif 'from palette' in desc_lower or re.search(rf"['\"]?{re.escape(source_id)}['\"]?\s+(?:in|from)\s+palette", description, re.IGNORECASE):
                source_type = 'palette'
            
            # --- Target type detection ---
            # FIX: Be careful with "in palette" / "in canvas" - these often describe
            # WHERE the source is, not the target. E.g., "Drag 'From' in palette and drop
            # it inside 'Join Rules' in the expanded window" - "in palette" refers to source.
            # Only set target based on text AFTER the target identifier or after "drop/to/into".
            
            # Split description at keywords that separate source from target
            drop_split_patterns = [
                r'\b(?:drop\s+(?:it\s+)?(?:in(?:side|to)?|on(?:to)?)\s+)',
                r'\b(?:to|into|inside)\s+',
            ]
            
            target_part = desc_lower  # Default: check entire description
            for pattern in drop_split_patterns:
                split_match = re.search(pattern, desc_lower)
                if split_match:
                    target_part = desc_lower[split_match.start():]
                    break
            
            # Check for canvas/palette ONLY in the target part of the description
            if 'in canvas' in target_part or 'to canvas' in target_part or 'on canvas' in target_part:
                target_type = 'canvas'
            elif 'in palette' in target_part or 'to palette' in target_part:
                target_type = 'palette'
            # else: keep default 'canvas' (most common case - dropping onto canvas)
        
        start_time = time.time()
        
        logger.info(f"GoJS Drag: '{source_id}' ({source_type}) → '{target_id}' ({target_type})")
        
        # Parse position modifiers
        desc_lower = description.lower() if description else ''
        position_offset = {'x': 0, 'y': 0}
        
        # CRITICAL: Detect if "below/under" means drop OUTSIDE (as sibling) vs INSIDE (as child)
        # "drop below X" = drop as sibling BELOW the group (not inside)
        # "drop in X" or "drop into X" = drop INSIDE the group (as child)
        drop_as_sibling = False
        if 'below' in desc_lower or 'under' in desc_lower:
            # Check what comes AFTER "below" - if it says "in X" after target, it's inside
            # If "below X in canvas" (target then location), it's sibling
            # Pattern: "drop it below 'X' in canvas" -> sibling (below X, located in canvas)
            # Pattern: "drop in 'X' below existing" -> inside (in X, below existing children)
            after_below = desc_lower.split('below')[-1] if 'below' in desc_lower else ''
            # If the pattern is "below 'target' in canvas" - it's sibling (drop below target)
            # If the pattern is "in 'target'" without "below 'target'" - it's inside
            drop_as_sibling = True  # Default for "below" is sibling
            position_offset['y'] = 80  # Drop below the entire node
            logger.info(f"   Detected 'below' instruction - will drop as SIBLING below target (not inside)")
        elif 'above' in desc_lower:
            position_offset['y'] = -50
        elif 'next to' in desc_lower or 'beside' in desc_lower:
            position_offset['x'] = 50
        
        source_from_expanded = any(kw in desc_lower for kw in ['from expanded', 'from the expanded', 'inside expanded'])
        
        try:
            # Find source coordinates
            # FIX: Use exact_match_only=True for source to prevent "Model Table" from matching "Model Table HANA"
            logger.info(f"   Finding source '{source_id}' in {source_type} (exact match only)...")
            source_coords = self._find_element_coordinates(page, source_id, source_type, from_expanded=source_from_expanded, exact_match_only=True)
            
            if not source_coords:
                # FIX: If exact match failed, try with partial match as fallback but log a warning
                logger.warning(f"   Exact match not found for '{source_id}', trying partial match as fallback...")
                source_coords = self._find_element_coordinates(page, source_id, source_type, from_expanded=source_from_expanded, exact_match_only=False)
                
                if source_coords:
                    logger.warning(f"   Using PARTIAL match for source '{source_id}' - node_key: {source_coords.get('node_key')}")
                else:
                    return ActionResult.failure_result(
                        message=f"Could not find source element '{source_id}' in {source_type}",
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )
            else:
                match_count = source_coords.get('match_count', 1)
                matched_text = source_coords.get('node_text', source_id)
                if match_count > 1:
                    logger.info(f"   Found exact match for source '{source_id}' - node_key: {source_coords.get('node_key')}, text: '{matched_text}' (out of {match_count} candidates)")
                else:
                    logger.info(f"   Found exact match for source '{source_id}' - node_key: {source_coords.get('node_key')}, text: '{matched_text}'")
            
            # Find target coordinates
            # FIX: For drop targets, ALWAYS try canvas first then palette
            # This fixes the issue where target_type='palette' was incorrectly passed
            # but the actual target node is on the canvas (which is the normal case)
            # Dropping INTO a palette item doesn't make sense - you drop onto the canvas
            
            # If drop_as_sibling, don't use for_drop=True (we want node bounds, not inside-group position)
            use_for_drop = not drop_as_sibling
            logger.info(f"   Finding target '{target_id}' - trying canvas first (drop_as_sibling={drop_as_sibling})...")
            
            # First try canvas (where actual nodes live)
            target_coords = self._find_element_coordinates(page, target_id, 'canvas', for_drop=use_for_drop)
            
            # If not found in canvas, try the specified target_type (might be palette-to-palette for some apps)
            if not target_coords and target_type == 'palette':
                logger.info(f"   Not found in canvas, trying palette...")
                target_coords = self._find_element_coordinates(page, target_id, target_type, for_drop=use_for_drop)
            
            if not target_coords:
                return ActionResult.failure_result(
                    message=f"Could not find target element '{target_id}' in {target_type}",
                    execution_time_ms=int((time.time() - start_time) * 1000)
                )
            
            # Log if drop position was adjusted for a group
            if target_coords.get('drop_adjusted'):
                child_count = target_coords.get('child_count', 0)
                if child_count > 0:
                    logger.info(f"    Target is a group with {child_count} children - dropping below last child (y+50, bounds-checked)")
                else:
                    logger.info(f"    Target is an empty group - dropping at center")
            
            # Apply position offset (only if not already adjusted for group drop)
            if not target_coords.get('drop_adjusted'):
                target_coords['x'] += position_offset['x']
                target_coords['y'] += position_offset['y']
            elif position_offset['y'] != 0 or position_offset['x'] != 0:
                # If user explicitly requested offset, add it to the adjusted position too
                target_coords['x'] += position_offset['x']
                target_coords['y'] += position_offset['y']
            
            # Perform drag operation
            logger.info(f"   Dragging from ({source_coords['x']:.0f}, {source_coords['y']:.0f}) to ({target_coords['x']:.0f}, {target_coords['y']:.0f})")
            
            # Get child count BEFORE drag for verification (only if dropping INSIDE a group)
            target_node_key = target_coords.get('node_key')
            children_before = 0
            skip_children_verification = drop_as_sibling  # Don't verify children if dropping as sibling
            
            if target_node_key and not skip_children_verification:
                try:
                    count_result = page.evaluate("""
                    (nodeKey) => {
                        const goLib = typeof go !== 'undefined' ? go : window.go;
                        if (!goLib) return { count: -1 };
                        
                        const canvases = document.querySelectorAll('canvas');
                        for (const canvas of canvases) {
                            const parentDiv = canvas.parentElement;
                            if (!parentDiv) continue;
                            try {
                                const diagram = goLib.Diagram.fromDiv(parentDiv);
                                if (!diagram) continue;
                                const node = diagram.findNodeForKey(nodeKey);
                                if (node && node instanceof goLib.Group) {
                                    return { count: node.memberParts.count };
                                }
                            } catch(e) {}
                        }
                        return { count: -1 };
                    }
                    """, target_node_key)
                    children_before = count_result.get('count', -1)
                except Exception:
                    pass
            
            # PALETTE SOURCE PREPARATION: Before mouse drag, ensure the palette node
            # is scrolled into view, selected, and coordinates are fresh.
            # This fixes failures where the palette viewport shifted between the
            # scroll/click steps and this drag step (e.g., 'From' at y=205 was
            # no longer visually at that position after an intervening click step).
            if source_type == 'palette' and source_coords.get('node_key'):
                source_node_key_for_scroll = source_coords['node_key']
                try:
                    # Step 1: Scroll palette to ensure source node is in viewport
                    scroll_result = page.evaluate("""
                    (params) => {
                        const nodeKey = params.nodeKey;
                        const goLib = typeof go !== 'undefined' ? go : window.go;
                        if (!goLib) return { scrolled: false, reason: 'no_gojs' };
                        
                        // Find all diagrams and identify the palette
                        let paletteDiagram = null;
                        const canvases = document.querySelectorAll('canvas');
                        for (const canvas of canvases) {
                            const parent = canvas.parentElement;
                            if (!parent) continue;
                            try {
                                const diag = goLib.Diagram.fromDiv(parent);
                                if (!diag) continue;
                                const rect = parent.getBoundingClientRect();
                                const name = (parent.id || '').toLowerCase();
                                const isPalette = name.includes('palette') || (rect.width < 400 && rect.left < 400);
                                if (isPalette) { paletteDiagram = diag; break; }
                            } catch(e) {}
                        }
                        
                        if (!paletteDiagram) return { scrolled: false, reason: 'no_palette' };
                        
                        // Find the node and scroll to it
                        const node = paletteDiagram.findNodeForKey(nodeKey);
                        if (!node) {
                            // Try searching by iterating all nodes
                            let found = null;
                            paletteDiagram.nodes.each(n => {
                                if (!found && n.data && n.data.key === nodeKey) found = n;
                            });
                            if (!found) return { scrolled: false, reason: 'node_not_found' };
                            paletteDiagram.scrollToRect(found.actualBounds);
                            // Also select the node to ensure GoJS tracks it
                            paletteDiagram.select(found);
                            return { scrolled: true, selected: true };
                        }
                        
                        paletteDiagram.scrollToRect(node.actualBounds);
                        paletteDiagram.select(node);
                        return { scrolled: true, selected: true };
                    }
                    """, {"nodeKey": source_node_key_for_scroll})
                    
                    if scroll_result.get('scrolled'):
                        logger.info(f"   Pre-drag: Scrolled palette to source node and selected it")
                        page.wait_for_timeout(300)  # Wait for scroll animation
                        
                        # Step 2: Re-find source coordinates after scroll (they may have shifted)
                        new_source_coords = self._find_element_coordinates(
                            page, source_id, source_type, 
                            from_expanded=source_from_expanded, exact_match_only=True
                        )
                        if new_source_coords:
                            old_sx, old_sy = source_coords['x'], source_coords['y']
                            new_sx, new_sy = new_source_coords['x'], new_source_coords['y']
                            coord_shift = abs(new_sx - old_sx) + abs(new_sy - old_sy)
                            if coord_shift > 5:
                                logger.info(f"   Pre-drag: Source coordinates refreshed after scroll: ({old_sx:.0f},{old_sy:.0f}) → ({new_sx:.0f},{new_sy:.0f})")
                                source_coords = new_source_coords
                            else:
                                logger.debug(f"   Pre-drag: Source coordinates stable ({new_sx:.0f},{new_sy:.0f})")
                        else:
                            logger.warning(f"   Pre-drag: Could not re-find source after scroll, using original coordinates")
                    else:
                        logger.debug(f"   Pre-drag: Palette scroll skipped: {scroll_result.get('reason', 'unknown')}")
                except Exception as prep_err:
                    logger.warning(f"   Pre-drag palette preparation error: {prep_err}")
            
            # Multi-phase drag with deliberate pauses for GoJS cross-diagram processing
            # GoJS palette-to-canvas drag requires time at each phase:
            #   1. Hover on source → GoJS detects node under cursor
            #   2. Mouse down → GoJS DraggingTool starts
            #   3. Small initial movement → triggers drag threshold detection
            #   4. Cross boundary → GoJS detects palette→canvas diagram transition
            #   5. Hover at target → GoJS prepares drop zone
            #   6. Mouse up → GoJS completes the drop
            
            page.mouse.move(source_coords['x'], source_coords['y'])
            page.wait_for_timeout(200)  # Phase 1: hover on source
            
            page.mouse.down()
            page.wait_for_timeout(300)  # Phase 2: let GoJS DraggingTool start
            
            # Phase 3: small initial movement to trigger drag detection threshold
            small_dx = 5 if target_coords['x'] > source_coords['x'] else -5
            page.mouse.move(source_coords['x'] + small_dx, source_coords['y'] + 5, steps=3)
            page.wait_for_timeout(200)
            
            # Phase 4: move through the palette-canvas boundary
            mid_x = (source_coords['x'] + target_coords['x']) / 2
            mid_y = (source_coords['y'] + target_coords['y']) / 2
            page.mouse.move(mid_x, mid_y, steps=15)
            page.wait_for_timeout(300)  # Critical: let GoJS detect diagram transition
            
            # Phase 5: move to final target position
            page.mouse.move(target_coords['x'], target_coords['y'], steps=20)
            page.wait_for_timeout(500)  # Let GoJS prepare for drop
            
            # Phase 6: release mouse
            page.mouse.up()
            
            # Wait for GoJS to process the drop
            page.wait_for_timeout(1000)
            
            # CRITICAL FIX: Verify that the drag actually resulted in a new node being added
            # Check if target group now has more children than before
            # Skip this verification if dropping as sibling (not inside the group)
            drag_verified = False
            verification_details = {}
            
            if skip_children_verification:
                # For "below/under" instructions, we're dropping as sibling - skip children verification
                logger.info(f"   Drop as sibling - skipping children count verification")
                drag_verified = True
                verification_details = {"skipped": True, "reason": "drop_as_sibling"}
            elif target_node_key and children_before >= 0:
                try:
                    verify_result = page.evaluate("""
                    (params) => {
                        const nodeKey = params.nodeKey;
                        const childrenBefore = params.childrenBefore;
                        const sourceText = params.sourceText;
                        
                        const goLib = typeof go !== 'undefined' ? go : window.go;
                        if (!goLib) return { verified: false, reason: 'gojs_not_found' };
                        
                        const canvases = document.querySelectorAll('canvas');
                        for (const canvas of canvases) {
                            const parentDiv = canvas.parentElement;
                            if (!parentDiv) continue;
                            try {
                                const diagram = goLib.Diagram.fromDiv(parentDiv);
                                if (!diagram) continue;
                                const node = diagram.findNodeForKey(nodeKey);
                                if (node && node instanceof goLib.Group) {
                                    const childrenAfter = node.memberParts.count;
                                    
                                    // Check if a new child was added
                                    if (childrenAfter > childrenBefore) {
                                        // Try to find the newly added child
                                        let newChildText = null;
                                        node.memberParts.each(part => {
                                            if (part.data && part.data.text && part.data.text.includes(sourceText)) {
                                                newChildText = part.data.text;
                                            }
                                        });
                                        
                                        return { 
                                            verified: true,
                                            childrenBefore: childrenBefore,
                                            childrenAfter: childrenAfter,
                                            newChildText: newChildText
                                        };
                                    } else {
                                        return { 
                                            verified: false,
                                            reason: 'no_new_child_added',
                                            childrenBefore: childrenBefore,
                                            childrenAfter: childrenAfter
                                        };
                                    }
                                }
                            } catch(e) {}
                        }
                        return { verified: false, reason: 'target_group_not_found' };
                    }
                    """, {"nodeKey": target_node_key, "childrenBefore": children_before, "sourceText": source_id})
                    
                    verification_details = verify_result
                    drag_verified = verify_result.get('verified', False)
                    
                    if drag_verified:
                        logger.info(f"   DRAG VERIFICATION: New child added ({verification_details.get('childrenBefore')} → {verification_details.get('childrenAfter')} children)")
                        if verification_details.get('newChildText'):
                            logger.info(f"   New child: {verification_details.get('newChildText')}")
                    else:
                        logger.warning(f"   DRAG VERIFICATION FAILED: {verification_details.get('reason')}")
                        logger.warning(f"   Before: {verification_details.get('childrenBefore')} children, After: {verification_details.get('childrenAfter')} children")
                except Exception as verify_err:
                    logger.warning(f"   Drag verification error: {verify_err}")
            
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            # If verification was possible and failed, try retries with different strategies
            if target_node_key and children_before >= 0 and not drag_verified and not skip_children_verification:
                logger.warning(f"   First drag attempt failed - retrying with improved timing...")
                
                # --- RETRY 1: Same coordinates with multi-phase drag ---
                try:
                    page.wait_for_timeout(500)
                    
                    # Re-do the drag with multi-phase approach
                    page.mouse.move(source_coords['x'], source_coords['y'])
                    page.wait_for_timeout(200)
                    page.mouse.down()
                    page.wait_for_timeout(300)
                    
                    # Small initial movement
                    small_dx = 5 if target_coords['x'] > source_coords['x'] else -5
                    page.mouse.move(source_coords['x'] + small_dx, source_coords['y'] + 5, steps=3)
                    page.wait_for_timeout(200)
                    
                    # Cross boundary
                    mid_x = (source_coords['x'] + target_coords['x']) / 2
                    mid_y = (source_coords['y'] + target_coords['y']) / 2
                    page.mouse.move(mid_x, mid_y, steps=20)
                    page.wait_for_timeout(400)
                    
                    # To target
                    page.mouse.move(target_coords['x'], target_coords['y'], steps=30)
                    page.wait_for_timeout(500)
                    page.mouse.up()
                    page.wait_for_timeout(1200)
                    
                    # Re-verify
                    verify_result2 = page.evaluate("""
                    (params) => {
                        const nodeKey = params.nodeKey;
                        const childrenBefore = params.childrenBefore;
                        
                        const goLib = typeof go !== 'undefined' ? go : window.go;
                        if (!goLib) return { verified: false, reason: 'gojs_not_found' };
                        
                        const canvases = document.querySelectorAll('canvas');
                        for (const canvas of canvases) {
                            const parentDiv = canvas.parentElement;
                            if (!parentDiv) continue;
                            try {
                                const diagram = goLib.Diagram.fromDiv(parentDiv);
                                if (!diagram) continue;
                                const node = diagram.findNodeForKey(nodeKey);
                                if (node && node instanceof goLib.Group) {
                                    const childrenAfter = node.memberParts.count;
                                    if (childrenAfter > childrenBefore) {
                                        return { 
                                            verified: true,
                                            childrenBefore: childrenBefore,
                                            childrenAfter: childrenAfter
                                        };
                                    }
                                }
                            } catch(e) {}
                        }
                        return { verified: false };
                    }
                    """, {"nodeKey": target_node_key, "childrenBefore": children_before})
                    
                    if verify_result2.get('verified'):
                        logger.info(f"   RETRY 1 SUCCESSFUL: New child added ({verify_result2.get('childrenBefore')} → {verify_result2.get('childrenAfter')} children)")
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Dragged '{source_id}' from {source_type} to '{target_id}' in {target_type} (retry succeeded)",
                            data={
                                "source": {"identifier": source_id, "type": source_type, "coords": source_coords},
                                "target": {"identifier": target_id, "type": target_type, "coords": target_coords},
                                "verified": True,
                                "retry": True
                            },
                            execution_time_ms=execution_time_ms
                        )
                    else:
                        logger.warning(f"   Retry 1 also failed")
                except Exception as retry_err:
                    logger.warning(f"   Retry 1 drag error: {retry_err}")
                
                # --- RETRY 2: Try dropping at group CENTER instead of below-last-child ---
                logger.warning(f"   Retry 2 - trying drop at target group center...")
                try:
                    # Get the group center coordinates (not the adjusted below-children position)
                    center_coords = self._find_element_coordinates(page, target_id, 'canvas', for_drop=False)
                    if center_coords and (center_coords['x'] != target_coords['x'] or center_coords['y'] != target_coords['y']):
                        logger.info(f"   Using group center ({center_coords['x']:.0f}, {center_coords['y']:.0f}) instead of adjusted ({target_coords['x']:.0f}, {target_coords['y']:.0f})")
                        
                        page.wait_for_timeout(500)
                        page.mouse.move(source_coords['x'], source_coords['y'])
                        page.wait_for_timeout(200)
                        page.mouse.down()
                        page.wait_for_timeout(300)
                        
                        # Small initial movement
                        small_dx2 = 5 if center_coords['x'] > source_coords['x'] else -5
                        page.mouse.move(source_coords['x'] + small_dx2, source_coords['y'] + 5, steps=3)
                        page.wait_for_timeout(200)
                        
                        # Cross boundary
                        mid_x2 = (source_coords['x'] + center_coords['x']) / 2
                        mid_y2 = (source_coords['y'] + center_coords['y']) / 2
                        page.mouse.move(mid_x2, mid_y2, steps=15)
                        page.wait_for_timeout(400)
                        
                        # To center of target
                        page.mouse.move(center_coords['x'], center_coords['y'], steps=20)
                        page.wait_for_timeout(500)
                        page.mouse.up()
                        page.wait_for_timeout(1200)
                        
                        # Verify
                        verify_result3 = page.evaluate("""
                        (params) => {
                            const nodeKey = params.nodeKey;
                            const childrenBefore = params.childrenBefore;
                            
                            const goLib = typeof go !== 'undefined' ? go : window.go;
                            if (!goLib) return { verified: false };
                            
                            const canvases = document.querySelectorAll('canvas');
                            for (const canvas of canvases) {
                                const parentDiv = canvas.parentElement;
                                if (!parentDiv) continue;
                                try {
                                    const diagram = goLib.Diagram.fromDiv(parentDiv);
                                    if (!diagram) continue;
                                    const node = diagram.findNodeForKey(nodeKey);
                                    if (node && node instanceof goLib.Group) {
                                        const childrenAfter = node.memberParts.count;
                                        if (childrenAfter > childrenBefore) {
                                            return { verified: true, childrenBefore, childrenAfter };
                                        }
                                    }
                                } catch(e) {}
                            }
                            return { verified: false };
                        }
                        """, {"nodeKey": target_node_key, "childrenBefore": children_before})
                        
                        if verify_result3.get('verified'):
                            logger.info(f"   RETRY 2 SUCCESSFUL (center drop): {verify_result3.get('childrenBefore')} → {verify_result3.get('childrenAfter')} children")
                            execution_time_ms = int((time.time() - start_time) * 1000)
                            return ActionResult.success_result(
                                message=f"Dragged '{source_id}' from {source_type} to '{target_id}' in {target_type} (center drop succeeded)",
                                data={
                                    "source": {"identifier": source_id, "type": source_type, "coords": source_coords},
                                    "target": {"identifier": target_id, "type": target_type, "coords": center_coords},
                                    "verified": True,
                                    "retry": True,
                                    "retry_strategy": "center_drop"
                                },
                                execution_time_ms=execution_time_ms
                            )
                        else:
                            logger.warning(f"   Retry 2 (center drop) also failed")
                    else:
                        logger.info(f"   Retry 2 skipped - center coords same as adjusted coords")
                except Exception as retry2_err:
                    logger.warning(f"   Retry 2 error: {retry2_err}")
                
                # --- RETRY 3: GoJS API-based fallback ---
                source_node_key = source_coords.get('node_key')
                if source_node_key and target_node_key:
                    logger.warning(f"   Retry 3 - attempting GoJS API-based drop...")
                    api_success = self._try_api_based_drop(page, source_node_key, target_node_key, source_id, children_before)
                    if api_success:
                        execution_time_ms = int((time.time() - start_time) * 1000)
                        return ActionResult.success_result(
                            message=f"Dragged '{source_id}' from {source_type} to '{target_id}' in {target_type} (API fallback)",
                            data={
                                "source": {"identifier": source_id, "type": source_type, "coords": source_coords},
                                "target": {"identifier": target_id, "type": target_type, "coords": target_coords},
                                "verified": True,
                                "retry": True,
                                "retry_strategy": "api_fallback"
                            },
                            execution_time_ms=execution_time_ms
                        )
                
                # ALL ATTEMPTS FAILED - Return FAILURE (not "inconclusive success")
                logger.error(f"Drag and drop FAILED after 3 retry strategies - element was NOT dropped into target")
                logger.error(f"   Children count remained at {children_before} (no new child added)")
                execution_time_ms = int((time.time() - start_time) * 1000)
                return ActionResult.failure_result(
                    message=f"Drag verification failed: '{source_id}' was not successfully dropped into '{target_id}'. Children count unchanged at {children_before}.",
                    execution_time_ms=execution_time_ms
                )
            
            logger.info(f"Drag and drop completed ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Dragged '{source_id}' from {source_type} to '{target_id}' in {target_type}",
                data={
                    "source": {"identifier": source_id, "type": source_type, "coords": source_coords},
                    "target": {"identifier": target_id, "type": target_type, "coords": target_coords},
                    "verified": drag_verified,
                    "verification": verification_details if verification_details else None
                },
                execution_time_ms=execution_time_ms
            )
            
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Drag and drop failed: {e}")
            return ActionResult.failure_result(
                message=f"Failed to drag and drop: {str(e)}",
                execution_time_ms=execution_time_ms
            )
