"""Интеграционные тесты сценариев с поддельными Telegram-объектами."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import handlers
from db import Database


class FakeBot:
    def __init__(self):
        self.messages: dict[int, FakeMessage] = {}
        self.sent: list[FakeMessage] = []
        self.next_id = 1000

    def register(self, message: FakeMessage) -> None:
        self.messages[message.message_id] = message

    async def send_message(self, chat_id, text, **kwargs):
        message = FakeMessage(self, self.next_id, text, chat_id=chat_id)
        self.next_id += 1
        self.register(message)
        self.sent.append(message)
        return message

    async def edit_message_text(self, chat_id, message_id, text, **kwargs):
        message = self.messages[message_id]
        message.text = text
        message.reply_markup = kwargs.get("reply_markup")
        return message


class FakeMessage:
    def __init__(self, bot: FakeBot, message_id: int, text: str, chat_id: int = 1):
        self.bot = bot
        self.message_id = message_id
        self.text = text
        self.chat_id = chat_id
        self.reply_markup = None
        self.bot.register(self)

    async def reply_text(self, text, **kwargs):
        return await self.bot.send_message(self.chat_id, text, **kwargs)


class FakeQuery:
    def __init__(self, bot: FakeBot, message: FakeMessage, data: str):
        self.bot = bot
        self.message = message
        self.data = data

    async def answer(self, *args, **kwargs):
        return None

    async def edit_message_text(self, text, **kwargs):
        self.message.text = text
        self.message.reply_markup = kwargs.get("reply_markup")
        return self.message


class FakeUpdate:
    def __init__(self, user, chat, message=None, callback_query=None):
        self.effective_user = user
        self.effective_chat = chat
        self.message = message
        self.callback_query = callback_query

    @property
    def effective_message(self):
        if self.callback_query:
            return self.callback_query.message
        return self.message


class FakeContext:
    def __init__(self, bot: FakeBot, db: Database):
        self.bot = bot
        self.bot_data = {"db": db}
        self.user_data: dict = {}
        self.args: list[str] = []


class FlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "flow.sqlite3")
        self.bot = FakeBot()
        self.user = SimpleNamespace(id=77, username="flow", first_name="Андрей")
        self.chat = SimpleNamespace(id=77)
        self.context = FakeContext(self.bot, self.db)
        self.menu = FakeMessage(self.bot, 1, "меню")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    async def click(self, data: str, message: FakeMessage | None = None) -> str:
        target = message or self.menu
        query = FakeQuery(self.bot, target, data)
        update = FakeUpdate(self.user, self.chat, callback_query=query)
        await handlers.on_callback(update, self.context)
        return target.text

    async def send_text(self, text: str) -> str:
        message = FakeMessage(self.bot, 500, text)
        update = FakeUpdate(self.user, self.chat, message=message)
        await handlers.on_text(update, self.context)
        return self.bot.sent[-1].text if self.bot.sent else ""

    async def test_learn_session_flow(self):
        text = await self.click("menu:learn")
        self.assertIn("Учить слова", text)
        text = await self.click("learn:A1")
        self.assertIn("1 /", text)
        self.assertEqual(self.context.user_data["session"]["type"], "learn")

        total = len(self.context.user_data["session"]["cards"])
        for _ in range(total):
            reveal = await self.click("card:reveal")
            self.assertIn("Проверь себя", reveal)
            await self.click("rate:2")

        self.assertNotIn("session", self.context.user_data)
        summary = self.menu.text
        self.assertIn("Сессия завершена", summary)
        self.assertEqual(self.db.get_today_stats(77)["reviews"], total)

    async def test_quiz_flow(self):
        await self.click("menu:quiz")
        text = await self.click("quiz:A1")
        self.assertIn("Тест", text)
        session = self.context.user_data["session"]
        total = len(session["questions"])
        for _ in range(total):
            await self.click("quizans:0")
            await self.click("quiz:next")
        self.assertNotIn("session", self.context.user_data)
        self.assertIn("Тест завершён", self.menu.text)

    async def test_add_custom_word_and_duplicate(self):
        await self.click("menu:add")
        self.assertEqual(self.context.user_data["add"]["state"], "word")

        with patch(
            "handlers.translate.translate_german", new=AsyncMock(return_value="океан")
        ):
            await self.send_text("der Ozean")

        add = self.context.user_data["add"]
        self.assertEqual(add["state"], "confirm")
        self.assertEqual(add["ru"], "океан")
        self.assertIn("Проверь слово", self.bot.messages[add["ui_message_id"]].text)

        await self.click("add:ok")
        self.assertEqual(self.context.user_data["add"]["state"], "level")
        await self.click("add:level:A1")
        self.assertEqual(self.context.user_data["add"]["state"], "example")
        await self.click("add:skip")

        self.assertNotIn("add", self.context.user_data)
        self.assertEqual(self.db.count_custom_words(77), 1)
        self.assertIn("Слово добавлено", self.menu.text)

        with patch(
            "handlers.translate.translate_german", new=AsyncMock(return_value="океан")
        ):
            duplicate_text = await self.send_text("der Ozean")
        self.assertIn("уже есть", duplicate_text)
        self.assertEqual(self.db.count_custom_words(77), 1)

    async def test_settings_and_my_words(self):
        await self.click("menu:settings")
        await self.click("settings:goal:30")
        self.assertEqual(self.db.get_user(77)["daily_goal"], 30)
        await self.click("settings:new:10")
        self.assertEqual(self.db.get_user(77)["new_limit"], 10)
        await self.click("settings:dir:de_ru")
        self.assertEqual(self.db.get_user(77)["direction"], "de_ru")
        await self.click("settings:rem:20:00")
        self.assertEqual(self.db.get_user(77)["reminder_time"], "20:00")

        word = self.db.add_custom_word(77, "A1", "der Ozean", "океан")
        await self.click("menu:mywords")
        self.assertIn("der Ozean", self.menu.text)
        await self.click(f"mywords:del:{word['id']}")
        self.assertIn("Удалить слово", self.menu.text)
        await self.click(f"mywords:delok:{word['id']}")
        self.assertEqual(self.db.count_custom_words(77), 0)
        self.assertIn("Слово удалено", self.menu.text)


if __name__ == "__main__":
    unittest.main()
