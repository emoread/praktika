import logging
import asyncio
import sqlite3
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    MessageHandler, ConversationHandler, ContextTypes, filters
)
import config

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

NAME, PHONE, SELECT_DATE, SELECT_TIME, CUSTOM_DATE, CUSTOM_TIME = range(6)

WEEKDAYS_RU = {
    'Mon': 'Пн', 'Tue': 'Вт', 'Wed': 'Ср', 'Thu': 'Чт',
    'Fri': 'Пт', 'Sat': 'Сб', 'Sun': 'Вс'
}

DB_NAME = "bookings.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS booked_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date_str TEXT NOT NULL,
            time_str TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(date_str, time_str)
        )
    ''')
    conn.commit()
    conn.close()
    logger.info("База данных инициализирована")

def is_slot_available(date_str: str, time_str: str) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM booked_slots WHERE date_str = ? AND time_str = ?', 
                   (date_str, time_str))
    count = cursor.fetchone()[0]
    conn.close()
    return count == 0

def book_slot(date_str: str, time_str: str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute('INSERT INTO booked_slots (date_str, time_str) VALUES (?, ?)', 
                      (date_str, time_str))
        conn.commit()
        logger.info(f"Забронирован слот: {date_str} {time_str}")
    except sqlite3.IntegrityError:
        logger.warning(f"Слот уже забронирован: {date_str} {time_str}")
    finally:
        conn.close()

def cleanup_past_slots():
    now = datetime.now()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT date_str, time_str FROM booked_slots')
    slots = cursor.fetchall()
    slots_to_remove = []
    for date_str, time_str in slots:
        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            hour, minute = map(int, time_str.split(':'))
            slot_datetime = datetime(date_obj.year, date_obj.month, date_obj.day, hour, minute)
            if slot_datetime < now:
                slots_to_remove.append((date_str, time_str))
        except:
            slots_to_remove.append((date_str, time_str))
    for date_str, time_str in slots_to_remove:
        cursor.execute('DELETE FROM booked_slots WHERE date_str = ? AND time_str = ?', 
                      (date_str, time_str))
    conn.commit()
    conn.close()
    if slots_to_remove:
        logger.info(f"Очищено {len(slots_to_remove)} прошедших слотов")

init_db()

def get_booking_texts(booking_type: str):
    if booking_type == 'visit':
        return {
            'title': 'визит',
            'title_cap': 'Визит',
            'emoji': '🏢',
            'action': 'визита',
            'action_gen': 'визита',
            'action_dat': 'визит'
        }
    else:
        return {
            'title': 'звонок',
            'title_cap': 'Звонок',
            'emoji': '📞',
            'action': 'звонка',
            'action_gen': 'звонка',
            'action_dat': 'звонок'
        }


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        [
            InlineKeyboardButton("Для себя", callback_data="for_self"),
            InlineKeyboardButton("Для ребенка", callback_data="for_child")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🎓 <b>Добро пожаловать в Академию Топ!</b>\n\n"
        "✨ Мы поможем вам выбрать подходящую программу обучения\n\n"
        "👇 <b>Выберите, что вас интересует:</b>",
        reply_markup=reply_markup,
        parse_mode='HTML'
    )


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    if query.data == "for_self":
        keyboard = [
            [
                InlineKeyboardButton("Усовершенствовать навыки", callback_data="improve_skills"),
                InlineKeyboardButton("Получить профессию", callback_data="get_profession")
            ],
            [InlineKeyboardButton("Работы студентов", callback_data="student_works")],
            [
                InlineKeyboardButton("Записаться на визит", callback_data="book_visit"),
                InlineKeyboardButton("Записаться на звонок", callback_data="book_call")
            ],
            [InlineKeyboardButton("◀️ Назад", callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "👤 <b>Обучение для себя</b>\n\n"
            "Выберите подходящий вариант:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "for_child":
        keyboard = [
            [
                InlineKeyboardButton("7-8 лет", callback_data="age_7_8"),
                InlineKeyboardButton("9-12 лет", callback_data="age_9_12")
            ],
            [
                InlineKeyboardButton("13-14 лет", callback_data="age_13_14"),
                InlineKeyboardButton("15+ лет", callback_data="age_15_plus")
            ],
            [InlineKeyboardButton("◀️ Назад", callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "👶 <b>Обучение для ребенка</b>\n\n"
            "Выберите возрастную группу:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data in ["age_7_8", "age_9_12", "age_13_14", "age_15_plus"]:
        age_text = {
            "age_7_8": "7-8 лет",
            "age_9_12": "9-12 лет",
            "age_13_14": "13-14 лет",
            "age_15_plus": "15+ лет"
        }
        selected_age = age_text[query.data]
        context.user_data['selected_age'] = query.data
        
        keyboard = [
            [InlineKeyboardButton("Программы обучения", callback_data=f"child_programs_{query.data}")],
            [InlineKeyboardButton("Работы студентов", callback_data=f"child_works_{query.data}")],
            [
                InlineKeyboardButton("Записаться на визит", callback_data=f"child_visit_{query.data}"),
                InlineKeyboardButton("Записаться на звонок", callback_data=f"child_call_{query.data}")
            ],
            [InlineKeyboardButton("◀️ Назад", callback_data="for_child")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"👶 <b>Обучение для ребенка ({selected_age})</b>\n\n"
            "Выберите подходящий вариант:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "back_to_main":
        keyboard = [
            [
                InlineKeyboardButton("Для себя", callback_data="for_self"),
                InlineKeyboardButton("Для ребенка", callback_data="for_child")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🎓 <b>Добро пожаловать в Академию Топ!</b>\n\n"
            "✨ Мы поможем вам выбрать подходящую программу обучения\n\n"
            "👇 <b>Выберите, что вас интересует:</b>",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "student_works":
        keyboard = [
            [
                InlineKeyboardButton("IT-старт", callback_data="it_start"),
                InlineKeyboardButton("Моделирование 3D", callback_data="modeling_3d")
            ],
            [
                InlineKeyboardButton("Мультипликация", callback_data="animation"),
                InlineKeyboardButton("Робототехника", callback_data="robotics")
            ],
            [InlineKeyboardButton("◀️ Назад", callback_data="for_self")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🎨 <b>Работы студентов</b>\n\n"
            "Выберите подходящий вариант:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "it_start":
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data="student_works")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "💻 <b>IT-старт</b>\n\n"
            "Необходимые навыки пользователя компьютером или ноутбуком. "
            "Изучение возможностей операционной системы Windows, работа с изображениями, "
            "презентациями, аудио и видеофайлами. Работа с браузерами и полезные ресурсы.",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "modeling_3d":
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data="student_works")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🎨 <b>Моделирование 3D</b>\n\n"
            "Создание воксельных моделей. Моделирование 3D-объектов от персонажа до создания локации. "
            "Работа с MagicaVoxel.",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "animation":
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data="student_works")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🎬 <b>Мультипликация</b>\n\n"
            "Создание и подготовка к анимации персонажа и фона. Основы анимации и работа с плагинами. "
            "Создание комиксов «Леди Баг» и «Майнкрафт». Создание композиции «Головоломка».",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data == "robotics":
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data="student_works")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🤖 <b>Робототехника</b>\n\n"
            "Изучение основ робототехники, программирования и конструирования роботов.",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data.startswith("child_programs_"):
        age_key = query.data.replace("child_programs_", "")
        age_text = {
            "age_7_8": "7-8 лет",
            "age_9_12": "9-12 лет",
            "age_13_14": "13-14 лет",
            "age_15_plus": "15+ лет"
        }
        selected_age = age_text.get(age_key, "")
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data=query.data.replace("child_programs_", "age_"))]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"📚 <b>Программы обучения ({selected_age})</b>\n\n"
            "Здесь будут отображаться программы обучения для выбранной возрастной группы.",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data.startswith("child_works_"):
        age_key = query.data.replace("child_works_", "")
        age_text = {
            "age_7_8": "7-8 лет",
            "age_9_12": "9-12 лет",
            "age_13_14": "13-14 лет",
            "age_15_plus": "15+ лет"
        }
        selected_age = age_text.get(age_key, "")
        keyboard = [
            [
                InlineKeyboardButton("IT-старт", callback_data=f"child_it_start_{age_key}"),
                InlineKeyboardButton("Моделирование 3D", callback_data=f"child_modeling_3d_{age_key}")
            ],
            [
                InlineKeyboardButton("Мультипликация", callback_data=f"child_animation_{age_key}"),
                InlineKeyboardButton("Робототехника", callback_data=f"child_robotics_{age_key}")
            ],
            [InlineKeyboardButton("◀️ Назад", callback_data=query.data.replace("child_works_", "age_"))]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"🎨 <b>Работы студентов ({selected_age})</b>\n\n"
            "Выберите подходящий вариант:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data.startswith("child_it_start_") or query.data.startswith("child_modeling_3d_") or \
         query.data.startswith("child_animation_") or query.data.startswith("child_robotics_"):
        if query.data.startswith("child_it_start_"):
            age_key = query.data.replace("child_it_start_", "")
            title = "💻 <b>IT-старт</b>"
            description = (
                "Необходимые навыки пользователя компьютером или ноутбуком. "
                "Изучение возможностей операционной системы Windows, работа с изображениями, "
                "презентациями, аудио и видеофайлами. Работа с браузерами и полезные ресурсы."
            )
        elif query.data.startswith("child_modeling_3d_"):
            age_key = query.data.replace("child_modeling_3d_", "")
            title = "🎨 <b>Моделирование 3D</b>"
            description = (
                "Создание воксельных моделей. Моделирование 3D-объектов от персонажа до создания локации. "
                "Работа с MagicaVoxel."
            )
        elif query.data.startswith("child_animation_"):
            age_key = query.data.replace("child_animation_", "")
            title = "🎬 <b>Мультипликация</b>"
            description = (
                "Создание и подготовка к анимации персонажа и фона. Основы анимации и работа с плагинами. "
                "Создание комиксов «Леди Баг» и «Майнкрафт». Создание композиции «Головоломка»."
            )
        else:
            age_key = query.data.replace("child_robotics_", "")
            title = "🤖 <b>Робототехника</b>"
            description = "Изучение основ робототехники, программирования и конструирования роботов."
        
        keyboard = [
            [InlineKeyboardButton("◀️ Назад", callback_data=f"child_works_{age_key}")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"{title}\n\n{description}",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
    
    elif query.data in ["improve_skills", "get_profession"]:
        user = query.from_user
        user_info = f"Username: @{user.username or 'Не указано'}\n"
        user_info += f"ID: {user.id}\n"
        
        if query.data == "improve_skills":
            application_type = "Для себя: Усовершенствовать навыки"
        elif query.data == "get_profession":
            application_type = "Для себя: Получить профессию"
        
        message_to_admin = (
            f"📋 <b>Новая заявка!</b>\n\n"
            f"📌 <b>Тип:</b> {application_type}\n\n"
            f"👤 <b>Информация о пользователе:</b>\n"
            f"{user_info}"
        )
        
        try:
            await context.bot.send_message(
                chat_id=config.ADMIN_ID,
                text=message_to_admin,
                parse_mode='HTML'
            )
            await query.edit_message_text(
                "✅ <b>Спасибо за вашу заявку!</b>\n\n"
                "📞 Наш менеджер свяжется с вами в ближайшее время\n\n"
                "⏰ Обычно мы отвечаем в течение 1-2 часов",
                parse_mode='HTML'
            )
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения админу: {e}")
            await query.edit_message_text(
                "❌ Произошла ошибка при отправке заявки. Попробуйте позже."
            )


async def start_call_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        context.user_data['booking_type'] = 'call'
        await query.edit_message_text(
            "📞 <b>Запись на звонок</b>\n\n"
            "👤 Пожалуйста, введите ваше имя:",
            parse_mode='HTML'
        )
    return NAME


async def start_visit_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        context.user_data['booking_type'] = 'visit'
        await query.edit_message_text(
            "🏢 <b>Запись на визит</b>\n\n"
            "👤 Пожалуйста, введите ваше имя:",
            parse_mode='HTML'
        )
    return NAME


async def start_child_visit_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        age_key = query.data.replace("child_visit_", "")
        context.user_data['selected_age'] = age_key
        context.user_data['booking_type'] = 'visit'
        await query.edit_message_text(
            "🏢 <b>Запись на визит</b>\n\n"
            "👤 Пожалуйста, введите ваше имя:",
            parse_mode='HTML'
        )
    return NAME


async def start_child_call_booking(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if query:
        await query.answer()
        age_key = query.data.replace("child_call_", "")
        context.user_data['selected_age'] = age_key
        context.user_data['booking_type'] = 'call'
        await query.edit_message_text(
            "📞 <b>Запись на звонок</b>\n\n"
            "👤 Пожалуйста, введите ваше имя:",
            parse_mode='HTML'
        )
    return NAME


async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    context.user_data['name'] = name
    await update.message.reply_text(
        "📱 Теперь введите ваш номер телефона:\n\n"
        "💡 <i>Формат: +7 (XXX) XXX-XX-XX или 8XXXXXXXXXX</i>",
        parse_mode='HTML'
    )
    return PHONE


async def get_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    phone = update.message.text.strip()
    context.user_data['phone'] = phone
    
    keyboard = []
    today = datetime.now()
    dates_list = []
    for i in range(14):
        date = today + timedelta(days=i)
        date_str = date.strftime('%d.%m.%Y')
        weekday_en = date.strftime('%a')
        weekday_ru = WEEKDAYS_RU.get(weekday_en, weekday_en)
        button_text = f"{date_str} ({weekday_ru})"
        dates_list.append((button_text, date.strftime('%Y-%m-%d')))
    
    for i in range(0, len(dates_list), 2):
        row = []
        row.append(InlineKeyboardButton(dates_list[i][0], callback_data=f"date_{dates_list[i][1]}"))
        if i + 1 < len(dates_list):
            row.append(InlineKeyboardButton(dates_list[i + 1][0], callback_data=f"date_{dates_list[i + 1][1]}"))
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("Свой вариант", callback_data="custom_date")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_phone")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    booking_type = context.user_data.get('booking_type', 'call')
    texts = get_booking_texts(booking_type)
    await update.message.reply_text(
        f"📅 <b>Выберите дату {texts['action_gen']}</b>\n\n"
        "👇 Нажмите на подходящую дату:",
        reply_markup=reply_markup,
        parse_mode='HTML'
    )
    return SELECT_DATE


async def select_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    
    if query.data == "back_to_name":
        booking_type = context.user_data.get('booking_type', 'call')
        texts = get_booking_texts(booking_type)
        await query.edit_message_text(
            f"{texts['emoji']} <b>Запись на {texts['title']}</b>\n\n"
            "👤 Пожалуйста, введите ваше имя:",
            parse_mode='HTML'
        )
        return NAME
    
    if query.data == "custom_date":
        await query.edit_message_text(
            "📅 <b>Введите дату вручную</b>\n\n"
            "Пожалуйста, введите дату в формате:\n"
            "<b>ДД.ММ.ГГГГ</b>\n\n"
            "Пример: 25.12.2025",
            parse_mode='HTML'
        )
        return CUSTOM_DATE
    
    if query.data == "back_to_phone":
        name = context.user_data.get('name', '')
        await query.edit_message_text(
            f"📱 Теперь введите ваш номер телефона:\n\n"
            f"💡 <i>Формат: +7 (XXX) XXX-XX-XX или 8XXXXXXXXXX</i>\n\n"
            f"👤 <i>Имя: {name}</i>",
            parse_mode='HTML'
        )
        return PHONE
    
    if query.data.startswith("date_"):
        selected_date_str = query.data.replace("date_", "")
        context.user_data['selected_date'] = selected_date_str
        
        cleanup_past_slots()
        
        keyboard = []
        time_slots = []
        for hour in range(9, 21):
            time_str = f"{hour:02d}:00"
            if is_slot_available(selected_date_str, time_str):
                time_slots.append(time_str)
        
        if not time_slots:
            keyboard = [
                [InlineKeyboardButton("◀️ Назад", callback_data="back_to_date")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            date_obj = datetime.strptime(selected_date_str, '%Y-%m-%d')
            await query.edit_message_text(
                f"❌ <b>Все времена заняты</b>\n\n"
                f"📅 <b>Дата:</b> {date_obj.strftime('%d.%m.%Y')}\n\n"
                f"К сожалению, на эту дату все временные слоты уже заняты.\n"
                f"Пожалуйста, выберите другую дату или попробуйте позже.",
                reply_markup=reply_markup,
                parse_mode='HTML'
            )
            return SELECT_DATE
        
        for i in range(0, len(time_slots), 2):
            row = []
            row.append(InlineKeyboardButton(time_slots[i], callback_data=f"time_{time_slots[i]}"))
            if i + 1 < len(time_slots):
                row.append(InlineKeyboardButton(time_slots[i + 1], callback_data=f"time_{time_slots[i + 1]}"))
            keyboard.append(row)
        
        keyboard.append([InlineKeyboardButton("Свой вариант", callback_data="custom_time")])
        keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_date")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        date_obj = datetime.strptime(selected_date_str, '%Y-%m-%d')
        name = context.user_data.get('name', '')
        phone = context.user_data.get('phone', '')
        booking_type = context.user_data.get('booking_type', 'call')
        texts = get_booking_texts(booking_type)
        await query.edit_message_text(
            f"🕐 <b>Выберите время {texts['action_gen']}</b>\n\n"
            f"👤 <i>Имя: {name}</i>\n"
            f"📱 <i>Телефон: {phone}</i>\n"
            f"📅 <b>Выбранная дата:</b> {date_obj.strftime('%d.%m.%Y')}\n"
            f"🌍 <b>Часовой пояс:</b> UTC +5\n\n"
            f"👇 Выберите удобное время:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
        return SELECT_TIME
    
    return SELECT_DATE


async def select_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    
    if query.data == "custom_time":
        selected_date_str = context.user_data.get('selected_date', '')
        date_obj = datetime.strptime(selected_date_str, '%Y-%m-%d') if selected_date_str else datetime.now()
        await query.edit_message_text(
            f"🕐 <b>Введите время вручную</b>\n\n"
            f"📅 <b>Выбранная дата:</b> {date_obj.strftime('%d.%m.%Y')}\n\n"
            f"Пожалуйста, введите время в формате:\n"
            f"<b>ЧЧ:ММ</b>\n\n"
            f"Пример: 14:30\n"
            f"Часовой пояс: UTC +5",
            parse_mode='HTML'
        )
        return CUSTOM_TIME
    
    if query.data == "back_to_date":
        keyboard = []
        today = datetime.now()
        dates_list = []
        for i in range(14):
            date = today + timedelta(days=i)
            date_str = date.strftime('%d.%m.%Y')
            weekday_en = date.strftime('%a')
            weekday_ru = WEEKDAYS_RU.get(weekday_en, weekday_en)
            button_text = f"{date_str} ({weekday_ru})"
            dates_list.append((button_text, date.strftime('%Y-%m-%d')))
        
        for i in range(0, len(dates_list), 2):
            row = []
            row.append(InlineKeyboardButton(dates_list[i][0], callback_data=f"date_{dates_list[i][1]}"))
            if i + 1 < len(dates_list):
                row.append(InlineKeyboardButton(dates_list[i + 1][0], callback_data=f"date_{dates_list[i + 1][1]}"))
            keyboard.append(row)
        
        keyboard.append([InlineKeyboardButton("Свой вариант", callback_data="custom_date")])
        keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_phone")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        name = context.user_data.get('name', '')
        phone = context.user_data.get('phone', '')
        booking_type = context.user_data.get('booking_type', 'call')
        texts = get_booking_texts(booking_type)
        await query.edit_message_text(
            f"📅 <b>Выберите дату {texts['action_gen']}</b>\n\n"
            f"👤 <i>Имя: {name}</i>\n"
            f"📱 <i>Телефон: {phone}</i>\n\n"
            f"👇 Нажмите на подходящую дату:",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )
        return SELECT_DATE
    
    if query.data.startswith("time_"):
        selected_time = query.data.replace("time_", "")
        selected_date_str = context.user_data.get('selected_date')
        name = context.user_data.get('name', 'Не указано')
        phone = context.user_data.get('phone', 'Не указано')
        
        cleanup_past_slots()
        
        if not is_slot_available(selected_date_str, selected_time):
            await query.edit_message_text(
                "❌ <b>Это время уже занято</b>\n\n"
                "Пожалуйста, выберите другое время",
                parse_mode='HTML'
            )
            return SELECT_TIME
        
        date_obj = datetime.strptime(selected_date_str, '%Y-%m-%d')
        hour, minute = map(int, selected_time.split(':'))
        call_datetime = datetime(date_obj.year, date_obj.month, date_obj.day, hour, minute)
        
        now = datetime.now()
        if call_datetime <= now:
            await query.edit_message_text(
                "❌ <b>Время уже прошло</b>\n\n"
                "Пожалуйста, выберите другое время",
                parse_mode='HTML'
            )
            return SELECT_TIME
        
        book_slot(selected_date_str, selected_time)
        
        user = query.from_user
        date_text = f"{call_datetime.strftime('%d.%m.%y %H:%M')} (UTC +5)"
        booking_type = context.user_data.get('booking_type', 'call')
        texts = get_booking_texts(booking_type)
        
        selected_age = context.user_data.get('selected_age')
        age_info = ""
        if selected_age:
            age_text_map = {
                "age_7_8": "7-8 лет",
                "age_9_12": "9-12 лет",
                "age_13_14": "13-14 лет",
                "age_15_plus": "15+ лет"
            }
            age_display = age_text_map.get(selected_age, selected_age)
            age_info = f"👶 <b>Возраст ребенка:</b> {age_display}\n\n"
        
        message_to_admin = (
            f"{texts['emoji']} <b>Новая заявка на {texts['title']}!</b>\n\n"
            f"👤 <b>Информация о пользователе:</b>\n"
            f"Имя: {name}\n"
            f"Username: @{user.username or 'Не указано'}\n"
            f"ID: {user.id}\n"
            f"{age_info}"
            f"📱 <b>Контактные данные:</b>\n"
            f"Телефон: {phone}\n\n"
            f"📅 <b>Дата и время {texts['action_gen']}:</b>\n"
            f"{date_text}\n"
            f"Время (UTC+5): {call_datetime.strftime('%d.%m.%Y %H:%M')}"
        )
        
        try:
            await context.bot.send_message(
                chat_id=config.ADMIN_ID,
                text=message_to_admin,
                parse_mode='HTML'
            )
            
            reminder_time = call_datetime - timedelta(minutes=10)
            
            if reminder_time > now:
                delay_seconds = (reminder_time - now).total_seconds()
                bot = context.bot
                booking_type = context.user_data.get('booking_type', 'call')
                asyncio.create_task(send_reminder(bot, name, phone, date_text, delay_seconds, booking_type))
                logger.info(f"Напоминание запланировано на {reminder_time} (через {delay_seconds} секунд)")
            
            await query.edit_message_text(
                "✅ <b>Вы записаны!</b>\n\n"
                f"📅 <b>Дата {texts['action_gen']}:</b> {call_datetime.strftime('%d.%m.%Y')}\n"
                f"🕐 <b>Время:</b> {call_datetime.strftime('%H:%M')} (UTC +5)\n\n"
                f"📞 Мы свяжемся с вами в указанное время\n\n"
                f"⏰ <i>Напоминание будет отправлено за 10 минут до {texts['action_gen']}</i>",
                parse_mode='HTML'
            )
        except Exception as e:
            logger.error(f"Ошибка при отправке сообщения админу: {e}")
            await query.edit_message_text(
                "❌ Произошла ошибка при отправке заявки. Попробуйте позже."
            )
        
        context.user_data.clear()
        return ConversationHandler.END
    
    return SELECT_TIME


async def get_custom_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    date_text = update.message.text.strip()
    
    try:
        if len(date_text.split('.')) == 3:
            parts = date_text.split('.')
            day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
            
            if year < 100:
                year += 2000
            
            date_obj = datetime(year, month, day)
            
            now = datetime.now()
            today_start = datetime(now.year, now.month, now.day)
            if date_obj < today_start:
                await update.message.reply_text(
                    "❌ <b>Дата не может быть в прошлом</b>\n\n"
                    "Пожалуйста, введите корректную дату в формате ДД.ММ.ГГГГ:\n"
                    "Можно выбрать сегодняшний день или любой день в будущем",
                    parse_mode='HTML'
                )
                return CUSTOM_DATE
            
            selected_date_str = date_obj.strftime('%Y-%m-%d')
            context.user_data['selected_date'] = selected_date_str
            
            cleanup_past_slots()
            
            keyboard = []
            time_slots = []
            for hour in range(9, 21):
                time_str = f"{hour:02d}:00"
                if is_slot_available(selected_date_str, time_str):
                    time_slots.append(time_str)
            
            if not time_slots:
                await update.message.reply_text(
                    f"❌ <b>Все времена заняты</b>\n\n"
                    f"📅 <b>Дата:</b> {date_obj.strftime('%d.%m.%Y')}\n\n"
                    f"К сожалению, на эту дату все временные слоты уже заняты.\n"
                    f"Пожалуйста, выберите другую дату или попробуйте позже.",
                    parse_mode='HTML'
                )
                return CUSTOM_DATE
            
            for i in range(0, len(time_slots), 2):
                row = []
                row.append(InlineKeyboardButton(time_slots[i], callback_data=f"time_{time_slots[i]}"))
                if i + 1 < len(time_slots):
                    row.append(InlineKeyboardButton(time_slots[i + 1], callback_data=f"time_{time_slots[i + 1]}"))
                keyboard.append(row)
            
            keyboard.append([InlineKeyboardButton("Свой вариант", callback_data="custom_time")])
            keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_date")])
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            name = context.user_data.get('name', '')
            phone = context.user_data.get('phone', '')
            booking_type = context.user_data.get('booking_type', 'call')
            texts = get_booking_texts(booking_type)
            await update.message.reply_text(
                f"🕐 <b>Выберите время {texts['action_gen']}</b>\n\n"
                f"👤 <i>Имя: {name}</i>\n"
                f"📱 <i>Телефон: {phone}</i>\n"
                f"📅 <b>Выбранная дата:</b> {date_obj.strftime('%d.%m.%Y')}\n"
                f"🌍 <b>Часовой пояс:</b> UTC +5\n\n"
                f"👇 Выберите удобное время:",
                reply_markup=reply_markup,
                parse_mode='HTML'
            )
            return SELECT_TIME
        else:
            raise ValueError("Неверный формат")
    except (ValueError, IndexError) as e:
        await update.message.reply_text(
            "❌ <b>Неверный формат даты</b>\n\n"
            "Пожалуйста, введите дату в формате:\n"
            "<b>ДД.ММ.ГГГГ</b>\n\n"
            "Пример: 25.12.2025",
            parse_mode='HTML'
        )
        return CUSTOM_DATE


async def get_custom_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    time_text = update.message.text.strip()
    
    try:
        if ':' in time_text:
            hour, minute = map(int, time_text.split(':'))
            
            if not (0 <= hour < 24 and 0 <= minute < 60):
                raise ValueError("Неверное время")
            
            selected_date_str = context.user_data.get('selected_date')
            if not selected_date_str:
                await update.message.reply_text(
                    "❌ Ошибка: дата не выбрана. Пожалуйста, начните заново.",
                    parse_mode='HTML'
                )
                return ConversationHandler.END
            
            date_obj = datetime.strptime(selected_date_str, '%Y-%m-%d')
            call_datetime = datetime(date_obj.year, date_obj.month, date_obj.day, hour, minute)
            
            now = datetime.now()
            if call_datetime <= now:
                await update.message.reply_text(
                    "❌ <b>Время уже прошло</b>\n\n"
                    "Пожалуйста, введите другое время в формате ЧЧ:ММ:",
                    parse_mode='HTML'
                )
                return CUSTOM_TIME
            
            cleanup_past_slots()
            
            time_str = f"{hour:02d}:00"
            
            if not is_slot_available(selected_date_str, time_str):
                await update.message.reply_text(
                    "❌ <b>Это время уже занято</b>\n\n"
                    "Пожалуйста, введите другое время в формате ЧЧ:ММ:",
                    parse_mode='HTML'
                )
                return CUSTOM_TIME
            
            book_slot(selected_date_str, time_str)
            
            name = context.user_data.get('name', 'Не указано')
            phone = context.user_data.get('phone', 'Не указано')
            user = update.message.from_user
            date_text = f"{call_datetime.strftime('%d.%m.%y %H:%M')} (UTC +5)"
            
            booking_type = context.user_data.get('booking_type', 'call')
            texts = get_booking_texts(booking_type)
            selected_age = context.user_data.get('selected_age')
            age_info = ""
            if selected_age:
                age_text_map = {
                    "age_7_8": "7-8 лет",
                    "age_9_12": "9-12 лет",
                    "age_13_14": "13-14 лет",
                    "age_15_plus": "15+ лет"
                }
                age_display = age_text_map.get(selected_age, selected_age)
                age_info = f"👶 <b>Возраст ребенка:</b> {age_display}\n\n"
            
            message_to_admin = (
                f"{texts['emoji']} <b>Новая заявка на {texts['title']}!</b>\n\n"
                f"👤 <b>Информация о пользователе:</b>\n"
                f"Имя: {name}\n"
                f"Username: @{user.username or 'Не указано'}\n"
                f"ID: {user.id}\n"
                f"{age_info}"
                f"📱 <b>Контактные данные:</b>\n"
                f"Телефон: {phone}\n\n"
                f"📅 <b>Дата и время {texts['action_gen']}:</b>\n"
                f"{date_text}\n"
                f"Время (UTC+5): {call_datetime.strftime('%d.%m.%Y %H:%M')}"
            )
            
            try:
                await context.bot.send_message(
                    chat_id=config.ADMIN_ID,
                    text=message_to_admin,
                    parse_mode='HTML'
                )
                
                reminder_time = call_datetime - timedelta(minutes=10)
                
                if reminder_time > now:
                    delay_seconds = (reminder_time - now).total_seconds()
                    bot = context.bot
                    booking_type = context.user_data.get('booking_type', 'call')
                    asyncio.create_task(send_reminder(bot, name, phone, date_text, delay_seconds, booking_type))
                    logger.info(f"Напоминание запланировано на {reminder_time} (через {delay_seconds} секунд)")
                
                booking_type = context.user_data.get('booking_type', 'call')
                texts = get_booking_texts(booking_type)
                await update.message.reply_text(
                    "✅ <b>Вы записаны!</b>\n\n"
                    f"📅 <b>Дата {texts['action_gen']}:</b> {call_datetime.strftime('%d.%m.%Y')}\n"
                    f"🕐 <b>Время:</b> {call_datetime.strftime('%H:%M')} (UTC +5)\n\n"
                    f"📞 Мы свяжемся с вами в указанное время\n\n"
                    f"⏰ <i>Напоминание будет отправлено за 10 минут до {texts['action_gen']}</i>",
                    parse_mode='HTML'
                )
            except Exception as e:
                logger.error(f"Ошибка при отправке сообщения админу: {e}")
                await update.message.reply_text(
                    "❌ <b>Произошла ошибка</b>\n\n"
                    "Пожалуйста, попробуйте отправить заявку позже\n\n"
                    "Если проблема сохраняется, напишите нам напрямую",
                    parse_mode='HTML'
                )
            
            context.user_data.clear()
            return ConversationHandler.END
        else:
            raise ValueError("Неверный формат")
    except (ValueError, IndexError) as e:
        await update.message.reply_text(
            "❌ <b>Неверный формат времени</b>\n\n"
            "Пожалуйста, введите время в формате:\n"
            "<b>ЧЧ:ММ</b>\n\n"
            "Пример: 14:30",
            parse_mode='HTML'
        )
        return CUSTOM_TIME


async def send_reminder(bot, name: str, phone: str, date_text: str, delay_seconds: float, booking_type: str = 'call'):
    try:
        await asyncio.sleep(delay_seconds)
        texts = get_booking_texts(booking_type)
        reminder_message = (
            f"⏰ <b>Напоминание о {texts['action_dat']}е!</b>\n\n"
            f"⏳ Через 10 минут запланирован {texts['title']}:\n\n"
            f"👤 <b>Имя:</b> {name}\n"
            f"📱 <b>Телефон:</b> {phone}\n"
            f"🕐 <b>Время:</b> {date_text}"
        )
        await bot.send_message(
            chat_id=config.ADMIN_ID,
            text=reminder_message,
            parse_mode='HTML'
        )
        logger.info(f"Напоминание отправлено для звонка на {phone}")
    except Exception as e:
        logger.error(f"Ошибка при отправке напоминания: {e}")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "❌ <b>Запись отменена</b>\n\n"
        "Если хотите записаться снова, используйте команду /start",
        parse_mode='HTML'
    )
    return ConversationHandler.END


def main() -> None:
    application = Application.builder().token(config.BOT_TOKEN).build()
    
    booking_conv_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_call_booking, pattern="^book_call$"),
            CallbackQueryHandler(start_visit_booking, pattern="^book_visit$"),
            CallbackQueryHandler(start_child_call_booking, pattern="^child_call_"),
            CallbackQueryHandler(start_child_visit_booking, pattern="^child_visit_")
        ],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_phone)],
            SELECT_DATE: [
                CallbackQueryHandler(select_date, pattern="^date_"),
                CallbackQueryHandler(select_date, pattern="^back_to_phone$"),
                CallbackQueryHandler(select_date, pattern="^back_to_name$"),
                CallbackQueryHandler(select_date, pattern="^custom_date$")
            ],
            SELECT_TIME: [
                CallbackQueryHandler(select_time, pattern="^time_"),
                CallbackQueryHandler(select_time, pattern="^back_to_date$"),
                CallbackQueryHandler(select_time, pattern="^custom_time$")
            ],
            CUSTOM_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_custom_date)],
            CUSTOM_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_custom_time)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(booking_conv_handler)
    application.add_handler(CallbackQueryHandler(button_handler))
    
    logger.info("Бот запущен")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
