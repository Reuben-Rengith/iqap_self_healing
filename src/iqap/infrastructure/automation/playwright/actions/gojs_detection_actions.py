"""
GoJS and Canvas Library Detection Actions

Actions for detecting GoJS diagrams and other canvas/diagram libraries on a page.
Use these to understand what's available before interacting with canvas elements.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class GoJSDetectAction(IBrowserAction):
    """
    Detect GoJS diagrams on the page and return information about them.
    
    This action scans the page for GoJS diagrams and returns:
    - Number of diagrams found
    - Diagram div IDs
    - Node count in each diagram
    - Available node keys/text
    
    Use this to understand what's available before interacting.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass  # No required parameters
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        start_time = time.time()
        
        # JavaScript to detect GoJS diagrams
        detect_script = """
        () => {
            const result = {
                gojs_found: false,
                diagrams: [],
                error: null
            };
            
            try {
                // Check if GoJS library is loaded
                if (typeof go === 'undefined') {
                    result.error = 'GoJS library (go) not found on page';
                    return result;
                }
                
                result.gojs_found = true;
                
                // Find all diagrams
                // Method 1: Check go.Diagram.fromDiv for known div patterns
                const canvases = document.querySelectorAll('canvas');
                const diagramDivs = new Set();
                
                canvases.forEach(canvas => {
                    const parent = canvas.parentElement;
                    if (parent && parent.id) {
                        diagramDivs.add(parent.id);
                    }
                });
                
                // Method 2: Try common diagram variable names
                const commonNames = ['myDiagram', 'diagram', 'myPalette', 'palette', 
                                    'mainDiagram', 'diagramModel'];
                
                commonNames.forEach(name => {
                    try {
                        const d = eval(name);
                        if (d && d instanceof go.Diagram) {
                            const divId = d.div ? d.div.id : 'unknown';
                            
                            // Get nodes info
                            const nodes = [];
                            d.nodes.each(node => {
                                const data = node.data || {};
                                nodes.push({
                                    key: data.key || data.text || 'unknown',
                                    text: data.text || data.name || data.key || '',
                                    category: data.category || 'default',
                                    location: node.location ? 
                                        {x: Math.round(node.location.x), y: Math.round(node.location.y)} : null
                                });
                            });
                            
                            result.diagrams.push({
                                variable_name: name,
                                div_id: divId,
                                node_count: nodes.length,
                                nodes: nodes.slice(0, 50)  // Limit to first 50
                            });
                        }
                    } catch(e) {
                        // Variable doesn't exist or isn't a diagram
                    }
                });
                
                // Method 3: Search window object for Diagram instances
                for (const key in window) {
                    try {
                        const val = window[key];
                        if (val && val instanceof go.Diagram && 
                            !result.diagrams.find(d => d.variable_name === key)) {
                            const divId = val.div ? val.div.id : 'unknown';
                            
                            const nodes = [];
                            val.nodes.each(node => {
                                const data = node.data || {};
                                nodes.push({
                                    key: data.key || data.text || 'unknown',
                                    text: data.text || data.name || data.key || '',
                                    category: data.category || 'default'
                                });
                            });
                            
                            result.diagrams.push({
                                variable_name: key,
                                div_id: divId,
                                node_count: nodes.length,
                                nodes: nodes.slice(0, 50)
                            });
                        }
                    } catch(e) {
                        // Skip inaccessible properties
                    }
                }
                
            } catch(e) {
                result.error = e.toString();
            }
            
            return result;
        }
        """
        
        try:
            logger.info("Detecting GoJS diagrams on page...")
            result = page.evaluate(detect_script)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            if result.get('error'):
                logger.warning(f"GoJS detection warning: {result['error']}")
            
            if result.get('gojs_found'):
                diagram_count = len(result.get('diagrams', []))
                logger.info(f"Found GoJS with {diagram_count} diagram(s)")
                
                for diag in result.get('diagrams', []):
                    logger.info(f"   {diag['variable_name']}: {diag['node_count']} nodes")
                    for node in diag.get('nodes', [])[:5]:
                        logger.debug(f"      - {node['key']}: {node['text']}")
            else:
                logger.info("GoJS not found on this page")
            
            return ActionResult.success_result(
                message=f"GoJS detection complete: {'Found' if result.get('gojs_found') else 'Not found'}",
                data=result,
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to detect GoJS: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class CanvasLibraryDetectAction(IBrowserAction):
    """
    Detect what canvas/diagram library is being used on the page.
    
    Checks for common libraries:
    - GoJS
    - Fabric.js
    - Konva.js
    - Paper.js
    - D3.js
    - Chart.js
    - Three.js
    - PixiJS
    
    Returns information about detected libraries and their usage.
    """
    
    def validate_parameters(self, **kwargs: Any) -> None:
        pass
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        start_time = time.time()
        
        detect_script = """
        () => {
            const libraries = {
                gojs: {
                    found: typeof go !== 'undefined',
                    version: typeof go !== 'undefined' ? go.version : null
                },
                fabricjs: {
                    found: typeof fabric !== 'undefined',
                    version: typeof fabric !== 'undefined' ? fabric.version : null
                },
                konva: {
                    found: typeof Konva !== 'undefined',
                    version: typeof Konva !== 'undefined' ? Konva.version : null
                },
                paperjs: {
                    found: typeof paper !== 'undefined',
                    version: typeof paper !== 'undefined' ? paper.version : null
                },
                d3: {
                    found: typeof d3 !== 'undefined',
                    version: typeof d3 !== 'undefined' ? d3.version : null
                },
                chartjs: {
                    found: typeof Chart !== 'undefined',
                    version: typeof Chart !== 'undefined' ? Chart.version : null
                },
                threejs: {
                    found: typeof THREE !== 'undefined',
                    version: typeof THREE !== 'undefined' ? THREE.REVISION : null
                },
                pixijs: {
                    found: typeof PIXI !== 'undefined',
                    version: typeof PIXI !== 'undefined' ? PIXI.VERSION : null
                }
            };
            
            const canvasCount = document.querySelectorAll('canvas').length;
            const svgCount = document.querySelectorAll('svg').length;
            
            const detected = Object.entries(libraries)
                .filter(([name, info]) => info.found)
                .map(([name, info]) => ({name, version: info.version}));
            
            return {
                canvas_elements: canvasCount,
                svg_elements: svgCount,
                libraries_detected: detected,
                all_libraries: libraries
            };
        }
        """
        
        try:
            logger.info("Detecting canvas/diagram libraries...")
            result = page.evaluate(detect_script)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            detected = result.get('libraries_detected', [])
            canvas_count = result.get('canvas_elements', 0)
            
            if detected:
                lib_names = [f"{l['name']} v{l['version']}" for l in detected]
                logger.info(f"Found libraries: {', '.join(lib_names)}")
            else:
                logger.info(f"No known canvas libraries detected ({canvas_count} canvas elements found)")
            
            return ActionResult.success_result(
                message=f"Detection complete: {len(detected)} libraries, {canvas_count} canvases",
                data=result,
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to detect libraries: {str(e)}",
                execution_time_ms=execution_time_ms
            )
