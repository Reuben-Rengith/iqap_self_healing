import logging
import json
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from app.agents.base_agent.base_agent import AgentTool

logger = logging.getLogger(__name__)


class DataAnalysisTool(AgentTool):
    """Tool for data analysis and pattern recognition"""
    
    def __init__(self):
        super().__init__(
            name="data_analysis",
            description="Analyze data patterns, trends, and generate insights",
            function=self.analyze_data
        )
    
    def analyze_data(self, data: List[Dict[str, Any]], analysis_type: str = "summary") -> Dict[str, Any]:
        """
        Analyze data and generate insights
        
        Args:
            data: List of data records to analyze
            analysis_type: Type of analysis (summary, trends, patterns, anomalies)
        """
        try:
            if not data:
                return {"error": "No data provided for analysis"}
            
            if analysis_type == "summary":
                return self._generate_summary(data)
            elif analysis_type == "trends":
                return self._analyze_trends(data)
            elif analysis_type == "patterns":
                return self._find_patterns(data)
            elif analysis_type == "anomalies":
                return self._detect_anomalies(data)
            else:
                return {"error": f"Unknown analysis type: {analysis_type}"}
                
        except Exception as e:
            logger.error(f"Data analysis error: {e}")
            return {"error": str(e), "analysis_type": analysis_type}
    
    def _generate_summary(self, data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate data summary statistics"""
        summary = {
            "analysis_type": "summary",
            "total_records": len(data),
            "fields": {},
            "timestamp": datetime.now().isoformat()
        }
        
        if not data:
            return summary
        
        # Analyze each field
        all_keys = set()
        for record in data:
            all_keys.update(record.keys())
        
        for key in all_keys:
            values = [record.get(key) for record in data if key in record]
            non_null_values = [v for v in values if v is not None]
            
            field_summary = {
                "total_count": len(values),
                "non_null_count": len(non_null_values),
                "null_count": len(values) - len(non_null_values),
                "data_types": list(set(type(v).__name__ for v in non_null_values))
            }
            
            # Numeric analysis
            numeric_values = [v for v in non_null_values if isinstance(v, (int, float))]
            if numeric_values:
                field_summary["numeric_stats"] = {
                    "min": min(numeric_values),
                    "max": max(numeric_values),
                    "avg": sum(numeric_values) / len(numeric_values),
                    "count": len(numeric_values)
                }
            
            # String analysis
            string_values = [str(v) for v in non_null_values if isinstance(v, str)]
            if string_values:
                field_summary["string_stats"] = {
                    "unique_count": len(set(string_values)),
                    "avg_length": sum(len(s) for s in string_values) / len(string_values),
                    "most_common": max(set(string_values), key=string_values.count) if string_values else None
                }
            
            summary["fields"][key] = field_summary
        
        return summary
    
    def _analyze_trends(self, data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze trends in time-series data"""
        trends = {
            "analysis_type": "trends",
            "timestamp": datetime.now().isoformat(),
            "trends_found": []
        }
        
        # Look for timestamp fields
        timestamp_fields = []
        for record in data[:5]:  # Check first few records
            for key, value in record.items():
                if isinstance(value, str) and any(word in key.lower() for word in ['time', 'date', 'created', 'updated']):
                    timestamp_fields.append(key)
        
        if timestamp_fields:
            trends["timestamp_fields"] = timestamp_fields
            # Simple trend analysis could be implemented here
            trends["message"] = f"Found {len(timestamp_fields)} timestamp fields for trend analysis"
        else:
            trends["message"] = "No timestamp fields found for trend analysis"
        
        return trends
    
    def _find_patterns(self, data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Find patterns in the data"""
        patterns = {
            "analysis_type": "patterns",
            "timestamp": datetime.now().isoformat(),
            "patterns_found": []
        }
        
        if len(data) < 2:
            patterns["message"] = "Insufficient data for pattern analysis"
            return patterns
        
        # Find common field combinations
        field_combinations = {}
        for record in data:
            keys = tuple(sorted(record.keys()))
            field_combinations[keys] = field_combinations.get(keys, 0) + 1
        
        most_common_structure = max(field_combinations.items(), key=lambda x: x[1])
        patterns["patterns_found"].append({
            "type": "common_structure",
            "fields": list(most_common_structure[0]),
            "frequency": most_common_structure[1],
            "percentage": (most_common_structure[1] / len(data)) * 100
        })
        
        return patterns
    
    def _detect_anomalies(self, data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Detect anomalies in the data"""
        anomalies = {
            "analysis_type": "anomalies",
            "timestamp": datetime.now().isoformat(),
            "anomalies_found": []
        }
        
        # Simple anomaly detection based on field presence
        all_fields = set()
        for record in data:
            all_fields.update(record.keys())
        
        for record_idx, record in enumerate(data):
            missing_fields = all_fields - set(record.keys())
            if len(missing_fields) > len(all_fields) * 0.5:  # Missing more than 50% of fields
                anomalies["anomalies_found"].append({
                    "type": "missing_fields",
                    "record_index": record_idx,
                    "missing_fields": list(missing_fields),
                    "severity": "high"
                })
        
        return anomalies


class ReportGenerationTool(AgentTool):
    """Tool for generating comprehensive reports"""
    
    def __init__(self):
        super().__init__(
            name="report_generation",
            description="Generate formatted reports from analysis results",
            function=self.generate_report
        )
    
    def generate_report(
        self, 
        data: Dict[str, Any], 
        report_type: str = "html",
        title: str = "Analysis Report"
    ) -> Dict[str, Any]:
        """
        Generate formatted report
        
        Args:
            data: Analysis data to include in report
            report_type: Format of report (html, markdown, json)
            title: Report title
        """
        try:
            if report_type == "html":
                return self._generate_html_report(data, title)
            elif report_type == "markdown":
                return self._generate_markdown_report(data, title)
            elif report_type == "json":
                return self._generate_json_report(data, title)
            else:
                return {"error": f"Unknown report type: {report_type}"}
                
        except Exception as e:
            logger.error(f"Report generation error: {e}")
            return {"error": str(e), "report_type": report_type}
    
    def _generate_html_report(self, data: Dict[str, Any], title: str) -> Dict[str, Any]:
        """Generate HTML report"""
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>{title}</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .header {{ background-color: #f0f0f0; padding: 20px; border-radius: 5px; }}
                .section {{ margin: 20px 0; }}
                .data {{ background-color: #f9f9f9; padding: 10px; border-radius: 3px; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #f2f2f2; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>{title}</h1>
                <p>Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            </div>
            
            <div class="section">
                <h2>Analysis Results</h2>
                <div class="data">
                    <pre>{json.dumps(data, indent=2)}</pre>
                </div>
            </div>
        </body>
        </html>
        """
        
        return {
            "report_type": "html",
            "title": title,
            "content": html_content,
            "size": len(html_content)
        }
    
    def _generate_markdown_report(self, data: Dict[str, Any], title: str) -> Dict[str, Any]:
        """Generate Markdown report"""
        markdown_content = f"""# {title}

**Generated on:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Analysis Results

```json
{json.dumps(data, indent=2)}
```

## Summary

- Report generated successfully
- Data processed: {len(str(data))} characters
- Format: Markdown
"""
        
        return {
            "report_type": "markdown",
            "title": title,
            "content": markdown_content,
            "size": len(markdown_content)
        }
    
    def _generate_json_report(self, data: Dict[str, Any], title: str) -> Dict[str, Any]:
        """Generate JSON report"""
        json_report = {
            "title": title,
            "generated_at": datetime.now().isoformat(),
            "report_type": "json",
            "data": data,
            "metadata": {
                "generator": "ReportGenerationTool",
                "version": "1.0"
            }
        }
        
        return {
            "report_type": "json",
            "title": title,
            "content": json.dumps(json_report, indent=2),
            "data": json_report,
            "size": len(json.dumps(json_report))
        }
