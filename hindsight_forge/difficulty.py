"""How hard a task is for a model, from that model's blind attempts.

The reward of one attempt is the share of fail_to_pass tests it passes (0 if it breaks an existing
test), so attempts give partial credit. For RL with group-relative advantages (GRPO), a task teaches a
model only when its attempts score differently: a group of equal rewards has zero advantage.
"""

from statistics import mean


def label(average: float) -> str:
    """easy: every attempt scores 1.0; medium: at least half on average; hard: less; unsolved: 0."""
    if average >= 1.0:
        return "easy"
    if average >= 0.5:
        return "medium"
    return "hard" if average > 0 else "unsolved"


def summarize(rewards: list[float]) -> dict:
    """Average, spread and label of one model's rewards on one task."""
    if not rewards:
        return {}
    average = round(mean(rewards), 3)
    return {"rewards": rewards, "mean": average, "min": min(rewards), "max": max(rewards),
            "spread": round(max(rewards) - min(rewards), 3), "learnable": len(set(rewards)) > 1,
            "label": label(average)}


def target_summary(runs: list[dict], model: str, explorer: str) -> dict:
    """The target model's results; `self` when the target is the model that built the task."""
    summary = summarize([r["reward"] for r in runs if r.get("model") == model and r.get("reward") is not None])
    return {"model": model, "self": model == explorer, **summary} if summary else {}
