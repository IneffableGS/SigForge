"""Notification plane: horizontal observation and human interaction.

``event`` -> ``policy`` -> ``dedup`` -> ``dispatcher`` -> ``adapters`` ->
``delivery``. Notification never holds business authority: it observes, routes,
aggregates, deduplicates, renders, delivers and records delivery evidence only.

The legacy direct channels (``feishu_app`` / ``feishu``) stay in place while
producers migrate onto the dispatcher.
"""
