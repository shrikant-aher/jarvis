import os
import httpx

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

PRIORITY_EMOJI = {"critical": "🔴", "medium": "🟠", "low": "🔵"}


async def notify_task(title: str, priority: str = "medium", due: str = "", project: str = "") -> None:
    """Send a task notification to Telegram with priority color. Fire-and-forget."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    emoji = PRIORITY_EMOJI.get(priority, "🔵")
    msg = f"{emoji} {title}"
    if project:
        msg += f"\nProject: {project}"
    if due:
        msg += f"\nDue: {due}"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": msg},
            )
    except Exception as e:
        print(f"[Telegram] notify_task error: {e}")


async def send_morning_briefing(tasks: list, events: list) -> None:
    """Send morning briefing with today's events + open tasks."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    lines = ["☀️ Morning Briefing\n"]
    if events:
        lines.append("📅 Calendar:")
        for e in events[:5]:
            lines.append(f"  • {e.get('start', '')} — {e.get('title', '')}")
        lines.append("")
    if tasks:
        lines.append("📋 Open Tasks:")
        for t in tasks:
            emoji = PRIORITY_EMOJI.get(t.get("priority", "medium"), "🔵")
            lines.append(f"  {emoji} {t.get('title', '')}")
    else:
        lines.append("✅ No open tasks!")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": "\n".join(lines)},
            )
    except Exception as e:
        print(f"[Telegram] briefing error: {e}")
