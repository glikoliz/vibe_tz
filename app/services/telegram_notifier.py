import httpx
import logging
from app.config import settings
from app.models import Issue

logger = logging.getLogger(__name__)


async def send_telegram_notification(
    issue: Issue, app_base_url: str = "http://localhost:8000", airtable_url: str = None
) -> bool:
    token = settings.TELEGRAM_BOT_TOKEN
    chat_id = settings.TELEGRAM_CHAT_ID

    if not token or not chat_id:
        logger.warning(
            "Telegram Bot token or Chat ID not configured. Skipping notification."
        )
        return False

    try:
        geo = issue.geo
        # Construct message
        msg_lines = [
            "🔥 *Новый выпуск мониторинга инфоповодов!*",
            f"📍 *GEO:* {geo.country.upper()}",
            f"📅 *Период:* {issue.period_start} — {issue.period_end}",
            f"👤 *Ответственный:* {issue.responsible_lead}",
            "",
            "🚀 *Топ-5 идей для тестов:*",
        ]

        # Extract top 5 angles
        top_angles = []
        for ir in issue.info_reasons:
            for angle in ir.angles:
                if angle.is_top5:
                    top_angles.append(angle)

        top_angles = sorted(top_angles, key=lambda x: x.idea_number)[:5]

        for idx, angle in enumerate(top_angles):
            msg_lines.append(
                f"*{idx + 1}. Идея #{angle.idea_number} (Приоритет: {angle.test_priority})*"
            )
            msg_lines.append(f"  • _Угол:_ {angle.formulation[:120]}...")
            msg_lines.append(f"  • _Оффер:_ {angle.offer_connection}")
            msg_lines.append(f"  • _Триггер:_ {angle.info_reason.emotional_trigger}")
            msg_lines.append("")

        report_url = f"{app_base_url}/issue/{issue.id}"
        msg_lines.append(f"🔗 [Открыть полный отчет на дашборде]({report_url})")
        if airtable_url:
            msg_lines.append(f"📊 [Открыть базу в Airtable]({airtable_url})")

        message_text = "\n".join(msg_lines)

        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": message_text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": False,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, timeout=10.0)
            if response.status_code == 200:
                logger.info(f"Telegram notification sent for Issue #{issue.id}")
                return True
            else:
                logger.error(
                    f"Failed to send TG notification: {response.status_code} - {response.text}"
                )
                return False
    except Exception as e:
        logger.error(f"Error sending Telegram notification: {str(e)}")
        return False
