"""
Form Actions

Form interaction actions: submit, select, upload, download.
"""
import time
import logging
from typing import Any
from playwright.sync_api import Page

from ...interfaces import IBrowserAction, ActionResult


logger = logging.getLogger(__name__)


class SubmitFormAction(IBrowserAction):
    """Submit a form."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("SubmitFormAction requires 'selector' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Submitting form: {selector}")
            
            # Try to find and click submit button within form
            form = page.wait_for_selector(selector, timeout=timeout)
            submit_button = form.query_selector('button[type="submit"], input[type="submit"]')
            
            if submit_button:
                submit_button.click()
            else:
                # Fallback: press Enter on the form
                form.press('Enter')
            
            time.sleep(1)  # Wait for submission to process
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Form submitted ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Submitted form {selector}",
                data={"selector": selector},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to submit form: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class SelectAction(IBrowserAction):
    """Select option from dropdown."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("SelectAction requires 'selector' parameter")
        if 'value' not in kwargs:
            raise ValueError("SelectAction requires 'value' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        value = kwargs['value']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Selecting option '{value}' in {selector}")
            page.select_option(selector, value, timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"Option selected ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Selected '{value}' in {selector}",
                data={"selector": selector, "value": value},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to select option: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class UploadFileAction(IBrowserAction):
    """Upload file to input element."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("UploadFileAction requires 'selector' parameter")
        if 'file_path' not in kwargs:
            raise ValueError("UploadFileAction requires 'file_path' parameter")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        file_path = kwargs['file_path']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Uploading file to {selector}: {file_path}")
            page.set_input_files(selector, file_path, timeout=timeout)
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"File uploaded ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Uploaded file to {selector}",
                data={"selector": selector, "file_path": file_path},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to upload file: {str(e)}",
                execution_time_ms=execution_time_ms
            )


class DownloadFileAction(IBrowserAction):
    """Handle file download."""
    
    def validate_parameters(self, **kwargs: Any) -> None:
        if 'selector' not in kwargs:
            raise ValueError("DownloadFileAction requires 'selector' parameter (download trigger)")
    
    def execute(self, page: Page, **kwargs: Any) -> ActionResult:
        self.validate_parameters(**kwargs)
        
        selector = kwargs['selector']
        timeout = kwargs.get('timeout', 30000)
        start_time = time.time()
        
        try:
            logger.info(f"Initiating download from {selector}")
            
            # Start waiting for download before clicking
            with page.expect_download(timeout=timeout) as download_info:
                page.click(selector)
            
            download = download_info.value
            file_path = download.path()
            file_name = download.suggested_filename
            execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(f"File downloaded: {file_name} ({execution_time_ms}ms)")
            return ActionResult.success_result(
                message=f"Downloaded {file_name}",
                data={"selector": selector, "file_name": file_name, "path": file_path},
                execution_time_ms=execution_time_ms
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            return ActionResult.failure_result(
                message=f"Failed to download file: {str(e)}",
                execution_time_ms=execution_time_ms
            )

