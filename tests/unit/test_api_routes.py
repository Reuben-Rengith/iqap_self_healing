"""
Unit Tests for API Routes

Tests all API endpoints with mocked dependencies.
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime, UTC

# Import FastAPI app
from app.main import app, include_all_routers
from app.core.database import get_db
from app.models.models import (
    Base, TestRun, TestStep, Screenshot, TestSuite, 
    VisualBaseline, VisualRegression, VisualAnomaly, VisualRegressionConfig,
    SeleniumTestCase, ExecutionLog, RootCauseAnalysis, RCAEvidence, RCAInsight,
    suite_test_runs  # Import association table
)

# Test database setup
# Use file-based SQLite for testing to avoid in-memory connection isolation issues
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_db.sqlite"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override database dependency"""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


# Override database dependency
app.dependency_overrides[get_db] = override_get_db

# Register all routes (normally done during lifespan, but TestClient doesn't trigger lifespan)
include_all_routers()

# Create test client
client = TestClient(app)


@pytest.fixture(scope="function", autouse=True)
def setup_database():
    """Create tables before each test and drop after"""
    import os
    import time
    
    # Clean up any existing test database
    if os.path.exists("./test_db.sqlite"):
        try:
            os.remove("./test_db.sqlite")
        except PermissionError:
            time.sleep(0.1)  # Wait a bit for connections to close
            os.remove("./test_db.sqlite")
    
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    
    # Close all connections and dispose engine
    engine.dispose()
    
    # Clean up test database after tests
    if os.path.exists("./test_db.sqlite"):
        try:
            os.remove("./test_db.sqlite")
        except PermissionError:
            pass  # File will be cleaned up on next test run


class TestHealthEndpoints:
    """Test health check endpoints"""
    
    def test_health_check(self):
        """Test basic health endpoint"""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "iQAP"
        assert "version" in data
    
    def test_liveness_check(self):
        """Test liveness endpoint"""
        response = client.get("/health/live")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "alive"
        assert data["service"] == "iQAP"
    
    def test_readiness_check(self):
        """Test readiness endpoint"""
        response = client.get("/health/ready")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"
        assert "checks" in data
        assert data["checks"]["database"] is True


class TestTestRunsEndpoints:
    """Test test runs API endpoints"""
    
    def test_create_test_run(self):
        """Test creating a new test run"""
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Click the login button",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False
        }
        
        response = client.post("/api/test-runs", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["target_url"] == payload["target_url"]
        assert data["status"] == "pending"
        assert "id" in data
        assert "created_at" in data
    
    def test_get_test_run_by_id(self):
        """Test retrieving a test run by ID"""
        # First create a test run
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]
        
        # Get the test run
        response = client.get(f"/api/test-runs/{test_run_id}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == test_run_id
        assert data["target_url"] == payload["target_url"]
    
    def test_get_nonexistent_test_run(self):
        """Test getting a non-existent test run returns 404"""
        response = client.get("/api/test-runs/99999")
        
        assert response.status_code == 404
    
    def test_list_test_runs(self):
        """Test listing all test runs"""
        # Create some test runs
        for i in range(3):
            payload = {
                "target_url": f"https://example{i}.com",
                "natural_language_prompt": f"Test {i}",
                "automation_framework": "playwright",
                "browser_type": "chromium",
                "test_source": "prompt",
                "enable_visual_regression": False
            }
            client.post("/api/test-runs", json=payload)
        
        response = client.get("/api/test-runs")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 3
        assert all("id" in run for run in data)
    
    def test_update_test_run_status(self):
        """Test updating test run status"""
        # Create a test run
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]
        
        # Update status
        update_payload = {"status": "running"}
        response = client.put(f"/api/test-runs/{test_run_id}", json=update_payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "running"
    
    def test_delete_test_run(self):
        """Test deleting a test run"""
        # Create a test run
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]
        
        # Delete it
        response = client.delete(f"/api/test-runs/{test_run_id}")
        
        assert response.status_code == 200
        
        # Verify it's gone
        get_response = client.get(f"/api/test-runs/{test_run_id}")
        assert get_response.status_code == 404

    def test_delete_test_run_with_rca_and_screenshot(self):
        """Bulk delete must remove runs with RCA insights and screenshots without ORM load."""
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False,
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]

        db = TestingSessionLocal()
        try:
            step = TestStep(
                test_run_id=test_run_id,
                step_number=1,
                action="click",
                description="Step 1",
                status="failed",
            )
            db.add(step)
            db.flush()
            db.add(
                Screenshot(
                    test_run_id=test_run_id,
                    test_step_id=step.id,
                    base64_data=b"x" * 1024,
                    capture_type="step",
                )
            )
            rca = RootCauseAnalysis(test_run_id=test_run_id, status="completed")
            db.add(rca)
            db.flush()
            db.add(
                RCAInsight(
                    rca_id=rca.id,
                    insight_type="root_cause",
                    title="Failure",
                    description="Step failed",
                )
            )
            db.commit()
        finally:
            db.close()

        response = client.delete(f"/api/test-runs/{test_run_id}")
        assert response.status_code == 200
        assert client.get(f"/api/test-runs/{test_run_id}").status_code == 404

    def test_delete_test_run_with_rca_insights(self):
        """Deleting a test run must cascade-delete RCA insights (not null rca_id)."""
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False,
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]

        db = TestingSessionLocal()
        try:
            rca = RootCauseAnalysis(test_run_id=test_run_id, status="completed")
            db.add(rca)
            db.flush()
            db.add(
                RCAInsight(
                    rca_id=rca.id,
                    insight_type="root_cause",
                    title="Missing element",
                    description="Element not found on page",
                )
            )
            db.commit()
        finally:
            db.close()

        response = client.delete(f"/api/test-runs/{test_run_id}")
        assert response.status_code == 200

        db = TestingSessionLocal()
        try:
            assert db.query(RootCauseAnalysis).filter(
                RootCauseAnalysis.test_run_id == test_run_id
            ).count() == 0
            assert db.query(RCAInsight).count() == 0
        finally:
            db.close()

    def test_delete_test_step_returns_renumbered_steps(self):
        """Deleting a step renumbers siblings and returns updated steps in one response."""
        payload = {
            "target_url": "https://example.com",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False,
        }
        create_response = client.post("/api/test-runs", json=payload)
        test_run_id = create_response.json()["id"]

        db = TestingSessionLocal()
        step_ids = []
        try:
            for i in range(1, 4):
                step = TestStep(
                    test_run_id=test_run_id,
                    step_number=i,
                    action="click",
                    description=f"Step {i}",
                    status="pending",
                )
                db.add(step)
                db.flush()
                step_ids.append(step.id)
            db.commit()
        finally:
            db.close()

        response = client.delete(f"/api/test-runs/{test_run_id}/steps/{step_ids[1]}")
        assert response.status_code == 200
        data = response.json()
        assert "steps" in data
        assert len(data["steps"]) == 2
        assert [s["step_number"] for s in data["steps"]] == [1, 2]


class TestTestSuitesEndpoints:
    """Test test suites API endpoints"""
    
    def test_create_test_suite(self):
        """Test creating a new test suite"""
        payload = {
            "name": "Login Flow Test",
            "description": "Tests the complete login workflow",
            "suite_type": "workflow",
            "category": "authentication",
            "tags": ["login", "auth"],
            "target_url_pattern": "https://example.com/*",
            "natural_language_prompt": "Test login functionality",
            "is_public": True
        }
        
        response = client.post("/api/test-suites", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == payload["name"]
        assert data["suite_type"] == payload["suite_type"]
        assert "id" in data
    
    def test_list_test_suites(self):
        """Test listing test suites"""
        # Create a few test suites
        for i in range(3):
            payload = {
                "name": f"Test Suite {i}",
                "description": f"Description {i}",
                "suite_type": "workflow",
                "category": "general",
                "tags": [f"tag{i}"],
                "target_url_pattern": f"https://example{i}.com/*",
                "natural_language_prompt": f"Test prompt {i}",
                "is_public": True
            }
            client.post("/api/test-suites", json=payload)
        
        response = client.get("/api/test-suites")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 3
    
    @pytest.mark.skip(reason="GET /test-suites/{id} endpoint not yet implemented")
    def test_get_test_suite_by_id(self):
        """Test getting a specific test suite"""
        # Note: Endpoint not implemented yet
        pass
    
    @pytest.mark.skip(reason="PUT /test-suites/{id} endpoint not yet implemented")
    def test_update_test_suite(self):
        """Test updating a test suite"""
        # Note: Endpoint not implemented yet
        pass
    
    @pytest.mark.skip(reason="DELETE /test-suites/{id} endpoint not yet implemented")
    def test_delete_test_suite(self):
        """Test deleting a test suite"""
        # Note: Endpoint not implemented yet
        pass
    
    def test_filter_test_suites_by_category(self):
        """Test filtering test suites by category"""
        # Create suites with different categories
        categories = ["authentication", "forms", "navigation"]
        for i, category in enumerate(categories):
            payload = {
                "name": f"Suite {i}",
                "description": f"Description {i}",
                "suite_type": "workflow",
                "category": category,
                "tags": [f"tag{i}"],
                "target_url_pattern": "https://example.com/*",
                "natural_language_prompt": f"Test {category}",
                "is_public": True
            }
            client.post("/api/test-suites", json=payload)
        
        # Filter by category
        response = client.get("/api/test-suites?category=authentication")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
        assert all(suite["category"] == "authentication" for suite in data)
    
    def test_search_test_suites(self):
        """Test searching test suites"""
        # Create suites with searchable names
        payload = {
            "name": "Unique Login Test",
            "description": "Tests login",
            "suite_type": "workflow",
            "category": "authentication",
            "tags": ["login"],
            "target_url_pattern": "https://example.com/*",
            "natural_language_prompt": "Test login functionality",
            "is_public": True
        }
        client.post("/api/test-suites", json=payload)
        
        # Search for it
        response = client.get("/api/test-suites?search=Unique")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
        assert any("Unique" in suite["name"] for suite in data)


class TestVisualRegressionEndpoints:
    """Test visual regression API endpoints"""
    
    def test_get_configurations_empty(self):
        """Test getting visual regression configurations when none exist"""
        response = client.get("/api/visual-regression/configs")
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_get_baselines_empty(self):
        """Test getting baselines when none exist"""
        response = client.get("/api/visual-regression/baselines")
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestTestRunExecution:
    """Test test run execution endpoints"""
    
    @pytest.mark.skip(reason="Execute endpoint requires additional configuration/mocking")
    def test_start_test_run_execution(self):
        """Test starting test run execution"""
        # Note: Execution tests need proper mocking of async background tasks
        pass
    
    @pytest.mark.skip(reason="Stop endpoint not yet implemented")
    def test_stop_test_run_execution(self, mock_executor):
        """Test stopping test run execution"""
        # Note: /stop endpoint not implemented yet
        # This test is skipped until the endpoint is added
        pass


class TestValidation:
    """Test input validation"""
    
    def test_create_test_run_missing_required_fields(self):
        """Test creating test run with missing required fields"""
        payload = {
            # Missing target_url and other required fields
            "natural_language_prompt": "Test"
        }
        
        response = client.post("/api/test-runs", json=payload)
        
        assert response.status_code == 422  # Unprocessable Entity
    
    def test_create_test_run_invalid_url(self):
        """Test creating test run with invalid URL"""
        payload = {
            "target_url": "not-a-valid-url",
            "natural_language_prompt": "Test",
            "automation_framework": "playwright",
            "browser_type": "chromium",
            "test_source": "prompt",
            "enable_visual_regression": False
        }
        
        response = client.post("/api/test-runs", json=payload)
        
        # Should either validate and reject or accept and handle gracefully
        assert response.status_code in [200, 422]
    
    def test_create_test_suite_missing_name(self):
        """Test creating test suite without name"""
        payload = {
            # Missing name
            "description": "Description",
            "suite_type": "workflow",
            "category": "general",
            "tags": ["test"],
            "target_url_pattern": "https://example.com/*",
            "is_public": True
        }
        
        response = client.post("/api/test-suites", json=payload)
        
        assert response.status_code == 422


class TestPagination:
    """Test pagination endpoints"""
    
    def test_list_test_runs_with_pagination(self):
        """Test listing test runs with pagination"""
        # Create multiple test runs
        for i in range(15):
            payload = {
                "target_url": f"https://example{i}.com",
                "natural_language_prompt": f"Test {i}",
                "automation_framework": "playwright",
                "browser_type": "chromium",
                "test_source": "prompt",
                "enable_visual_regression": False
            }
            client.post("/api/test-runs", json=payload)
        
        # Test pagination
        response = client.get("/api/test-runs?skip=0&limit=10")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 10
        
        # Get next page
        response2 = client.get("/api/test-runs?skip=10&limit=10")
        assert response2.status_code == 200
        data2 = response2.json()
        assert len(data2) >= 5


# Pytest configuration
if __name__ == "__main__":
    pytest.main([__file__, "-v"])

