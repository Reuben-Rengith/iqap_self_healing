import logging
from typing import Dict, Any, List, Optional
from sqlalchemy import text
from app.agents.base_agent.base_agent import AgentTool
from app.core.database import get_db

logger = logging.getLogger(__name__)


class DatabaseQueryTool(AgentTool):
    """Tool for database operations and queries"""
    
    def __init__(self):
        super().__init__(
            name="database_query",
            description="Execute database queries and retrieve test data",
            function=self.execute_query
        )
    
    def execute_query(self, query_type: str, **kwargs) -> Dict[str, Any]:
        """
        Execute database queries
        
        Args:
            query_type: Type of query (test_runs, test_results, agent_history)
            **kwargs: Additional parameters for the query
        """
        try:
            db = next(get_db())
            
            if query_type == "test_runs":
                return self._get_test_runs(db, **kwargs)
            elif query_type == "test_results":
                return self._get_test_results(db, **kwargs)
            elif query_type == "agent_history":
                return self._get_agent_history(db, **kwargs)
            elif query_type == "performance_metrics":
                return self._get_performance_metrics(db, **kwargs)
            else:
                return {"error": f"Unknown query type: {query_type}"}
                
        except Exception as e:
            logger.error(f"Database query error: {e}")
            return {"error": str(e)}
        finally:
            if 'db' in locals():
                db.close()
    
    def _get_test_runs(self, db, limit: int = 10, status: Optional[str] = None) -> Dict[str, Any]:
        """Get recent test runs"""
        query = "SELECT * FROM test_runs"
        params = {}
        
        if status:
            query += " WHERE status = :status"
            params["status"] = status
            
        query += " ORDER BY created_at DESC LIMIT :limit"
        params["limit"] = limit
        
        result = db.execute(text(query), params)
        rows = result.fetchall()
        
        return {
            "query_type": "test_runs",
            "count": len(rows),
            "data": [dict(row._mapping) for row in rows]
        }
    
    def _get_test_results(self, db, test_run_id: Optional[int] = None) -> Dict[str, Any]:
        """Get test results"""
        if test_run_id:
            query = "SELECT * FROM test_steps WHERE test_run_id = :test_run_id"
            params = {"test_run_id": test_run_id}
        else:
            query = "SELECT * FROM test_steps ORDER BY created_at DESC LIMIT 50"
            params = {}
        
        result = db.execute(text(query), params)
        rows = result.fetchall()
        
        return {
            "query_type": "test_results",
            "test_run_id": test_run_id,
            "count": len(rows),
            "data": [dict(row._mapping) for row in rows]
        }
    
    def _get_agent_history(self, db, agent_name: Optional[str] = None) -> Dict[str, Any]:
        """Get agent execution history (if stored in database)"""
        # This would require a dedicated agent_executions table
        # For now, return mock data
        return {
            "query_type": "agent_history",
            "agent_name": agent_name,
            "message": "Agent history tracking not yet implemented in database",
            "data": []
        }
    
    def _get_performance_metrics(self, db, days: int = 7) -> Dict[str, Any]:
        """Get performance metrics"""
        query = """
        SELECT 
            DATE(created_at) as date,
            COUNT(*) as total_tests,
            SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as successful_tests,
            AVG(CASE WHEN status = 'completed' THEN 
                EXTRACT(EPOCH FROM (updated_at - created_at)) ELSE NULL END) as avg_duration
        FROM test_runs 
        WHERE created_at >= NOW() - INTERVAL ':days days'
        GROUP BY DATE(created_at)
        ORDER BY date DESC
        """
        
        result = db.execute(text(query), {"days": days})
        rows = result.fetchall()
        
        return {
            "query_type": "performance_metrics",
            "days": days,
            "count": len(rows),
            "data": [dict(row._mapping) for row in rows]
        }
