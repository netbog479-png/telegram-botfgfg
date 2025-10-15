import logging
import re
import json
import os
import html
from aiogram import Bot, Dispatcher, executor, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

# ====== Настройки ======
TOKEN = "7772460787:AAF9opLi6xaOarBBi52dYUH3QDkCT9Ci7Z4"
ADMIN_ID = 8034376270
BANNED_FILE = "banned.json"
USERS_FILE = "users.json"  # Файл для хранения ID пользователей

logging.basicConfig(level=logging.INFO)

bot = Bot(token=TOKEN)
dp = Dispatcher(bot)

# ====== Бан-лист ======
if os.path.exists(BANNED_FILE):
    with open(BANNED_FILE, "r", encoding="utf-8") as f:
        banned_users = set(json.load(f))
else:
    banned_users = set()

# ====== Список пользователей ======
if os.path.exists(USERS_FILE):
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        user_ids = set(json.load(f))
else:
    user_ids = set()

def save_banlist():
    with open(BANNED_FILE, "w", encoding="utf-8") as f:
        json.dump(list(banned_users), f)

def save_users():
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(user_ids), f)

def is_admin(user_id: int):
    return user_id == ADMIN_ID

# ====== Хранилища ======
user_requests = {}    # user_id -> {"number":..., "minutes":..., "admin_msg_id":...}
waiting_reply = {}    # admin_message_id -> user_id
clicked_buttons = set()  # Храним ID нажатых кнопок

# ====== Главное меню ======
main_menu = ReplyKeyboardMarkup(resize_keyboard=True)
main_menu.add(KeyboardButton("📨 Сдать номер"))
main_menu.add(KeyboardButton("🆘 Техподдержка"))

# ====== Кнопки ======
confirm_kb = InlineKeyboardMarkup(row_width=2)
confirm_kb.add(
    InlineKeyboardButton("✅ Подтверждаю", callback_data="user_confirm"),
    InlineKeyboardButton("❌ Отклоняю", callback_data="user_reject")
)

admin_action_kb = InlineKeyboardMarkup(row_width=2)
admin_action_kb.add(
    InlineKeyboardButton("✅ Принять", callback_data="admin_accept"),
    InlineKeyboardButton("❌ Отклонить", callback_data="admin_reject")
)

admin_final_kb = InlineKeyboardMarkup(row_width=3)
admin_final_kb.add(
    InlineKeyboardButton("✅ Встал", callback_data="admin_vstal"),
    InlineKeyboardButton("🔁 Повтор", callback_data="admin_repeat"),
    InlineKeyboardButton("❌ Ошибка", callback_data="admin_error")
)

user_reject_kb = InlineKeyboardMarkup(row_width=2)
user_reject_kb.add(
    InlineKeyboardButton("🔁 Повтор", callback_data="user_repeat_request"),
    InlineKeyboardButton("❌ Отменить", callback_data="user_cancel")
)

# ====== Утилита ======
async def cleanup_user(user_id: int):
    if user_id in user_requests:
        admin_msg_id = user_requests[user_id].get("admin_msg_id")
        if admin_msg_id and admin_msg_id in waiting_reply:
            del waiting_reply[admin_msg_id]
        del user_requests[user_id]
    # Очищаем все кнопки пользователя
    for callback_id in list(clicked_buttons):
        if str(user_id) in callback_id:
            clicked_buttons.discard(callback_id)

# ====== Старт ======
@dp.message_handler(commands=["start"])
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    
    # Сохраняем ID пользователя
    if user_id not in user_ids:
        user_ids.add(user_id)
        save_users()
    
    if user_id in banned_users:
        await message.answer("🚫 Вы заблокированы.")
        return
    text = (
        "💰 *Тарифы:*\n"
        "• 15 мин — 7$\n"
        "• 20 мин — 8$\n\n"
        "📌 *Формат номера:*\n"
        "+77XXXXXXXXX 15 мин\n"
        "+77XXXXXXXXX 20 мин\n\n"
        "👇 Выберите действие:"
    )
    await message.answer(text, parse_mode="Markdown", reply_markup=main_menu)

# ====== Рассылка сообщений ======
@dp.message_handler(commands=["broadcast"])
async def cmd_broadcast(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.reply("⛔ Только админ может использовать эту команду.")
        return
    
    # Проверяем, есть ли текст после команды
    if not message.reply_to_message and len(message.text.split()) < 2:
        await message.reply("Использование:\n"
                           "1. Ответьте на сообщение командой /broadcast\n"
                           "2. Или напишите /broadcast ваш_текст")
        return
    
    # Получаем текст для рассылки
    if message.reply_to_message:
        # Если ответ на сообщение - пересылаем его
        broadcast_content = message.reply_to_message
        broadcast_text = "📢 <b>Оповещение от администратора:</b>\n\n"
    else:
        # Если текст после команды
        broadcast_text = "📢 <b>Оповещение от администратора:</b>\n\n" + message.text.split("/broadcast", 1)[1].strip()
        broadcast_content = None
    
    await message.reply(f"🔄 Начинаю рассылку для {len(user_ids)} пользователей...")
    
    success_count = 0
    fail_count = 0
    
    for user_id in user_ids:
        try:
            if user_id in banned_users:
                continue
                
            if broadcast_content:
                # Пересылаем сообщение
                if broadcast_content.text:
                    await bot.send_message(user_id, broadcast_text + broadcast_content.text, parse_mode="HTML")
                elif broadcast_content.photo:
                    await bot.send_photo(user_id, broadcast_content.photo[-1].file_id, 
                                       caption=broadcast_text + (broadcast_content.caption or ""), 
                                       parse_mode="HTML")
                elif broadcast_content.document:
                    await bot.send_document(user_id, broadcast_content.document.file_id,
                                          caption=broadcast_text + (broadcast_content.caption or ""),
                                          parse_mode="HTML")
                else:
                    await bot.send_message(user_id, broadcast_text + "📎 <i>Вложение</i>", parse_mode="HTML")
            else:
                # Отправляем текстовое сообщение
                await bot.send_message(user_id, broadcast_text, parse_mode="HTML")
            
            success_count += 1
        except Exception as e:
            fail_count += 1
            # Можно залогировать ошибки, но не выводить для каждой
            pass
    
    await message.reply(f"✅ Рассылка завершена!\n"
                       f"✅ Успешно: {success_count}\n"
                       f"❌ Не удалось: {fail_count}")

# ====== Статистика ======
@dp.message_handler(commands=["stats"])
async def cmd_stats(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.reply("⛔ Только админ может использовать эту команду.")
        return
    
    stats_text = (
        f"📊 <b>Статистика бота</b>\n\n"
        f"👥 Всего пользователей: {len(user_ids)}\n"
        f"🚫 Заблокированных: {len(banned_users)}\n"
        f"✅ Активных: {len(user_ids) - len(banned_users)}\n"
        f"📨 Активных заявок: {len(user_requests)}"
    )
    await message.reply(stats_text, parse_mode="HTML")

# ====== Техподдержка ======
@dp.message_handler(lambda m: m.text == "🆘 Техподдержка")
async def support_handler(message: types.Message):
    await message.answer("📩 Техподдержка: @alena_hovanskiy")

# ====== Сдать номер ======
@dp.message_handler(lambda m: m.text == "📨 Сдать номер")
async def give_number_prompt(message: types.Message):
    if message.from_user.id in banned_users:
        await message.answer("🚫 Вы заблокированы.")
        return
    await message.answer("✍️ Отправь номер в формате:\n+77XXXXXXXXX 15 мин или +77XXXXXXXXX 20 мин")

# ====== Проверка номера ======
@dp.message_handler(lambda m: m.text and m.text.startswith("+77"))
async def handle_new_request(message: types.Message):
    user_id = message.from_user.id
    if user_id in banned_users:
        await message.reply("⛔ Вы забанены.")
        return

    text = message.text.strip()
    pattern = r"^\+77\d{9}\s*(15|20)\s*(мин)?$"
    if not re.match(pattern, text):
        await message.answer("❌ Неверный формат. Пример: +77081234567 15 мин")
        return

    parts = re.split(r"\s+", text)
    number = parts[0]
    minutes = parts[1].replace("мин","").strip()

    # Экранируем специальные символы в username
    username = message.from_user.username or message.from_user.full_name or str(user_id)
    safe_username = html.escape(username)

    # Сохраняем заявку
    user_requests[user_id] = {"number": number, "minutes": minutes}

    admin_text = (
        f"📞 <b>Новая заявка</b>\n\n"
        f"Номер: <code>{number}</code>\n"
        f"Время: {minutes} мин\n"
        f"От: @{safe_username}\n"
        f"\n<code>user_id: {user_id}</code>"
    )
    admin_msg = await bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML", reply_markup=admin_action_kb)
    waiting_reply[admin_msg.message_id] = user_id
    user_requests[user_id]["admin_msg_id"] = admin_msg.message_id
    await message.answer("✅ Заявка отправлена. Ожидайте подтверждения администратора!")

# ====== Админ принимает/отклоняет ======
@dp.callback_query_handler(lambda c: c.data in ["admin_accept", "admin_reject"])
async def admin_accept_reject(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Только админ может использовать эту кнопку.", show_alert=True)
        return
        
    # Проверяем, нажимал ли уже админ эту кнопку
    callback_id = f"admin_{callback.message.message_id}_{callback.data}"
    if callback_id in clicked_buttons:
        await callback.answer("⚠️ Вы уже нажимали эту кнопку", show_alert=True)
        return
        
    clicked_buttons.add(callback_id)
    
    admin_msg_id = callback.message.message_id
    user_id = waiting_reply.get(admin_msg_id)
    if not user_id:
        await callback.answer("❌ Не удалось определить пользователя.")
        return

    if callback.data == "admin_accept":
        info_msg = await bot.send_message(ADMIN_ID,
                                          f"📤 Принято для user_id {user_id}.\nОтветьте на это сообщение, чтобы отправить код пользователю.",
                                          reply_to_message_id=admin_msg_id)
        waiting_reply[info_msg.message_id] = user_id
        user_requests[user_id]["admin_msg_id"] = info_msg.message_id
        await callback.answer("Заявка принята.")
    else:
        await bot.send_message(user_id, "❌ Ваша заявка отклонена администратором.")
        await cleanup_user(user_id)
        await callback.answer("Заявка отклонена.")

# ====== Админ отправляет код ======
@dp.message_handler(lambda m: m.chat.id == ADMIN_ID, content_types=types.ContentType.ANY)
async def admin_reply_send_code(message: types.Message):
    if not message.reply_to_message:
        return
    
    # Ищем user_id в waiting_reply по ID сообщения, на которое отвечаем
    reply_msg_id = message.reply_to_message.message_id
    user_id = waiting_reply.get(reply_msg_id)
    
    if not user_id:
        await message.answer("⚠️ Не найден ID пользователя.")
        return
        
    if message.text:
        await bot.send_message(user_id, f"📨 Код от администратора:\n\n{message.text}", reply_markup=confirm_kb)
    elif message.photo:
        caption = "📨 Код от администратора"
        if message.caption:
            caption = message.caption
        await bot.send_photo(user_id, message.photo[-1].file_id, caption=caption, reply_markup=confirm_kb)
    elif message.document:
        caption = "📨 Код от администратора"
        if message.caption:
            caption = message.caption
        await bot.send_document(user_id, message.document.file_id, caption=caption, reply_markup=confirm_kb)
    else:
        await message.answer("⚠️ Поддерживаются только текст, фото и документы.")
        return
    await message.answer("✅ Код отправлен пользователю.")

# ====== Пользователь подтверждает / отклоняет код ======
@dp.callback_query_handler(lambda c: c.data in ["user_confirm", "user_reject"])
async def user_confirm_handlers(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    # Проверяем, нажимал ли уже пользователь эту кнопку
    callback_id = f"user_{user_id}_{callback.data}"
    if callback_id in clicked_buttons:
        await callback.answer("⚠️ Вы уже нажимали эту кнопку", show_alert=True)
        return
        
    clicked_buttons.add(callback_id)
    
    await callback.answer()
    if callback.data == "user_confirm":
        info_msg = await bot.send_message(ADMIN_ID, f"✅ Пользователь {user_id} подтвердил код.", reply_markup=admin_final_kb)
        waiting_reply[info_msg.message_id] = user_id
        user_requests[user_id]["admin_msg_id"] = info_msg.message_id
    else:
        await bot.send_message(ADMIN_ID, f"❌ Пользователь {user_id} отклонил код.")
        await bot.send_message(user_id, "Вы можете выбрать действие:", reply_markup=user_reject_kb)

# ====== После отклонения — кнопки пользователя ======
@dp.callback_query_handler(lambda c: c.data in ["user_repeat_request", "user_cancel"])
async def user_repeat_or_cancel(call: types.CallbackQuery):
    user_id = call.from_user.id
    
    # Проверяем, нажимал ли уже пользователь эту кнопку
    callback_id = f"user_{user_id}_{call.data}"
    if callback_id in clicked_buttons:
        await call.answer("⚠️ Вы уже нажимали эту кнопку", show_alert=True)
        return
        
    clicked_buttons.add(callback_id)
    
    await call.answer()
    if call.data == "user_repeat_request":
        info_msg = await bot.send_message(ADMIN_ID, f"🔁 Пользователь @{call.from_user.username or user_id} запросил повтор.\nОтветьте на это сообщение, чтобы отправить код заново.")
        waiting_reply[info_msg.message_id] = user_id
        user_requests[user_id]["admin_msg_id"] = info_msg.message_id
        await call.message.answer("🔄 Запрос на повтор отправлен администратору.")
    else:
        await call.message.answer("🚫 Заявка отменена.")
        await cleanup_user(user_id)

# ====== Админ — финальные действия ======
@dp.callback_query_handler(lambda c: c.data in ["admin_vstal", "admin_repeat", "admin_error"])
async def admin_final_actions(callback: types.CallbackQuery):
    # Проверяем, нажимал ли уже админ эту кнопку
    callback_id = f"admin_{callback.message.message_id}_{callback.data}"
    if callback_id in clicked_buttons:
        await callback.answer("⚠️ Вы уже нажимали эту кнопку", show_alert=True)
        return
        
    clicked_buttons.add(callback_id)
    
    await callback.answer()
    admin_msg_id = callback.message.message_id
    user_id = waiting_reply.get(admin_msg_id)
    
    if not user_id:
        await callback.answer("⚠️ Не удалось определить ID пользователя.")
        return
        
    if callback.data == "admin_vstal":
        await bot.send_message(user_id, "✅ Администратор подтвердил. Спасибо!")
        await cleanup_user(user_id)
    elif callback.data == "admin_error":
        await bot.send_message(user_id, "❌ Ошибка подтверждения. Свяжитесь с администратором.")
        await cleanup_user(user_id)
    elif callback.data == "admin_repeat":
        info_msg = await bot.send_message(ADMIN_ID, f"🔁 Повтор для user_id {user_id}. Ответьте на это сообщение, чтобы отправить новый код.")
        waiting_reply[info_msg.message_id] = user_id
        user_requests[user_id]["admin_msg_id"] = info_msg.message_id

# ====== Бан / Разбан ======
@dp.message_handler(commands=["ban"])
async def cmd_ban(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.reply("⛔ Только админ.")
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.reply("Использование: /ban <user_id>")
        return
    try:
        target = int(parts[1])
    except ValueError:
        await message.reply("Неверный ID.")
        return
    if target in banned_users:
        await message.reply("✅ Пользователь уже в бане.")
        return
    banned_users.add(target)
    save_banlist()
    await message.reply(f"✅ Пользователь {target} забанен.")
    try:
        await bot.send_message(target, "🚫 Вы были забанены.")
    except:
        pass

@dp.message_handler(commands=["unban"])
async def cmd_unban(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.reply("⛔ Только админ.")
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.reply("Использование: /unban <user_id>")
        return
    try:
        target = int(parts[1])
    except ValueError:
        await message.reply("Неверный ID.")
        return
    if target not in banned_users:
        await message.reply("❌ Пользователь не в бане.")
        return
    banned_users.discard(target)
    save_banlist()
    await message.reply(f"✅ Пользователь {target} разбанен.")
    try:
        await bot.send_message(target, "✅ Вы были разбанены.")
    except:
        pass

# ====== Запуск бота ======
if __name__ == "__main__":
    print("Бот запущен...")
    executor.start_polling(dp, skip_updates=True)
