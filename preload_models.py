#!/usr/bin/env python3
"""
Preload AI models to avoid download delays during startup
"""
import os
import sys
import logging
from pathlib import Path

# Add the app directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

def preload_models():
    """Preload all required AI models"""
    print("Preloading AI models for faster startup...")
    
    try:
        from app.core.model_cache import get_shared_sentence_transformer
        
        # Preload the SentenceTransformer model
        print("Loading SentenceTransformer model: all-MiniLM-L6-v2")
        model = get_shared_sentence_transformer("all-MiniLM-L6-v2")
        print("SentenceTransformer model loaded successfully")
        
        # Test the model to ensure it's working
        test_embedding = model.encode("test sentence")
        print(f"Model test successful - embedding shape: {test_embedding.shape}")
        
        print("All models preloaded successfully!")
        print("Models are now cached locally and will load instantly on next startup")
        
    except Exception as e:
        print(f"Error preloading models: {e}")
        return False
    
    return True

if __name__ == "__main__":
    success = preload_models()
    sys.exit(0 if success else 1)
