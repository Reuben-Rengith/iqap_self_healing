from langchain_groq.chat_models import ChatGroq
from langgraph.graph.state import CompiledStateGraph
from abc import ABC, abstractmethod
from app.core.config import settings
from pydantic import BaseModel
from typing import Dict, List, Any, Optional, Union
from datetime import datetime
import json
import logging
import hashlib
import numpy as np
from dataclasses import dataclass, field

# Try to import vector storage dependencies
try:
    from sentence_transformers import SentenceTransformer
    from app.core.model_cache import get_shared_sentence_transformer
    VECTOR_SUPPORT = True
except ImportError:
    VECTOR_SUPPORT = False
    SentenceTransformer = None
    get_shared_sentence_transformer = None

logger = logging.getLogger(__name__)

@dataclass
class VectorMemoryStore:
    """Vector-based memory storage for semantic similarity search"""
    def __init__(self):
        self.embeddings: List[np.ndarray] = []
        self.memories: List[Dict[str, Any]] = []
        self.encoder = None
        
        if VECTOR_SUPPORT and get_shared_sentence_transformer:
            try:
                self.encoder = get_shared_sentence_transformer('all-MiniLM-L6-v2')
                logger.info("Vector memory initialized with shared sentence transformer")
            except Exception as e:
                logger.warning(f"Failed to initialize sentence transformer: {e}")
                self.encoder = None
    
    def add_memory(self, memory: Dict[str, Any]):
        """Add memory with vector embedding"""
        if not self.encoder:
            return
        
        # Create text representation of memory for embedding
        memory_text = self._memory_to_text(memory)
        
        try:
            embedding = self.encoder.encode(memory_text)
            self.embeddings.append(embedding)
            self.memories.append(memory)
            
            # Keep only last 500 memories to prevent memory bloat
            if len(self.memories) > 500:
                self.embeddings = self.embeddings[-500:]
                self.memories = self.memories[-500:]
                
        except Exception as e:
            logger.error(f"Error adding memory to vector store: {e}")
    
    def search_similar(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Search for similar memories using vector similarity"""
        if not self.encoder or not self.embeddings:
            return []
        
        try:
            query_embedding = self.encoder.encode(query)
            
            # Calculate cosine similarities
            similarities = []
            for i, memory_embedding in enumerate(self.embeddings):
                similarity = np.dot(query_embedding, memory_embedding) / (
                    np.linalg.norm(query_embedding) * np.linalg.norm(memory_embedding)
                )
                similarities.append((similarity, i))
            
            # Sort by similarity and return top results
            similarities.sort(reverse=True)
            results = []
            for similarity, idx in similarities[:limit]:
                if similarity > 0.3:  # Threshold for relevance
                    memory = self.memories[idx].copy()
                    memory["similarity_score"] = float(similarity)
                    results.append(memory)
            
            return results
            
        except Exception as e:
            logger.error(f"Error searching vector memories: {e}")
            return []
    
    def _memory_to_text(self, memory: Dict[str, Any]) -> str:
        """Convert memory dict to text for embedding"""
        text_parts = []
        for key, value in memory.items():
            if key != "timestamp":
                text_parts.append(f"{key}: {str(value)}")
        return " ".join(text_parts)

@dataclass
class AgentMemory:
    """Enhanced memory system for agents with vector storage"""
    short_term: Dict[str, Any] = field(default_factory=dict)
    long_term: List[Dict[str, Any]] = field(default_factory=list)
    working_memory: Dict[str, Any] = field(default_factory=dict)
    vector_store: VectorMemoryStore = field(default_factory=VectorMemoryStore)
    
    def store_short_term(self, key: str, value: Any):
        """Store information in short-term memory"""
        self.short_term[key] = {
            "value": value,
            "timestamp": datetime.now().isoformat()
        }
    
    def store_long_term(self, event: Dict[str, Any]):
        """Store important events in long-term memory with vector indexing"""
        event["timestamp"] = datetime.now().isoformat()
        event["memory_id"] = hashlib.md5(
            f"{event.get('action', '')}{datetime.now().isoformat()}".encode()
        ).hexdigest()[:8]
        
        self.long_term.append(event)
        
        # Also store in vector memory for semantic search
        self.vector_store.add_memory(event)
        
        # Keep only last 100 events in regular memory
        if len(self.long_term) > 100:
            self.long_term = self.long_term[-100:]
    
    def get_relevant_memories(self, query: str, limit: int = 5, use_vector_search: bool = True) -> List[Dict[str, Any]]:
        """Retrieve relevant memories using vector similarity or keyword matching"""
        if use_vector_search and VECTOR_SUPPORT:
            # Try vector search first
            vector_results = self.vector_store.search_similar(query, limit)
            if vector_results:
                return vector_results
        
        # Fallback to keyword matching
        relevant = []
        query_lower = query.lower()
        
        for memory in self.long_term:
            if any(query_lower in str(v).lower() for v in memory.values()):
                relevant.append(memory)
        
        return relevant[-limit:]
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get comprehensive memory statistics"""
        return {
            "short_term_items": len(self.short_term),
            "long_term_events": len(self.long_term),
            "working_memory_items": len(self.working_memory),
            "vector_memories": len(self.vector_store.memories) if self.vector_store else 0,
            "vector_support_enabled": VECTOR_SUPPORT,
            "total_memory_footprint": len(self.short_term) + len(self.long_term) + len(self.working_memory)
        }

@dataclass
class AgentTool:
    """Represents a tool that an agent can use"""
    name: str
    description: str
    function: callable
    parameters: Dict[str, Any] = field(default_factory=dict)
    
class AgentToolRegistry:
    """Registry for agent tools"""
    def __init__(self):
        self.tools: Dict[str, AgentTool] = {}
    
    def register_tool(self, tool: AgentTool):
        """Register a new tool"""
        self.tools[tool.name] = tool
        logger.info(f"Registered tool: {tool.name}")
    
    def get_tool(self, name: str) -> Optional[AgentTool]:
        """Get a tool by name"""
        return self.tools.get(name)
    
    def list_tools(self) -> List[str]:
        """List all available tools"""
        return list(self.tools.keys())

class BaseAgent(ABC):
    def __init__(self, config: dict):
        """Base class for all agents with modern agent capabilities."""
        self._config = config
        self._default_llm_instance = None
        
        # Modern agent capabilities
        self.memory = AgentMemory()
        self.tool_registry = AgentToolRegistry()
        self.performance_metrics = {
            "total_executions": 0,
            "successful_executions": 0,
            "average_execution_time": 0.0,
            "last_execution_time": None
        }
        self.reflection_history = []
        
        # Initialize default tools
        self._register_default_tools()

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name of the agent."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Description of the agent's purpose."""
        pass

    @property
    @abstractmethod
    def input_schema(self) -> type[BaseModel]:
        """Schema for agent's input."""
        pass

    @property
    @abstractmethod
    def output_schema(self) -> type[BaseModel]:
        """Schema for agent's output."""
        pass

    @abstractmethod
    def build_agent(self):
        """Constructs the agent with its nodes and logic. Must set self.model."""
        pass

    @property
    def model(self) -> CompiledStateGraph:
        """Ensures the agent's model is built before access."""
        if not hasattr(self, "_model"):
            self._model = self.build_agent()
        return self._model

    def _rebuild_model(self):
        """Internal method to rebuild the model and reset the cached property"""
        if hasattr(self, "_model"):
            delattr(self, "_model")

    @property
    def debug(self):
        if not hasattr(self, "_debug"):
            self._debug = False
        return self._debug

    @debug.setter
    def debug(self, value):
        self._debug = value

    @property
    def _default_llm(self):
        """
        Returns the appropriate LLM instance based on configuration.
        Supports multiple providers: Groq, OpenAI, Claude, Gemini
        """
        if self._default_llm_instance is None:
            self._default_llm_instance = self._initialize_llm()
        return self._default_llm_instance
    
    def _initialize_llm(self):
        """Initialize LLM based on agent configuration or global settings"""
        # Check if agent has specific LLM configuration
        agent_llm_provider = self._config.get('llm_provider', settings.LLM_PROVIDER)
        
        if agent_llm_provider.lower() == 'groq':
            return ChatGroq(
                model_name=settings.GROQ_MODEL,
                api_key=settings.GROQ_API_KEY,
                temperature=self._config.get('temperature', 0),
            )
        elif agent_llm_provider.lower() == 'openai':
            try:
                from langchain_openai import ChatOpenAI
                if not settings.OPENAI_API_KEY:
                    logger.warning("OPENAI_API_KEY not set, falling back to Groq")
                    return self._get_fallback_llm()
                return ChatOpenAI(
                    model_name=settings.OPENAI_MODEL,
                    api_key=settings.OPENAI_API_KEY,
                    temperature=self._config.get('temperature', 0),
                )
            except ImportError:
                logger.warning("OpenAI package not installed, falling back to Groq")
                return self._get_fallback_llm()
            except Exception as e:
                logger.error(f"Failed to initialize OpenAI: {e}, falling back to Groq")
                return self._get_fallback_llm()
        elif agent_llm_provider.lower() == 'claude':
            try:
                from langchain_anthropic import ChatAnthropic
                if not settings.CLAUDE_API_KEY:
                    logger.warning("CLAUDE_API_KEY not set, falling back to Groq")
                    return self._get_fallback_llm()
                return ChatAnthropic(
                    model_name=settings.CLAUDE_MODEL,
                    api_key=settings.CLAUDE_API_KEY,
                    temperature=self._config.get('temperature', 0),
                )
            except ImportError:
                logger.warning("Claude package not installed, falling back to Groq")
                return self._get_fallback_llm()
            except Exception as e:
                logger.error(f"Failed to initialize Claude: {e}, falling back to Groq")
                return self._get_fallback_llm()
        elif agent_llm_provider.lower() == 'gemini':
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
                if not settings.GEMINI_API_KEY:
                    logger.warning("GEMINI_API_KEY not set, falling back to Groq")
                    return self._get_fallback_llm()
                return ChatGoogleGenerativeAI(
                    model=settings.GEMINI_MODEL,
                    google_api_key=settings.GEMINI_API_KEY,
                    temperature=self._config.get('temperature', 0),
                )
            except ImportError:
                logger.warning("Gemini package not installed, falling back to Groq")
                return self._get_fallback_llm()
            except Exception as e:
                logger.error(f"Failed to initialize Gemini: {e}, falling back to Groq")
                return self._get_fallback_llm()
        else:
            # Default to Groq
            logger.warning(f"Unknown LLM provider '{agent_llm_provider}', falling back to Groq")
            return self._get_fallback_llm()
    
    def _get_fallback_llm(self):
        """Fallback LLM (Groq)"""
        return ChatGroq(
            model_name=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=0,
        )

    def visualize_graph(self, save_path: str):
        """Creates a visualization of the agent's computational graph."""
        from langchain_core.runnables.graph import (
            MermaidDrawMethod,
            CurveStyle,
            NodeStyles,
        )
        from PIL import Image
        import io

        image_bytes = self.model.get_graph(xray=True).draw_mermaid_png(
            curve_style=CurveStyle.LINEAR,
            node_colors=NodeStyles(first="#ffdfba", last="#baffc9", default="#fad7de"),
            wrap_label_n_words=9,
            output_file_path=None,
            draw_method=MermaidDrawMethod.PYPPETEER,
            background_color="white",
            padding=3,
        )
        image = Image.open(io.BytesIO(image_bytes))
        image.save(save_path)
    
    def _register_default_tools(self):
        """Register default tools available to all agents"""
        # Memory tools
        memory_tool = AgentTool(
            name="store_memory",
            description="Store information in agent memory",
            function=self._store_memory_tool
        )
        self.tool_registry.register_tool(memory_tool)
        
        recall_tool = AgentTool(
            name="recall_memory",
            description="Recall relevant information from memory",
            function=self._recall_memory_tool
        )
        self.tool_registry.register_tool(recall_tool)
        
        # Reflection tool
        reflection_tool = AgentTool(
            name="reflect",
            description="Reflect on recent performance and identify improvements",
            function=self._reflect_tool
        )
        self.tool_registry.register_tool(reflection_tool)
        
        # Register advanced tools
        self._register_advanced_tools()
    
    def _register_advanced_tools(self):
        """Register advanced tools for external service interaction"""
        try:
            from app.agents.tools.web_tools import WebScrapingTool, APICallTool
            from app.agents.tools.database_tools import DatabaseQueryTool
            from app.agents.tools.file_tools import FileOperationTool
            from app.agents.tools.analysis_tools import DataAnalysisTool, ReportGenerationTool
            
            # Web tools
            web_scraping = WebScrapingTool()
            self.tool_registry.register_tool(web_scraping)
            
            api_call = APICallTool()
            self.tool_registry.register_tool(api_call)
            
            # Database tools
            db_query = DatabaseQueryTool()
            self.tool_registry.register_tool(db_query)
            
            # File tools
            file_ops = FileOperationTool()
            self.tool_registry.register_tool(file_ops)
            
            # Analysis tools
            data_analysis = DataAnalysisTool()
            self.tool_registry.register_tool(data_analysis)
            
            report_gen = ReportGenerationTool()
            self.tool_registry.register_tool(report_gen)
            
            logger.info(f"Registered {len(self.tool_registry.list_tools())} tools for agent {self.name}")
            
        except ImportError as e:
            logger.warning(f"Some advanced tools not available: {e}")
        except Exception as e:
            logger.error(f"Error registering advanced tools: {e}")
    
    def _store_memory_tool(self, key: str, value: Any, memory_type: str = "short_term"):
        """Tool function to store information in memory"""
        if memory_type == "short_term":
            self.memory.store_short_term(key, value)
        elif memory_type == "long_term":
            self.memory.store_long_term({"key": key, "value": value})
        return f"Stored {key} in {memory_type} memory"
    
    def _recall_memory_tool(self, query: str, limit: int = 5):
        """Tool function to recall relevant memories"""
        memories = self.memory.get_relevant_memories(query, limit)
        return memories
    
    def _reflect_tool(self):
        """Tool function for self-reflection"""
        return self.reflect_on_performance()
    
    def reflect_on_performance(self) -> Dict[str, Any]:
        """Reflect on recent performance and identify areas for improvement"""
        reflection = {
            "timestamp": datetime.now().isoformat(),
            "performance_metrics": self.performance_metrics.copy(),
            "recent_memories": self.memory.long_term[-5:] if self.memory.long_term else [],
            "insights": [],
            "improvement_suggestions": []
        }
        
        # Analyze success rate
        if self.performance_metrics["total_executions"] > 0:
            success_rate = (self.performance_metrics["successful_executions"] / 
                          self.performance_metrics["total_executions"])
            
            if success_rate < 0.8:
                reflection["insights"].append("Success rate is below 80%")
                reflection["improvement_suggestions"].append(
                    "Review recent failures and adjust approach"
                )
            elif success_rate > 0.95:
                reflection["insights"].append("High success rate maintained")
        
        # Analyze execution time trends
        if self.performance_metrics["average_execution_time"] > 30.0:
            reflection["insights"].append("Execution time is above average")
            reflection["improvement_suggestions"].append(
                "Consider optimizing processing steps"
            )
        
        self.reflection_history.append(reflection)
        
        # Keep only last 10 reflections
        if len(self.reflection_history) > 10:
            self.reflection_history = self.reflection_history[-10:]
        
        logger.info(f"{self.name} completed self-reflection")
        return reflection
    
    def update_performance_metrics(self, execution_time: float, success: bool):
        """Update performance metrics after execution"""
        self.performance_metrics["total_executions"] += 1
        if success:
            self.performance_metrics["successful_executions"] += 1
        
        # Update average execution time
        current_avg = self.performance_metrics["average_execution_time"]
        total_execs = self.performance_metrics["total_executions"]
        
        self.performance_metrics["average_execution_time"] = (
            (current_avg * (total_execs - 1) + execution_time) / total_execs
        )
        self.performance_metrics["last_execution_time"] = execution_time
    
    def get_agent_status(self) -> Dict[str, Any]:
        """Get comprehensive agent status"""
        return {
            "name": self.name,
            "description": self.description,
            "performance_metrics": self.performance_metrics,
            "memory_stats": self.memory.get_memory_stats(),
            "available_tools": self.tool_registry.list_tools(),
            "reflection_count": len(self.reflection_history),
            "last_reflection": (self.reflection_history[-1]["timestamp"] 
                              if self.reflection_history else None),
            "llm_provider": self._config.get('llm_provider', settings.LLM_PROVIDER),
            "configuration": {
                "temperature": self._config.get('temperature', 0),
                "debug_mode": self.debug,
                "vector_memory_enabled": VECTOR_SUPPORT
            }
        }
    
    def use_tool(self, tool_name: str, **kwargs) -> Any:
        """Use a registered tool"""
        tool = self.tool_registry.get_tool(tool_name)
        if not tool:
            raise ValueError(f"Tool '{tool_name}' not found")
        
        try:
            result = tool.function(**kwargs)
            self.memory.store_long_term({
                "action": "tool_use",
                "tool": tool_name,
                "parameters": kwargs,
                "result": str(result)[:200]  # Truncate long results
            })
            return result
        except Exception as e:
            logger.error(f"Error using tool {tool_name}: {e}")
            raise
