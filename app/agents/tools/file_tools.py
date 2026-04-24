import os
import json
import csv
import logging
from typing import Dict, Any, List, Optional
from pathlib import Path
from app.agents.base_agent.base_agent import AgentTool

logger = logging.getLogger(__name__)


class FileOperationTool(AgentTool):
    """Tool for file operations and data persistence"""
    
    def __init__(self):
        super().__init__(
            name="file_operations",
            description="Read, write, and manage files for data persistence",
            function=self.file_operation
        )
    
    def file_operation(self, operation: str, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        Perform file operations
        
        Args:
            operation: Type of operation (read, write, append, delete, list)
            file_path: Path to the file
            **kwargs: Additional parameters based on operation
        """
        try:
            if operation == "read":
                return self._read_file(file_path, **kwargs)
            elif operation == "write":
                return self._write_file(file_path, **kwargs)
            elif operation == "append":
                return self._append_file(file_path, **kwargs)
            elif operation == "delete":
                return self._delete_file(file_path)
            elif operation == "list":
                return self._list_directory(file_path, **kwargs)
            elif operation == "exists":
                return self._check_exists(file_path)
            else:
                return {"error": f"Unknown operation: {operation}"}
                
        except Exception as e:
            logger.error(f"File operation error: {e}")
            return {"error": str(e), "operation": operation, "file_path": file_path}
    
    def _read_file(self, file_path: str, format: str = "text") -> Dict[str, Any]:
        """Read file content"""
        if not os.path.exists(file_path):
            return {"error": "File not found", "file_path": file_path}
        
        try:
            if format == "json":
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = json.load(f)
            elif format == "csv":
                content = []
                with open(file_path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    content = list(reader)
            else:  # text
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            
            return {
                "operation": "read",
                "file_path": file_path,
                "format": format,
                "content": content,
                "size": os.path.getsize(file_path)
            }
            
        except Exception as e:
            return {"error": f"Failed to read file: {e}", "file_path": file_path}
    
    def _write_file(self, file_path: str, content: Any, format: str = "text") -> Dict[str, Any]:
        """Write content to file"""
        try:
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            
            if format == "json":
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(content, f, indent=2, ensure_ascii=False)
            elif format == "csv":
                if isinstance(content, list) and content:
                    with open(file_path, 'w', newline='', encoding='utf-8') as f:
                        writer = csv.DictWriter(f, fieldnames=content[0].keys())
                        writer.writeheader()
                        writer.writerows(content)
                else:
                    return {"error": "CSV content must be a list of dictionaries"}
            else:  # text
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(str(content))
            
            return {
                "operation": "write",
                "file_path": file_path,
                "format": format,
                "success": True,
                "size": os.path.getsize(file_path)
            }
            
        except Exception as e:
            return {"error": f"Failed to write file: {e}", "file_path": file_path}
    
    def _append_file(self, file_path: str, content: str) -> Dict[str, Any]:
        """Append content to file"""
        try:
            with open(file_path, 'a', encoding='utf-8') as f:
                f.write(str(content))
            
            return {
                "operation": "append",
                "file_path": file_path,
                "success": True,
                "size": os.path.getsize(file_path)
            }
            
        except Exception as e:
            return {"error": f"Failed to append to file: {e}", "file_path": file_path}
    
    def _delete_file(self, file_path: str) -> Dict[str, Any]:
        """Delete file"""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                return {"operation": "delete", "file_path": file_path, "success": True}
            else:
                return {"error": "File not found", "file_path": file_path}
                
        except Exception as e:
            return {"error": f"Failed to delete file: {e}", "file_path": file_path}
    
    def _list_directory(self, dir_path: str, pattern: str = "*") -> Dict[str, Any]:
        """List directory contents"""
        try:
            if not os.path.exists(dir_path):
                return {"error": "Directory not found", "dir_path": dir_path}
            
            path = Path(dir_path)
            files = []
            
            for item in path.glob(pattern):
                files.append({
                    "name": item.name,
                    "path": str(item),
                    "is_file": item.is_file(),
                    "is_dir": item.is_dir(),
                    "size": item.stat().st_size if item.is_file() else None,
                    "modified": item.stat().st_mtime
                })
            
            return {
                "operation": "list",
                "dir_path": dir_path,
                "pattern": pattern,
                "count": len(files),
                "files": files
            }
            
        except Exception as e:
            return {"error": f"Failed to list directory: {e}", "dir_path": dir_path}
    
    def _check_exists(self, file_path: str) -> Dict[str, Any]:
        """Check if file exists"""
        return {
            "operation": "exists",
            "file_path": file_path,
            "exists": os.path.exists(file_path),
            "is_file": os.path.isfile(file_path) if os.path.exists(file_path) else False,
            "is_dir": os.path.isdir(file_path) if os.path.exists(file_path) else False
        }
