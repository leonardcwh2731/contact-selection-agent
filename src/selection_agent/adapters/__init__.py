"""Adapters for the real tools used in production.

Mocks are the default. The real adapters read keys from the environment only and
are never called in tests (they take an injectable transport).
"""
