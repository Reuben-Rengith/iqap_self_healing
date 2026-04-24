"""
Shared model cache to avoid downloading the same AI models multiple times
"""
import logging
import os
from typing import Optional
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Global cache for shared models
_shared_models = {}

def get_shared_sentence_transformer(model_name: str = "all-MiniLM-L6-v2") -> SentenceTransformer:
    """
    Get a shared SentenceTransformer model instance.
    Downloads the model only once and reuses it across all agents.
    Uses local cache directory to persist models between restarts.
    """
    global _shared_models
    
    if model_name not in _shared_models:
        logger.info(f"Loading SentenceTransformer model: {model_name}")
        try:
            # Set cache directory to persist models between restarts
            cache_dir = os.path.join(os.getcwd(), "models_cache")
            os.makedirs(cache_dir, exist_ok=True)
            
            # Load model with local cache
            _shared_models[model_name] = SentenceTransformer(
                model_name,
                cache_folder=cache_dir
            )
            logger.info(f"Successfully loaded and cached SentenceTransformer model: {model_name}")
        except Exception as e:
            logger.error(f"Failed to load SentenceTransformer model {model_name}: {e}")
            raise
    else:
        logger.info(f"Using cached SentenceTransformer model: {model_name}")
    
    return _shared_models[model_name]

def clear_model_cache():
    """Clear the model cache (useful for testing or memory management)"""
    global _shared_models
    _shared_models.clear()
    logger.info("Model cache cleared")

def get_cache_info():
    """Get information about cached models"""
    return {
        "cached_models": list(_shared_models.keys()),
        "cache_size": len(_shared_models)
    }
