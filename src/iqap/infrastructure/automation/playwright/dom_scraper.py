"""
DOM Scraper

Extracts interactive elements from a web page for AI-driven test generation.
Provides actual selectors, element types, and attributes to the LLM.
"""
import logging
from typing import Dict, Any, List
from playwright.sync_api import Page

logger = logging.getLogger(__name__)


class DOMScraper:
    """
    Scrapes interactive elements from a web page.
    
    Extracts:
    - Input fields (with IDs, names, types, placeholders)
    - Buttons (with text, IDs, classes)
    - Links (with text, href)
    - Select dropdowns
    - Forms
    - Interactive elements
    """
    
    def scrape_page(self, page: Page) -> Dict[str, Any]:
        """
        Scrape all interactive elements from the current page.
        
        Args:
            page: Playwright Page instance
            
        Returns:
            Dictionary with categorized page elements
        """
        try:
            logger.info(f"Scraping page elements from: {page.url}")
            
            # Execute JavaScript to extract all interactive elements
            elements_data = page.evaluate("""() => {
                const elements = {
                    inputs: [],
                    buttons: [],
                    links: [],
                    selects: [],
                    forms: [],
                    interactive: [],
                    errorContainers: []
                };
                
                // Helper function to generate unique, specific selectors
                const generateUniqueSelector = (element, baseTag) => {
                    // Helper: Check if ID is a stable selector (not a React dynamic ID)
                    const isStableId = (id) => {
                        if (!id) return false;
                        // React dynamic IDs typically start with : or contain :r followed by numbers
                        // Examples of UNSTABLE: :ru:, :rv:, :r10:, :r1:
                        // Examples of STABLE: username, j_password, search, envId
                        if (id.startsWith(':')) return false;
                        if (/^:r\d+:?$/.test(id)) return false;
                        if (/:[a-z0-9]+:/.test(id)) return false;
                        return true;
                    };

                    // Priority 1: Stable ID (skip React dynamic IDs like :ru:, :rv:)
                    if (element.id && isStableId(element.id)) {
                        return `#${element.id}`;
                    }

                    // Priority 2: data-testid OR data-test-id (both variants used in apps)
                    const testId = element.getAttribute('data-testid') || element.getAttribute('data-test-id');
                    if (testId && testId !== 'input' && testId !== 'button') {
                        // Skip generic test IDs like "input" that aren't unique
                        const attrName = element.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                        return `[${attrName}="${testId}"]`;
                    }

                    // Priority 3: name attribute (for form elements - VERY STABLE!)
                    if (element.name) {
                        return `${baseTag}[name="${element.name}"]`;
                    }

                    // Priority 4: title attribute (great for natural language matching)
                    const title = element.getAttribute('title');
                    if (title && title.length > 0 && title.length < 50) {
                        return `[title="${title}"]`;
                    }
                    
                    // Priority 5: type + other attributes (for inputs)
                    if (element.type && baseTag === 'input') {
                        const type = element.type;
                        // For typed inputs, use type as primary selector
                        if (['email', 'password', 'tel', 'number', 'date', 'time', 'search', 'url'].includes(type)) {
                            // Check if this type is unique
                            const sameTypeCount = document.querySelectorAll(`input[type="${type}"]`).length;
                            if (sameTypeCount === 1) {
                                return `input[type="${type}"]`;
                            }
                            // If multiple, combine with placeholder
                            if (element.placeholder) {
                                return `input[type="${type}"][placeholder="${element.placeholder}"]`;
                            }
                            // Or combine with aria-label
                            const ariaLabel = element.getAttribute('aria-label');
                            if (ariaLabel) {
                                return `input[type="${type}"][aria-label="${ariaLabel}"]`;
                            }
                            // Or use nth-of-type
                            const siblings = Array.from(document.querySelectorAll(`input[type="${type}"]`));
                            const index = siblings.indexOf(element);
                            if (index >= 0) {
                                return `input[type="${type}"]:nth-of-type(${index + 1})`;
                            }
                        }
                    }
                    
                    // Priority 5: aria-label (accessibility attribute)
                    const ariaLabel = element.getAttribute('aria-label');
                    if (ariaLabel) {
                        return `${baseTag}[aria-label="${ariaLabel}"]`;
                    }
                    
                    // Priority 6: placeholder (for inputs)
                    if (element.placeholder && baseTag === 'input') {
                        const placeholderSelector = `input[placeholder="${element.placeholder}"]`;
                        // Check uniqueness
                        if (document.querySelectorAll(placeholderSelector).length === 1) {
                            return placeholderSelector;
                        }
                    }
                    
                    // Priority 7: Specific class combination (avoid generic classes)
                    const classes = element.className ? element.className.split(' ').filter(c => c.trim()) : [];
                    if (classes.length > 0) {
                        // Filter out common generic classes
                        const genericClasses = ['form-control', 'input', 'btn', 'button', 'form-group', 
                                               'col', 'row', 'container', 'mt', 'mb', 'ml', 'mr', 'p', 'm',
                                               'd-flex', 'd-block', 'd-none', 'w-100', 'h-100'];
                        const specificClasses = classes.filter(c => 
                            !genericClasses.includes(c) && 
                            !c.match(/^(mt|mb|ml|mr|mx|my|pt|pb|pl|pr|px|py|m|p)-\d+$/) &&  // Bootstrap spacing
                            !c.match(/^col-/) &&  // Bootstrap columns
                            !c.match(/^text-/) &&  // Bootstrap text utilities
                            !c.match(/^bg-/) &&   // Bootstrap backgrounds
                            !c.match(/^border-/)  // Bootstrap borders
                        );
                        
                        if (specificClasses.length > 0) {
                            // Try most specific class first
                            const mostSpecific = specificClasses.sort((a, b) => b.length - a.length)[0];
                            const classSelector = `${baseTag}.${mostSpecific}`;
                            if (document.querySelectorAll(classSelector).length === 1) {
                                return classSelector;
                            }
                            // Try combining specific classes
                            if (specificClasses.length > 1) {
                                const combinedSelector = `${baseTag}.${specificClasses.slice(0, 2).join('.')}`;
                                if (document.querySelectorAll(combinedSelector).length === 1) {
                                    return combinedSelector;
                                }
                            }
                        }
                        
                        // If no specific classes, combine generic class with type/placeholder
                        if (baseTag === 'input' && element.type) {
                            const firstClass = classes[0];
                            const combinedSelector = `input.${firstClass}[type="${element.type}"]`;
                            const matchCount = document.querySelectorAll(combinedSelector).length;
                            if (matchCount === 1) {
                                return combinedSelector;
                            }
                            // Add position as last resort
                            const allMatches = Array.from(document.querySelectorAll(combinedSelector));
                            const position = allMatches.indexOf(element);
                            if (position >= 0) {
                                return `${combinedSelector}:nth-of-type(${position + 1})`;
                            }
                        }
                    }
                    
                    // Priority 8: Parent context + element type
                    const parent = element.parentElement;
                    if (parent) {
                        if (parent.id) {
                            const childIndex = Array.from(parent.querySelectorAll(baseTag)).indexOf(element);
                            if (childIndex >= 0) {
                                return `#${parent.id} ${baseTag}:nth-of-type(${childIndex + 1})`;
                            }
                        }
                    }
                    
                    // Priority 9: Unstable ID as fallback (React dynamic IDs like :ru:)
                    // These are not stable but better than nothing
                    if (element.id) {
                        return `#${CSS.escape(element.id)}`;
                    }
                    
                    // Priority 10: nth-of-type as last resort
                    const allOfType = Array.from(document.querySelectorAll(baseTag));
                    const index = allOfType.indexOf(element);
                    if (index >= 0) {
                        return `${baseTag}:nth-of-type(${index + 1})`;
                    }
                    
                    // Fallback
                    return classes.length > 0 ? `.${classes[0]}` : baseTag;
                };
                
                // Extract input fields with smart selector generation
                document.querySelectorAll('input').forEach(input => {
                    const selector = generateUniqueSelector(input, 'input');
                    elements.inputs.push({
                        type: input.type || 'text',
                        id: input.id || null,
                        name: input.name || null,
                        placeholder: input.placeholder || null,
                        className: input.className || null,
                        'aria-label': input.getAttribute('aria-label') || null,
                        'data-testid': input.getAttribute('data-testid') || input.getAttribute('data-test-id') || null,
                        selector: selector
                    });
                });
                
                // Extract textarea fields with smart selector generation
                document.querySelectorAll('textarea').forEach(textarea => {
                    const selector = generateUniqueSelector(textarea, 'textarea');
                    elements.inputs.push({
                        type: 'textarea',
                        id: textarea.id || null,
                        name: textarea.name || null,
                        placeholder: textarea.placeholder || null,
                        className: textarea.className || null,
                        'aria-label': textarea.getAttribute('aria-label') || null,
                        'data-testid': textarea.getAttribute('data-testid') || textarea.getAttribute('data-test-id') || null,
                        selector: selector
                    });
                });
                
                // Extract buttons with smart selector generation
                // Include role="button" elements (common in React/Material-UI apps)
                document.querySelectorAll('button, input[type="button"], input[type="submit"], [role="button"]').forEach(btn => {
                    // Skip if already processed (some elements might match multiple selectors)
                    const alreadyAdded = elements.buttons.some(b => b._element === btn);
                    if (alreadyAdded) return;
                    
                    const text = btn.textContent?.trim() || btn.value || '';
                    const classes = btn.className ? btn.className.split(' ').filter(c => c.trim()) : [];
                    const title = btn.getAttribute('title') || '';
                    const isRoleButton = btn.getAttribute('role') === 'button';
                    
                    let selector = null;
                    
                    // Priority 1: ID
                    if (btn.id) {
                        selector = `#${btn.id}`;
                    }
                    // Priority 2: data-testid OR data-test-id (both variants)
                    else if (btn.getAttribute('data-testid') || btn.getAttribute('data-test-id')) {
                        const testId = btn.getAttribute('data-testid') || btn.getAttribute('data-test-id');
                        const attrName = btn.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                        selector = `[${attrName}="${testId}"]`;
                    }
                    // Priority 3: title attribute (great for natural language like "Add" button)
                    else if (title && title.length > 0 && title.length < 50) {
                        selector = `[title="${title}"]`;
                    }
                    // Priority 4: Button text (most intuitive for users)
                    else if (text && text.length > 0 && text.length < 50) {
                        // Use text selector - works for buttons and role="button" elements
                        if (isRoleButton) {
                            selector = `[role="button"] >> text="${text}"`;
                        } else {
                            selector = `button >> text="${text}"`;
                        }
                    }
                    // Priority 5: aria-label
                    else if (btn.getAttribute('aria-label')) {
                        const ariaLabel = btn.getAttribute('aria-label');
                        if (isRoleButton) {
                            selector = `[role="button"][aria-label="${ariaLabel}"]`;
                        } else {
                            selector = `button[aria-label="${ariaLabel}"]`;
                        }
                    }
                    // Priority 6: type attribute for input buttons
                    else if (btn.tagName === 'INPUT' && btn.type) {
                        selector = `input[type="${btn.type}"]`;
                        if (btn.value) {
                            selector = `input[type="${btn.type}"][value="${btn.value}"]`;
                        }
                    }
                    // Priority 7: Use generateUniqueSelector for complex cases
                    else {
                        selector = generateUniqueSelector(btn, isRoleButton ? '[role="button"]' : 'button');
                    }
                    
                    elements.buttons.push({
                        text: text,
                        title: title || null,
                        id: btn.id || null,
                        type: btn.type || (isRoleButton ? 'role-button' : 'button'),
                        className: btn.className || null,
                        'aria-label': btn.getAttribute('aria-label') || null,
                        'data-testid': btn.getAttribute('data-testid') || btn.getAttribute('data-test-id') || null,
                        allClasses: classes,
                        selector: selector,
                        isRoleButton: isRoleButton
                    });
                });
                
                // Extract links
                document.querySelectorAll('a').forEach(link => {
                    const text = link.textContent?.trim() || '';
                    if (text) {
                        elements.links.push({
                            text: text,
                            href: link.href || null,
                            id: link.id || null,
                            className: link.className || null,
                            selector: link.id ? `#${link.id}` : `a >> text="${text}"`
                        });
                    }
                });
                
                // Extract select dropdowns with smart selector generation
                document.querySelectorAll('select').forEach(select => {
                    const options = Array.from(select.options).map(opt => opt.text);
                    const selector = generateUniqueSelector(select, 'select');
                    
                    elements.selects.push({
                        id: select.id || null,
                        name: select.name || null,
                        options: options,
                        className: select.className || null,
                        'aria-label': select.getAttribute('aria-label') || null,
                        'data-testid': select.getAttribute('data-testid') || select.getAttribute('data-test-id') || null,
                        selector: selector
                    });
                });
                
                // Extract forms
                document.querySelectorAll('form').forEach(form => {
                    elements.forms.push({
                        id: form.id || null,
                        action: form.action || null,
                        method: form.method || null,
                        className: form.className || null,
                        selector: form.id ? `#${form.id}` : 
                                 form.className ? `.${form.className.split(' ')[0]}` : 'form'
                    });
                });
                
                // Extract other interactive elements (excluding role="button" which are now in buttons)
                document.querySelectorAll('[onclick], [tabindex]').forEach(elem => {
                    // Skip role="button" elements - they're already in buttons array
                    if (elem.getAttribute('role') === 'button') return;
                    // Skip actual buttons
                    if (elem.tagName === 'BUTTON' || 
                        (elem.tagName === 'INPUT' && ['button', 'submit'].includes(elem.type))) return;
                    
                    const text = elem.textContent?.trim() || '';
                    const title = elem.getAttribute('title') || '';
                    const testId = elem.getAttribute('data-testid') || elem.getAttribute('data-test-id');
                    
                    if (text && text.length < 100) {
                        // Generate proper selector for interactive elements
                        let selector = null;
                        if (elem.id) {
                            selector = `#${elem.id}`;
                        } else if (testId) {
                            const attrName = elem.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                            selector = `[${attrName}="${testId}"]`;
                        } else if (title) {
                            selector = `[title="${title}"]`;
                        } else if (text.length < 50) {
                            selector = `${elem.tagName.toLowerCase()} >> text="${text}"`;
                        }
                        
                        elements.interactive.push({
                            tag: elem.tagName.toLowerCase(),
                            text: text,
                            title: title || null,
                            id: elem.id || null,
                            role: elem.getAttribute('role') || null,
                            className: elem.className || null,
                            'data-testid': testId || null,
                            selector: selector
                        });
                    }
                });
                
                // Extract error message containers (even if hidden)
                // Look for elements with error-related classes, ids, or roles
                const errorSelectors = [
                    '[class*="error"]', '[id*="error"]',
                    '[class*="alert"]', '[id*="alert"]',
                    '[class*="message"]', '[id*="message"]',
                    '[role="alert"]', '[aria-live="polite"]', '[aria-live="assertive"]',
                    '.error-message', '.validation-error', '.field-error',
                    '.alert-danger', '.alert-error', '.alert-warning'
                ].join(', ');
                
                document.querySelectorAll(errorSelectors).forEach(elem => {
                    const text = elem.textContent?.trim() || '';
                    const isVisible = elem.offsetParent !== null;
                    const classes = elem.className ? elem.className.split(' ').filter(c => c.trim()) : [];
                    
                    elements.errorContainers.push({
                        tag: elem.tagName.toLowerCase(),
                        text: text.substring(0, 100),  // Limit text length
                        id: elem.id || null,
                        className: elem.className || null,
                        allClasses: classes,
                        role: elem.getAttribute('role') || null,
                        ariaLive: elem.getAttribute('aria-live') || null,
                        isVisible: isVisible,
                        selector: elem.id ? `#${elem.id}` : 
                                 classes.length > 0 ? `.${classes[0]}` : null
                    });
                });
                
                // ========== SAP-SPECIFIC: TABLE ROWS ==========
                // SAP apps have lots of tables with clickable rows
                // Extract table rows that have title attributes or meaningful text
                elements.tableRows = [];
                
                // Look for table rows with title attributes (common in SAP)
                document.querySelectorAll('tr[title], td[title], div[role="row"][title], div[role="gridcell"][title]').forEach(elem => {
                    const title = elem.getAttribute('title') || '';
                    const text = elem.textContent?.trim().substring(0, 100) || '';
                    const testId = elem.getAttribute('data-testid') || elem.getAttribute('data-test-id');
                    
                    if (title || text) {
                        let selector = null;
                        if (testId) {
                            const attrName = elem.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                            selector = `[${attrName}="${testId}"]`;
                        } else if (title) {
                            selector = `[title="${title}"]`;
                        } else if (elem.id) {
                            selector = `#${elem.id}`;
                        }
                        
                        if (selector) {
                            elements.tableRows.push({
                                tag: elem.tagName.toLowerCase(),
                                title: title || null,
                                text: text.substring(0, 80),
                                id: elem.id || null,
                                'data-testid': testId || null,
                                selector: selector
                            });
                        }
                    }
                });
                
                // Also look for AG-Grid rows (common in SAP Fiori apps)
                document.querySelectorAll('.ag-row[row-id], div[role="row"][data-rowindex]').forEach(elem => {
                    const rowId = elem.getAttribute('row-id') || elem.getAttribute('data-rowindex');
                    const text = elem.textContent?.trim().substring(0, 100) || '';
                    
                    if (rowId) {
                        const selector = elem.getAttribute('row-id') 
                            ? `.ag-row[row-id="${rowId}"]`
                            : `div[role="row"][data-rowindex="${rowId}"]`;
                        
                        elements.tableRows.push({
                            tag: elem.tagName.toLowerCase(),
                            rowId: rowId,
                            text: text.substring(0, 80),
                            selector: selector
                        });
                    }
                });
                
                // ========== SAP-SPECIFIC: CLICKABLE ELEMENTS WITH TITLE ==========
                // SAP apps often use title attribute for identification
                elements.clickableWithTitle = [];
                
                document.querySelectorAll('[title]:not(input):not(textarea):not(select)').forEach(elem => {
                    const title = elem.getAttribute('title') || '';
                    const tag = elem.tagName.toLowerCase();
                    const testId = elem.getAttribute('data-testid') || elem.getAttribute('data-test-id');
                    
                    // Skip if already captured as button, link, or table row
                    if (['button', 'a', 'tr', 'td'].includes(tag)) return;
                    if (elem.getAttribute('role') === 'button') return;
                    
                    // Only include if title is meaningful (not empty, not too long)
                    if (title && title.length > 1 && title.length < 100) {
                        let selector = null;
                        if (testId) {
                            const attrName = elem.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                            selector = `[${attrName}="${testId}"]`;
                        } else {
                            selector = `[title="${title}"]`;
                        }
                        
                        elements.clickableWithTitle.push({
                            tag: tag,
                            title: title,
                            text: elem.textContent?.trim().substring(0, 50) || '',
                            id: elem.id || null,
                            'data-testid': testId || null,
                            role: elem.getAttribute('role') || null,
                            selector: selector
                        });
                    }
                });
                
                // ========== SAP-SPECIFIC: INFO BARS / NOTIFICATION BANNERS ==========
                // SAP Help4 and similar notification bars that appear after page load
                elements.infoBars = [];
                
                // In-app banners with data-test-id dismiss controls (modeling page)
                document.querySelectorAll('[data-test-id$="-banner-cancel"]').forEach(cancelEl => {
                    const testId = cancelEl.getAttribute('data-test-id');
                    if (!testId || !cancelEl.offsetParent) return;
                    const container = cancelEl.closest('[class*="jss"]') || cancelEl.parentElement?.parentElement;
                    const text = container ? (container.textContent?.trim().substring(0, 100) || '') : '';
                    elements.infoBars.push({
                        tag: cancelEl.tagName.toLowerCase(),
                        text: text.substring(0, 80),
                        isVisible: true,
                        hasCloseButton: true,
                        containerSelector: null,
                        closeButtonSelector: `[data-test-id='${testId}']`,
                        className: cancelEl.className || null
                    });
                });
                
                // Look for SAP Help4 info bars specifically
                document.querySelectorAll('.help4-control-infobar, [class*="infobar"], [class*="info-bar"], [class*="notification-bar"], [class*="announcement"], .alert:not(.alert-danger):not(.alert-error)').forEach(elem => {
                    const text = elem.textContent?.trim().substring(0, 100) || '';
                    const isVisible = elem.offsetParent !== null;
                    
                    // Skip if not visible
                    if (!isVisible) return;
                    
                    // Find the close button inside this info bar
                    const closeBtn = elem.querySelector('button.help4-close, button[aria-label="Close"], button[title="Close"], .close, [class*="close"]');
                    
                    let closeSelector = null;
                    if (closeBtn) {
                        // Generate selector for the close button
                        if (closeBtn.classList.contains('help4-close')) {
                            closeSelector = '.help4-control-infobar button.help4-close';
                        } else if (closeBtn.getAttribute('aria-label') === 'Close') {
                            closeSelector = elem.className.includes('help4') 
                                ? '.help4-control-infobar button[aria-label="Close"]'
                                : `[class*="infobar"] button[aria-label="Close"]`;
                        } else if (closeBtn.getAttribute('title') === 'Close') {
                            closeSelector = `.${elem.className.split(' ')[0]} button[title="Close"]`;
                        }
                    }
                    
                    // Info bar container selector
                    let containerSelector = null;
                    if (elem.classList.contains('help4-control-infobar')) {
                        containerSelector = '.help4-control-infobar';
                    } else if (elem.id) {
                        containerSelector = `#${elem.id}`;
                    } else {
                        const classes = elem.className.split(' ').filter(c => c.includes('infobar') || c.includes('info-bar') || c.includes('notification') || c.includes('announcement'));
                        if (classes.length > 0) {
                            containerSelector = `.${classes[0]}`;
                        }
                    }
                    
                    if (containerSelector || closeSelector) {
                        elements.infoBars.push({
                            tag: elem.tagName.toLowerCase(),
                            text: text.substring(0, 80),
                            isVisible: isVisible,
                            hasCloseButton: !!closeBtn,
                            containerSelector: containerSelector,
                            closeButtonSelector: closeSelector,
                            className: elem.className || null
                        });
                    }
                });
                
                // ========== MULTISELECT DROPDOWNS ==========
                // Custom multiselect components with label + dropdown button structure
                // Enhanced detection for SAP PAPM and similar applications
                elements.multiselectDropdowns = [];
                const seenMultiselects = new Set();
                
                // Strategy 1: Standard multiselect-values structure
                document.querySelectorAll('.multiselect-values, [class*="multiselect"]').forEach(elem => {
                    const labelEl = elem.querySelector('.multiselect-values__label, [class*="multiselect__label"], [class*="label"]');
                    const buttonEl = elem.querySelector('[data-test-id="multi-select-dropdown-button"], [data-test-id*="dropdown-button"], [class*="dropdown-button"]');
                    
                    const label = labelEl ? labelEl.textContent?.trim() : '';
                    
                    if (label && buttonEl && !seenMultiselects.has(label)) {
                        seenMultiselects.add(label);
                        const buttonTestId = buttonEl.getAttribute('data-test-id');
                        const buttonSelector = buttonTestId 
                            ? `[data-test-id="${buttonTestId}"]`
                            : null;
                        
                        const fullSelector = label 
                            ? `.multiselect-values:has(.multiselect-values__label:text("${label}")) [data-test-id="multi-select-dropdown-button"]`
                            : buttonSelector;
                        
                        elements.multiselectDropdowns.push({
                            label: label,
                            buttonSelector: buttonSelector,
                            fullSelector: fullSelector,
                            className: elem.className || null
                        });
                    }
                });
                
                // Strategy 2: Find all multi-select-dropdown-button elements and trace back to their labels
                document.querySelectorAll('[data-test-id="multi-select-dropdown-button"]').forEach(buttonEl => {
                    // Check if this button is already covered
                    const parent = buttonEl.closest('.multiselect-values, [class*="multiselect"], .expander-content, .expander-panel, .property-row, .form-group, .MuiFormControl-root');
                    if (!parent) return;
                    
                    // Look for label in various locations relative to the button
                    let labelEl = parent.querySelector('.multiselect-values__label, [class*="label"], label, .MuiInputLabel-root');
                    if (!labelEl) {
                        // Try previous sibling
                        labelEl = buttonEl.previousElementSibling;
                        while (labelEl && !labelEl.textContent?.trim()) {
                            labelEl = labelEl.previousElementSibling;
                        }
                    }
                    if (!labelEl) {
                        // Try looking in parent container for any text element that could be the label
                        const textNodes = parent.querySelectorAll('span, div, label, p');
                        for (const node of textNodes) {
                            const text = node.textContent?.trim();
                            if (text && text.length < 50 && !text.includes('\\n') && node !== buttonEl) {
                                // This might be the label
                                labelEl = node;
                                break;
                            }
                        }
                    }
                    
                    const label = labelEl ? labelEl.textContent?.trim() : '';
                    
                    if (label && !seenMultiselects.has(label)) {
                        seenMultiselects.add(label);
                        
                        // Generate full selector
                        const parentClass = parent.className?.split(' ').find(c => c && !c.startsWith('Mui')) || 'multiselect-values';
                        const fullSelector = `.${parentClass}:has-text("${label}") [data-test-id="multi-select-dropdown-button"]`;
                        
                        elements.multiselectDropdowns.push({
                            label: label,
                            buttonSelector: '[data-test-id="multi-select-dropdown-button"]',
                            fullSelector: fullSelector,
                            className: parent.className || null
                        });
                    }
                });
                
                // Strategy 3: Find expander panels with Fields/Data Type dropdowns (SAP PAPM specific)
                document.querySelectorAll('.expander-content, .expander-panel, [class*="expander"], [class*="accordion"]').forEach(expander => {
                    // Look for any dropdown buttons within expanders
                    const dropdownButtons = expander.querySelectorAll('[data-test-id="multi-select-dropdown-button"], [data-test-id*="dropdown"], button[class*="dropdown"]');
                    
                    dropdownButtons.forEach(buttonEl => {
                        // Find the associated label
                        const row = buttonEl.closest('.property-row, .form-row, .field-row, div[class*="row"], .MuiFormControl-root');
                        if (!row) return;
                        
                        const labelEl = row.querySelector('label, .label, [class*="label"], span:first-child');
                        const label = labelEl ? labelEl.textContent?.trim() : '';
                        
                        if (label && !seenMultiselects.has(label)) {
                            seenMultiselects.add(label);
                            
                            const buttonTestId = buttonEl.getAttribute('data-test-id');
                            const buttonSelector = buttonTestId ? `[data-test-id="${buttonTestId}"]` : null;
                            
                            elements.multiselectDropdowns.push({
                                label: label,
                                buttonSelector: buttonSelector,
                                fullSelector: buttonSelector, // In expander context, button might be unique
                                className: row.className || null,
                                context: 'expander'
                            });
                        }
                    });
                });
                
                // ========== MULTISELECT CHECKBOX ENTRIES ==========
                // Entries inside multiselect dropdown lists (with checkboxes)
                elements.multiselectEntries = [];
                
                document.querySelectorAll('[data-test-id^="multi-select-entry-"]').forEach(elem => {
                    const testId = elem.getAttribute('data-test-id');
                    const text = elem.textContent?.trim().substring(0, 50) || '';
                    const checkbox = elem.querySelector('.MuiCheckbox-root, input[type="checkbox"], [role="checkbox"]');
                    
                    if (testId) {
                        // Extract the field name from the test ID (e.g., "multi-select-entry-Z_AGE" -> "Z_AGE")
                        const fieldName = testId.replace('multi-select-entry-', '');
                        
                        const checkboxSelector = checkbox 
                            ? `[data-test-id="${testId}"] .MuiCheckbox-root`
                            : `[data-test-id="${testId}"]`;
                        
                        elements.multiselectEntries.push({
                            fieldName: fieldName,
                            text: text,
                            selector: `[data-test-id="${testId}"]`,
                            checkboxSelector: checkboxSelector,
                            hasCheckbox: !!checkbox
                        });
                    }
                });
                
                // ========== SAP-SPECIFIC: MENU ITEMS ==========
                // SAP apps have many menu items, dropdown options, list items
                elements.menuItems = [];
                
                document.querySelectorAll('[role="menuitem"], [role="option"], [role="listitem"], li[data-test-id], li[data-testid]').forEach(elem => {
                    const text = elem.textContent?.trim() || '';
                    const title = elem.getAttribute('title') || '';
                    const testId = elem.getAttribute('data-testid') || elem.getAttribute('data-test-id');
                    
                    if (text || title) {
                        let selector = null;
                        if (testId) {
                            const attrName = elem.hasAttribute('data-testid') ? 'data-testid' : 'data-test-id';
                            selector = `[${attrName}="${testId}"]`;
                        } else if (elem.id) {
                            selector = `#${elem.id}`;
                        } else if (title) {
                            selector = `[title="${title}"]`;
                        } else if (text && text.length < 50) {
                            const role = elem.getAttribute('role') || 'li';
                            selector = `[role="${role}"] >> text="${text}"`;
                        }
                        
                        if (selector) {
                            elements.menuItems.push({
                                tag: elem.tagName.toLowerCase(),
                                text: text.substring(0, 50),
                                title: title || null,
                                role: elem.getAttribute('role') || null,
                                id: elem.id || null,
                                'data-testid': testId || null,
                                selector: selector
                            });
                        }
                    }
                });
                
                return elements;
            }""")
            
            # Get page metadata
            page_info = {
                "url": page.url,
                "title": page.title(),
                "elements": elements_data
            }
            
            # Log summary
            total_elements = (
                len(elements_data.get("inputs", [])) +
                len(elements_data.get("buttons", [])) +
                len(elements_data.get("links", [])) +
                len(elements_data.get("selects", [])) +
                len(elements_data.get("forms", [])) +
                len(elements_data.get("errorContainers", [])) +
                len(elements_data.get("tableRows", [])) +
                len(elements_data.get("clickableWithTitle", [])) +
                len(elements_data.get("menuItems", [])) +
                len(elements_data.get("infoBars", [])) +
                len(elements_data.get("multiselectDropdowns", [])) +
                len(elements_data.get("multiselectEntries", []))
            )
            
            logger.info(f"Scraped {total_elements} interactive elements:")
            logger.info(f"   - {len(elements_data.get('inputs', []))} input fields")
            logger.info(f"   - {len(elements_data.get('buttons', []))} buttons")
            logger.info(f"   - {len(elements_data.get('links', []))} links")
            logger.info(f"   - {len(elements_data.get('selects', []))} dropdowns")
            logger.info(f"   - {len(elements_data.get('forms', []))} forms")
            logger.info(f"   - {len(elements_data.get('errorContainers', []))} error containers")
            logger.info(f"   - {len(elements_data.get('tableRows', []))} table rows")
            logger.info(f"   - {len(elements_data.get('clickableWithTitle', []))} elements with title")
            logger.info(f"   - {len(elements_data.get('menuItems', []))} menu items")
            logger.info(f"   - {len(elements_data.get('infoBars', []))} info bars/notifications")
            logger.info(f"   - {len(elements_data.get('multiselectDropdowns', []))} multiselect dropdowns")
            logger.info(f"   - {len(elements_data.get('multiselectEntries', []))} multiselect entries")
            
            return page_info
            
        except Exception as e:
            logger.error(f"Failed to scrape page elements: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "url": page.url if page else "unknown",
                "title": "",
                "elements": {
                    "inputs": [],
                    "buttons": [],
                    "links": [],
                    "selects": [],
                    "forms": [],
                    "interactive": []
                },
                "error": str(e)
            }
    
    def format_for_llm(self, page_info: Dict[str, Any]) -> str:
        """
        Format scraped elements into a human-readable prompt for the LLM.
        
        Args:
            page_info: Scraped page information
            
        Returns:
            Formatted string for LLM prompt
        """
        elements = page_info.get("elements", {})
        output = []
        
        output.append(f"Page: {page_info.get('title', 'Unknown')}")
        output.append(f"URL: {page_info.get('url', 'Unknown')}")
        output.append("")
        output.append("AVAILABLE PAGE ELEMENTS:")
        output.append("=" * 80)
        
        # Format input fields
        inputs = elements.get("inputs", [])
        if inputs:
            output.append("\nINPUT FIELDS:")
            for inp in inputs:
                selector = inp.get("selector", "N/A")
                field_type = inp.get("type", "text")
                placeholder = inp.get("placeholder", "")
                name = inp.get("name", "")
                aria_label = inp.get("aria-label", "")
                
                desc = f"  - Selector: {selector}"
                desc += f" | Type: {field_type}"
                if placeholder:
                    desc += f" | Placeholder: '{placeholder}'"
                if name:
                    desc += f" | Name: '{name}'"
                if aria_label:
                    desc += f" | Aria-Label: '{aria_label}'"
                output.append(desc)
        
        # Format buttons
        buttons = elements.get("buttons", [])
        if buttons:
            output.append("\nBUTTONS:")
            for btn in buttons:
                selector = btn.get("selector", "N/A")
                text = btn.get("text", "")
                title = btn.get("title", "")
                btn_type = btn.get("type", "button")
                btn_id = btn.get("id", "")
                all_classes = btn.get("allClasses", [])
                is_role_button = btn.get("isRoleButton", False)
                data_testid = btn.get("data-testid", "")
                
                desc = f"  - Selector: {selector}"
                if btn_id:
                    desc += f" | ID: #{btn_id}"
                if title:
                    desc += f" | Title: '{title}'"
                if text and text != title:  # Avoid duplicate if text equals title
                    desc += f" | Text: '{text[:30]}'"
                if data_testid:
                    desc += f" | TestID: '{data_testid}'"
                desc += f" | Type: {btn_type}"
                if is_role_button:
                    desc += " | (role=button)"
                if all_classes and len(all_classes) > 1:
                    desc += f" | Classes: {', '.join(all_classes[:3])}"
                output.append(desc)
        
        # Format links
        links = elements.get("links", [])
        if links:
            output.append("\nLINKS:")
            for link in links[:20]:  # Limit to first 20 links
                selector = link.get("selector", "N/A")
                text = link.get("text", "")
                
                desc = f"  - Selector: {selector} | Text: '{text[:50]}'"
                output.append(desc)
        
        # Format select dropdowns
        selects = elements.get("selects", [])
        if selects:
            output.append("\nDROPDOWNS:")
            for sel in selects:
                selector = sel.get("selector", "N/A")
                options = sel.get("options", [])
                
                desc = f"  - Selector: {selector} | Options: {', '.join(options[:5])}"
                if len(options) > 5:
                    desc += f" ... ({len(options)} total)"
                output.append(desc)
        
        # Format forms
        forms = elements.get("forms", [])
        if forms:
            output.append("\nFORMS:")
            for form in forms:
                selector = form.get("selector", "N/A")
                action = form.get("action", "")
                method = form.get("method", "")
                
                desc = f"  - Selector: {selector}"
                if action:
                    desc += f" | Action: {action}"
                if method:
                    desc += f" | Method: {method}"
                output.append(desc)
        
        # Format error containers
        error_containers = elements.get("errorContainers", [])
        if error_containers:
            output.append("\nERROR MESSAGE CONTAINERS:")
            output.append("(These elements may be hidden initially and appear after validation/errors)")
            for container in error_containers[:10]:  # Limit to first 10
                selector = container.get("selector", "N/A")
                text = container.get("text", "")
                is_visible = container.get("isVisible", False)
                classes = container.get("allClasses", [])
                
                desc = f"  - Selector: {selector}"
                if text and is_visible:
                    desc += f" | Current Text: '{text[:50]}'"
                desc += f" | Visible: {is_visible}"
                if classes:
                    desc += f" | Classes: {', '.join(classes[:3])}"
                output.append(desc)
            output.append("Use wait_for_text action to wait for error messages in these containers")
        
        # Format table rows (SAP-specific)
        table_rows = elements.get("tableRows", [])
        if table_rows:
            output.append("\nTABLE ROWS (clickable):")
            for row in table_rows[:20]:  # Limit to first 20
                selector = row.get("selector", "N/A")
                title = row.get("title", "")
                text = row.get("text", "")[:50]
                
                desc = f"  - Selector: {selector}"
                if title:
                    desc += f" | Title: '{title}'"
                if text and text != title:
                    desc += f" | Text: '{text}'"
                output.append(desc)
        
        # Format elements with title attribute (SAP-specific)
        clickable_with_title = elements.get("clickableWithTitle", [])
        if clickable_with_title:
            output.append("\nCLICKABLE ELEMENTS WITH TITLE:")
            for elem in clickable_with_title[:20]:  # Limit to first 20
                selector = elem.get("selector", "N/A")
                title = elem.get("title", "")
                tag = elem.get("tag", "")
                
                desc = f"  - Selector: {selector}"
                if title:
                    desc += f" | Title: '{title}'"
                if tag:
                    desc += f" | Tag: {tag}"
                output.append(desc)
        
        # Format menu items (SAP-specific)
        menu_items = elements.get("menuItems", [])
        if menu_items:
            output.append("\nMENU ITEMS / OPTIONS:")
            for item in menu_items[:20]:  # Limit to first 20
                selector = item.get("selector", "N/A")
                text = item.get("text", "")
                role = item.get("role", "")
                
                desc = f"  - Selector: {selector}"
                if text:
                    desc += f" | Text: '{text}'"
                if role:
                    desc += f" | Role: {role}"
                output.append(desc)
        
        # Format info bars / notification banners (SAP Help4 and similar)
        info_bars = elements.get("infoBars", [])
        if info_bars:
            output.append("\nINFO BARS / NOTIFICATION BANNERS (currently visible):")
            output.append("These are temporary notification bars - use click_if_present to close them!")
            for bar in info_bars:
                close_selector = bar.get("closeButtonSelector")
                container_selector = bar.get("containerSelector")
                text = bar.get("text", "")[:60]
                
                if close_selector:
                    desc = f"  - CLOSE BUTTON Selector: {close_selector}"
                    if text:
                        desc += f" | Banner Text: '{text}'"
                    output.append(desc)
                elif container_selector:
                    desc = f"  - CONTAINER Selector: {container_selector}"
                    if text:
                        desc += f" | Banner Text: '{text}'"
                    output.append(desc)
            output.append("Note: Info bar CLOSE button is DIFFERENT from notification icon button!")
        
        # Format multiselect dropdowns
        multiselect_dropdowns = elements.get("multiselectDropdowns", [])
        if multiselect_dropdowns:
            output.append("\n📌 MULTISELECT DROPDOWNS:")
            output.append("To open a multiselect dropdown, click the dropdown button next to the label.")
            for dropdown in multiselect_dropdowns:
                label = dropdown.get("label", "")
                full_selector = dropdown.get("fullSelector", "")
                button_selector = dropdown.get("buttonSelector", "")
                
                desc = f"  - Label: '{label}'"
                if full_selector:
                    desc += f"\n    Full Selector: {full_selector}"
                if button_selector:
                    desc += f"\n    Button Only: {button_selector}"
                output.append(desc)
            output.append("IMPORTANT: Use the full selector pattern when multiple multiselects exist!")
        
        # Format multiselect entries (checkbox options)
        multiselect_entries = elements.get("multiselectEntries", [])
        if multiselect_entries:
            output.append("\n📌 MULTISELECT CHECKBOX OPTIONS:")
            output.append("Click these to select/deselect options in an open multiselect dropdown.")
            for entry in multiselect_entries:
                field_name = entry.get("fieldName", "")
                text = entry.get("text", "")
                checkbox_selector = entry.get("checkboxSelector", "")
                
                desc = f"  - Field: {field_name}"
                if text:
                    desc += f" | Display: '{text}'"
                if checkbox_selector:
                    desc += f" | Checkbox: {checkbox_selector}"
                output.append(desc)
            output.append("Click the .MuiCheckbox-root element to toggle the checkbox!")
        
        output.append("=" * 80)
        output.append("")
        output.append("CRITICAL: Use ONLY the selectors listed above!")
        output.append("DO NOT invent or guess selectors that are not in this list!")
        
        return "\n".join(output)
