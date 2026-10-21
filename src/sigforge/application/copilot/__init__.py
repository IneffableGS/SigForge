"""Research copilot: an LLM tool loop over research-only, risk-tiered tools.

The copilot never authorizes, promotes or executes anything: its tools read
the hypothesis registry / draft store and write PENDING drafts only. Draft
approval stays human-only (``sf alpha approve``).
"""
