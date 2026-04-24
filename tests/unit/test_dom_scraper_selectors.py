"""
Unit Tests for Improved DOM Scraper Selector Generation

Tests the intelligent selector generation strategy to ensure unique,
reliable selectors are created for any web application.
"""
import pytest
from playwright.sync_api import sync_playwright, Page
from backend.src.iqap.infrastructure.automation.playwright.dom_scraper import DOMScraper


class TestDOMScraperSelectorGeneration:
    """Test improved selector generation logic"""
    
    @pytest.fixture
    def scraper(self):
        """Create DOM scraper instance"""
        return DOMScraper()
    
    @pytest.fixture
    def browser_page(self):
        """Create a Playwright page for testing"""
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            yield page
            browser.close()
    
    def test_input_type_selectors_for_generic_classes(self, scraper, browser_page):
        """Test that inputs with generic classes get type-based selectors"""
        html = """
        <html>
        <body>
            <form>
                <input type="email" class="form-control" placeholder="Email">
                <input type="password" class="form-control" placeholder="Password">
                <input type="tel" class="form-control" placeholder="Phone">
            </form>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Should generate unique type-based selectors
        assert len(inputs) == 3
        assert inputs[0]['selector'] == 'input[type="email"]'
        assert inputs[1]['selector'] == 'input[type="password"]'
        assert inputs[2]['selector'] == 'input[type="tel"]'
        
        print("Type-based selectors work correctly for generic classes")
    
    def test_id_has_highest_priority(self, scraper, browser_page):
        """Test that ID selectors are preferred over all others"""
        html = """
        <html>
        <body>
            <input id="email" type="email" name="user_email" class="form-control">
            <input id="password" type="password" name="user_password" class="form-control">
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Should use ID selectors (highest priority)
        assert len(inputs) == 2
        assert inputs[0]['selector'] == '#email'
        assert inputs[1]['selector'] == '#password'
        
        print("ID selectors have highest priority")
    
    def test_data_testid_has_second_priority(self, scraper, browser_page):
        """Test that data-testid is preferred over name/type"""
        html = """
        <html>
        <body>
            <input data-testid="email-input" type="email" name="email" class="form-control">
            <button data-testid="submit-btn" class="btn btn-primary">Submit</button>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        buttons = result['elements']['buttons']
        
        # Should use data-testid selectors
        assert inputs[0]['selector'] == '[data-testid="email-input"]'
        assert buttons[0]['selector'] == '[data-testid="submit-btn"]'
        
        print("data-testid has second priority")
    
    def test_name_attribute_for_form_fields(self, scraper, browser_page):
        """Test that name attribute is used when no ID/testid exists"""
        html = """
        <html>
        <body>
            <input type="text" name="username" class="form-control">
            <input type="text" name="firstname" class="form-control">
            <select name="country" class="form-control">
                <option>USA</option>
                <option>UK</option>
            </select>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        selects = result['elements']['selects']
        
        # Should use name attribute selectors
        assert inputs[0]['selector'] == 'input[name="username"]'
        assert inputs[1]['selector'] == 'input[name="firstname"]'
        assert selects[0]['selector'] == 'select[name="country"]'
        
        print("name attribute selectors work correctly")
    
    def test_aria_label_for_accessibility(self, scraper, browser_page):
        """Test that aria-label is used when available"""
        html = """
        <html>
        <body>
            <input type="text" aria-label="Search query" class="form-control">
            <button aria-label="Close dialog" class="btn">×</button>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        buttons = result['elements']['buttons']
        
        # Should use aria-label selectors
        assert inputs[0]['selector'] == 'input[aria-label="Search query"]'
        assert buttons[0]['selector'] == 'button[aria-label="Close dialog"]'
        
        print("aria-label selectors work correctly")
    
    def test_button_text_selector(self, scraper, browser_page):
        """Test that buttons use text selectors when appropriate"""
        html = """
        <html>
        <body>
            <button class="btn btn-primary">Login</button>
            <button class="btn btn-secondary">Sign Up</button>
            <button class="btn btn-danger">Delete</button>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        buttons = result['elements']['buttons']
        
        # Should use text selectors (most intuitive)
        assert len(buttons) == 3
        assert buttons[0]['selector'] == 'button >> text="Login"'
        assert buttons[1]['selector'] == 'button >> text="Sign Up"'
        assert buttons[2]['selector'] == 'button >> text="Delete"'
        
        print("Button text selectors work correctly")
    
    def test_specific_classes_over_generic(self, scraper, browser_page):
        """Test that specific classes are preferred over generic ones"""
        html = """
        <html>
        <body>
            <input type="text" class="form-control email-input-field">
            <input type="text" class="form-control phone-input-field">
            <button class="btn btn-primary submit-button">Submit</button>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        buttons = result['elements']['buttons']
        
        # Should filter out generic classes and use specific ones
        # OR use type-based selector if specific class isn't unique
        # The exact selector depends on the logic, but it should NOT be just '.form-control'
        assert inputs[0]['selector'] != '.form-control'
        assert inputs[1]['selector'] != '.form-control'
        assert buttons[0]['selector'] != '.btn'
        
        # Should be unique selectors
        assert inputs[0]['selector'] != inputs[1]['selector']
        
        print("Specific classes preferred over generic classes")
    
    def test_placeholder_based_selectors(self, scraper, browser_page):
        """Test that placeholder can be used when unique"""
        html = """
        <html>
        <body>
            <input type="text" class="form-control" placeholder="Enter your email">
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Should use placeholder selector (it's unique)
        assert inputs[0]['selector'] == 'input[placeholder="Enter your email"]'
        
        print("Placeholder-based selectors work when unique")
    
    def test_nth_of_type_fallback(self, scraper, browser_page):
        """Test that nth-of-type is used as last resort"""
        html = """
        <html>
        <body>
            <form id="myform">
                <input type="text" class="form-control">
                <input type="text" class="form-control">
            </form>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Should use parent context or nth-of-type for differentiation
        assert len(inputs) == 2
        assert inputs[0]['selector'] != inputs[1]['selector']
        
        # Check that some positioning strategy is used
        assert ('nth-of-type' in inputs[0]['selector'] or 
                'nth-of-type' in inputs[1]['selector'] or
                '#myform' in inputs[0]['selector'])
        
        print("Position-based fallback works correctly")
    
    def test_combined_attributes_for_uniqueness(self, scraper, browser_page):
        """Test that multiple attributes are combined when needed"""
        html = """
        <html>
        <body>
            <input type="text" class="form-control" placeholder="First Name">
            <input type="text" class="form-control" placeholder="Last Name">
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Should combine attributes to create unique selectors
        assert len(inputs) == 2
        assert inputs[0]['selector'] != inputs[1]['selector']
        
        # Both should include placeholder for uniqueness
        assert 'First Name' in inputs[0]['selector'] or 'nth-of-type' in inputs[0]['selector']
        assert 'Last Name' in inputs[1]['selector'] or 'nth-of-type' in inputs[1]['selector']
        
        print("Combined attributes for uniqueness work correctly")
    
    def test_textarea_selectors(self, scraper, browser_page):
        """Test that textareas get proper selectors"""
        html = """
        <html>
        <body>
            <textarea name="comments" class="form-control"></textarea>
            <textarea name="description" class="form-control"></textarea>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        
        # Textareas are included in inputs
        textareas = [inp for inp in inputs if inp['type'] == 'textarea']
        
        assert len(textareas) == 2
        assert textareas[0]['selector'] == 'textarea[name="comments"]'
        assert textareas[1]['selector'] == 'textarea[name="description"]'
        
        print("Textarea selectors work correctly")
    
    def test_no_duplicate_selectors(self, scraper, browser_page):
        """Test that no two elements get the same selector"""
        html = """
        <html>
        <body>
            <form>
                <input type="email" class="form-control">
                <input type="password" class="form-control">
                <input type="text" class="form-control" name="username">
                <input type="text" class="form-control" placeholder="Age">
                <button class="btn">Submit</button>
                <button class="btn">Cancel</button>
            </form>
        </body>
        </html>
        """
        browser_page.set_content(html)
        
        result = scraper.scrape_page(browser_page)
        inputs = result['elements']['inputs']
        buttons = result['elements']['buttons']
        
        # Get all selectors
        all_selectors = [inp['selector'] for inp in inputs] + [btn['selector'] for btn in buttons]
        
        # Check for duplicates
        unique_selectors = set(all_selectors)
        
        assert len(all_selectors) == len(unique_selectors), \
            f"Found duplicate selectors: {[s for s in all_selectors if all_selectors.count(s) > 1]}"
        
        print("All selectors are unique")


def run_selector_tests():
    """Run all selector generation tests"""
    print("\n" + "=" * 80)
    print("TESTING IMPROVED DOM SCRAPER SELECTOR GENERATION")
    print("=" * 80 + "\n")
    
    # Run pytest on this file
    pytest.main([__file__, '-v', '-s'])


if __name__ == "__main__":
    run_selector_tests()

