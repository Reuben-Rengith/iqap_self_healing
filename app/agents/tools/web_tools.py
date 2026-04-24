import requests
import logging
from typing import Dict, Any, Optional
from bs4 import BeautifulSoup
from app.agents.base_agent.base_agent import AgentTool

logger = logging.getLogger(__name__)


class WebScrapingTool(AgentTool):
    """Tool for web scraping and content extraction"""
    
    def __init__(self):
        super().__init__(
            name="web_scraping",
            description="Extract content and data from web pages",
            function=self.scrape_webpage
        )
    
    def scrape_webpage(self, url: str, extract_type: str = "text") -> Dict[str, Any]:
        """
        Scrape webpage content
        
        Args:
            url: Target URL to scrape
            extract_type: Type of content to extract (text, links, images, forms)
        """
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            result = {
                "url": url,
                "status_code": response.status_code,
                "title": soup.title.string if soup.title else "No title",
            }
            
            if extract_type == "text":
                result["content"] = soup.get_text(strip=True)
                result["word_count"] = len(result["content"].split())
                
            elif extract_type == "links":
                links = []
                for link in soup.find_all('a', href=True):
                    links.append({
                        "text": link.get_text(strip=True),
                        "href": link['href']
                    })
                result["links"] = links
                
            elif extract_type == "images":
                images = []
                for img in soup.find_all('img'):
                    images.append({
                        "src": img.get('src', ''),
                        "alt": img.get('alt', ''),
                        "title": img.get('title', '')
                    })
                result["images"] = images
                
            elif extract_type == "forms":
                forms = []
                for form in soup.find_all('form'):
                    form_data = {
                        "action": form.get('action', ''),
                        "method": form.get('method', 'GET'),
                        "inputs": []
                    }
                    for input_elem in form.find_all(['input', 'select', 'textarea']):
                        form_data["inputs"].append({
                            "type": input_elem.get('type', input_elem.name),
                            "name": input_elem.get('name', ''),
                            "id": input_elem.get('id', ''),
                            "required": input_elem.has_attr('required')
                        })
                    forms.append(form_data)
                result["forms"] = forms
            
            return result
            
        except Exception as e:
            logger.error(f"Error scraping webpage {url}: {e}")
            return {
                "url": url,
                "error": str(e),
                "status": "failed"
            }


class APICallTool(AgentTool):
    """Tool for making API calls and handling responses"""
    
    def __init__(self):
        super().__init__(
            name="api_call",
            description="Make HTTP API calls and process responses",
            function=self.make_api_call
        )
    
    def make_api_call(
        self, 
        url: str, 
        method: str = "GET", 
        headers: Optional[Dict[str, str]] = None,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Make API call
        
        Args:
            url: API endpoint URL
            method: HTTP method (GET, POST, PUT, DELETE)
            headers: Request headers
            data: Request body data
            params: URL parameters
        """
        try:
            response = requests.request(
                method=method.upper(),
                url=url,
                headers=headers or {},
                json=data,
                params=params,
                timeout=30
            )
            
            result = {
                "url": url,
                "method": method.upper(),
                "status_code": response.status_code,
                "success": response.status_code < 400,
                "headers": dict(response.headers),
                "response_time": response.elapsed.total_seconds()
            }
            
            # Try to parse JSON response
            try:
                result["data"] = response.json()
            except:
                result["data"] = response.text
            
            return result
            
        except Exception as e:
            logger.error(f"Error making API call to {url}: {e}")
            return {
                "url": url,
                "method": method.upper(),
                "error": str(e),
                "success": False
            }
