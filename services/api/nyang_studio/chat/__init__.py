"""Chat / dispatch layer: talk to a friend's AI directly (PLAN_CHAT_WORKSPACE.md, phase C1).

Hard rule (user, 2026-12-29): a model is called only on the user's own instruction or
approval. Every model-cost command carries a one-time ticket minted from a UserAction
that came from an HTTP request the user made. Nothing else can mint one.
"""
