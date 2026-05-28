import asyncio
import logging
import httpx
import json

from app.config import settings
from app.database import SessionLocal
from app.models import Geo
from app.services.news_collector import collect_news
from app.services.llm_pipeline import run_full_pipeline

logger = logging.getLogger(__name__)


# Inline Keyboard Helper
def make_inline_keyboard(buttons):
    # buttons is a list of lists of dicts: [[{"text": "Text", "callback_data": "data"}]]
    return json.dumps({"inline_keyboard": buttons})


class TelegramBot:
    def __init__(self):
        self.token = settings.TELEGRAM_BOT_TOKEN
        self.api_url = f"https://api.telegram.org/bot{self.token}"
        self.offset = 0
        self.is_running = False

    async def send_message(
        self, chat_id: int, text: str, reply_markup: str = None
    ) -> bool:
        url = f"{self.api_url}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown",
            "disable_web_page_preview": False,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json=payload, timeout=10.0)
                return response.status_code == 200
        except Exception as e:
            logger.error(f"TelegramBot send_message error: {str(e)}")
            return False

    async def answer_callback_query(
        self, callback_query_id: str, text: str = None
    ) -> bool:
        url = f"{self.api_url}/answerCallbackQuery"
        payload = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json=payload, timeout=5.0)
                return response.status_code == 200
        except Exception as e:
            logger.error(f"TelegramBot answer_callback error: {str(e)}")
            return False

    async def handle_update(self, update: dict):
        # 1. Handle regular text messages
        if "message" in update:
            msg = update["message"]
            chat_id = msg["chat"]["id"]
            text = msg.get("text", "").strip()

            if not text:
                return

            if text == "/start" or text == "/help":
                welcome = (
                    "🌌 *Добро пожаловать в AI GEO News Monitor Bot!*\n\n"
                    "Этот бот позволяет управлять мониторингом инфоповодов прямо из Telegram.\n\n"
                    "📋 *Доступные команды:*\n"
                    "/geos - Список доступных стран (GEO)\n"
                    "/generate `ID` - Запустить сбор новостей и ИИ-генерацию для GEO\n"
                    "/help - Показать это меню"
                )
                await self.send_message(chat_id, welcome)
                await self.send_geos_keyboard(chat_id)

            elif text == "/geos" or text == "/list":
                await self.send_geos_keyboard(chat_id)

            elif text.startswith("/generate ") or text.startswith("/gen "):
                parts = text.split()
                if len(parts) < 2:
                    await self.send_message(
                        chat_id, "⚠️ Укажите ID страны. Пример: `/generate 1`"
                    )
                    return
                geo_id_str = parts[1]
                try:
                    geo_id = int(geo_id_str)
                    await self.process_generation(chat_id, geo_id)
                except ValueError:
                    await self.send_message(chat_id, "⚠️ ID должен быть числом.")

            else:
                await self.send_message(
                    chat_id,
                    "❓ Неизвестная команда. Используйте /geos для выбора GEO или /help для справки.",
                )

        # 2. Handle button clicks (inline keyboards)
        elif "callback_query" in update:
            cb = update["callback_query"]
            chat_id = cb["message"]["chat"]["id"]
            cb_id = cb["id"]
            data = cb.get("data", "")

            if data.startswith("gen:"):
                geo_id = int(data.split(":")[1])
                await self.answer_callback_query(cb_id, "Запуск генерации...")
                # We do this asynchronously to not block the polling loop
                asyncio.create_task(self.process_generation(chat_id, geo_id))
            elif data == "list_geos":
                await self.answer_callback_query(cb_id)
                await self.send_geos_keyboard(chat_id)

    async def send_geos_keyboard(self, chat_id: int):
        db = SessionLocal()
        try:
            geos = db.query(Geo).filter(Geo.is_active).all()
            if not geos:
                await self.send_message(
                    chat_id, "⚠️ Список GEO пуст. Добавьте GEO через веб-панель."
                )
                return

            buttons = []
            msg_text = "🌍 *Доступные GEO для анализа:*\n\n"
            for g in geos:
                msg_text += f"• *[{g.id}] {g.country}* (язык: {g.language.upper()})\n"
                # Add a button for each Geo
                buttons.append(
                    [
                        {
                            "text": f"🚀 Генерировать {g.country}",
                            "callback_data": f"gen:{g.id}",
                        }
                    ]
                )

            msg_text += "\nНажмите на кнопку ниже, чтобы запустить сбор новостей и генерацию промо."

            await self.send_message(
                chat_id, msg_text, reply_markup=make_inline_keyboard(buttons)
            )
        finally:
            db.close()

    async def process_generation(self, chat_id: int, geo_id: int):
        await self.send_message(
            chat_id,
            f"⏳ *Начинаем сбор новостей и запуск ИИ для GEO #{geo_id}...* Это может занять около 30-60 секунд.",
        )

        db = SessionLocal()
        try:
            geo = db.query(Geo).filter(Geo.id == geo_id).first()
            if not geo:
                await self.send_message(chat_id, f"❌ GEO с ID {geo_id} не найдено.")
                return

            # Collect
            try:
                rss_list = json.loads(geo.rss_sources)
            except Exception:
                rss_list = []

            raw_articles = await collect_news(
                geo.country, custom_rss_list=rss_list, limit=15
            )

            if not raw_articles:
                await self.send_message(
                    chat_id,
                    f"⚠️ Не удалось собрать свежие новости для {geo.country}. Запуск пайплайна с демонстрационными новостями.",
                )

            # Run pipeline
            issue = await run_full_pipeline(
                db, geo_id, responsible_lead="Telegram Bot", raw_articles=raw_articles
            )

            # Sync to Airtable
            from app.services.airtable_sync import sync_issue_to_airtable
            airtable_url = await sync_issue_to_airtable(issue)

            # Format report summary
            msg_lines = [
                f"✅ *Выпуск #{issue.id} успешно создан!*",
                f"📍 *GEO:* {geo.country.upper()}",
                f"📅 *Период новостей:* {issue.period_start} — {issue.period_end}",
                "",
                "🌟 *Топ-3 приоритетных идеи:*",
            ]

            # Get top 3 angles
            top_angles = []
            for ir in issue.info_reasons:
                for angle in ir.angles:
                    if angle.is_top5:
                        top_angles.append(angle)

            top_angles = sorted(top_angles, key=lambda x: x.idea_number)[:3]
            for idx, angle in enumerate(top_angles):
                msg_lines.append(
                    f"*{idx + 1}. Идея #{angle.idea_number} (Приоритет: {angle.test_priority})*"
                )
                msg_lines.append(f"  • _Угол:_ {angle.formulation[:120]}...")
                msg_lines.append(f"  • _Оффер:_ {angle.offer_connection}")
                msg_lines.append("")

            app_url = settings.APP_URL
            msg_lines.append(
                f"🔗 [Открыть полный отчет на дашборде]({app_url}/issue/{issue.id})"
            )
            if airtable_url:
                msg_lines.append(
                    f"📊 [Открыть базу в Airtable]({airtable_url})"
                )

            await self.send_message(chat_id, "\n".join(msg_lines))

        except Exception as e:
            logger.error(f"process_generation Telegram error: {str(e)}")
            await self.send_message(
                chat_id, f"❌ Произошла ошибка во время генерации: `{str(e)}`"
            )
        finally:
            db.close()

    async def start_polling(self):
        if not self.token:
            logger.warning("Telegram Bot Token is not configured. Polling not started.")
            return

        self.is_running = True
        logger.info("Telegram Bot polling started...")

        async with httpx.AsyncClient() as client:
            while self.is_running:
                try:
                    url = f"{self.api_url}/getUpdates"
                    params = {"offset": self.offset, "timeout": 20}
                    response = await client.get(url, params=params, timeout=25.0)

                    if response.status_code == 200:
                        data = response.json()
                        if data.get("ok") and data.get("result"):
                            updates = data["result"]
                            for update in updates:
                                self.offset = update["update_id"] + 1
                                # Handle each update in background
                                asyncio.create_task(self.handle_update(update))
                    elif response.status_code == 401:
                        logger.error(
                            "Telegram Bot Token is invalid (401 Unauthorized). Stopping bot."
                        )
                        self.is_running = False
                        break
                except httpx.RequestError:
                    # Network hiccup, just retry
                    await asyncio.sleep(2)
                except Exception as e:
                    logger.error(f"Telegram Bot polling error: {str(e)}")
                    await asyncio.sleep(5)

    def stop(self):
        self.is_running = False
