"""Minet learning and innovation engagement engine.

    settings         admin-configurable behaviour, with coded defaults
    clock            server <-> employee local time, quiet hours, send windows
    events           derived, idempotent activity log built from LMS / idea records
    streaks          streaks, weekly goals, activity calendar
    recommendations  hybrid weighted recommender with explanations and feedback
    rules            the nudge rule catalogue (triggers, wording, channels, cooldowns)
    notifications    in-app notifications + email scheduling with caps and dedupe
    email            delivery provider abstraction (log | smtp | disabled)
    ai               optional, cached AI phrasing grounded in non-personal facts
    tick             the scheduled job the existing worker runs
    analytics        aggregate effectiveness metrics for administrators

Everything is deterministic and works with no AI provider configured.
"""
