"""Versioned field and operator sets of the factor expression language (``expression.load_operator_set``).

A set is one module named ``v<N>.py`` with ``FIELDS``, ``FUNCTIONS`` and ``load_fields``. A set that an
entry of the factor library uses is never edited afterwards: its bytes are part of what a forward unit of
that entry locks. New fields or operators go into a new version.
"""
