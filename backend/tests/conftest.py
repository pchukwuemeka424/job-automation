"""Test fixtures. Uses mongomock-style isolation where possible; many tests are unit-level."""

import os

# Ensure test env before imports
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-tests")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key")
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "careeros_test")
os.environ.setdefault("OPENROUTER_API_KEY", "")
