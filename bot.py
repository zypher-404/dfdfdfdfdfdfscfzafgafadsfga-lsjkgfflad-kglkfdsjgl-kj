import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.utils import get_random_id
import json
import time
import requests
from datetime import datetime
import threading
import os
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)

# Конфигурация из переменных окружения
GROUP_ID = os.getenv('VK_GROUP_ID', '')
GROUP_TOKEN = os.getenv('VK_GROUP_TOKEN', '')
ADMIN_ID = os.getenv('VK_ADMIN_ID', 'zypher')
ADMIN_USER_ID = int(os.getenv('VK_ADMIN_USER_ID', '0'))

# Проверка конфигурации
if not all([GROUP_ID, GROUP_TOKEN, ADMIN_USER_ID]):
    logging.error("Не все переменные окружения установлены!")
    exit(1)

# Инициализация
vk_session = vk_api.VkApi(token=GROUP_TOKEN)
vk = vk_session.get_api()
longpoll = VkBotLongPoll(vk_session, GROUP_ID)

# Хранилище данных
DATA_DIR = 'data'
os.makedirs(DATA_DIR, exist_ok=True)

def load_json(filename, default=None):
    """Загрузка данных из JSON файла"""
    try:
        with open(os.path.join(DATA_DIR, filename), 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default if default is not None else []

def save_json(filename, data):
    """Сохранение данных в JSON файл"""
    try:
        with open(os.path.join(DATA_DIR, filename), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logging.error(f"Ошибка сохранения {filename}: {e}")
        return False

# Загрузка данных
chats = load_json('chats.json', [])
last_post_data = load_json('last_post.json', {'time': 0, 'text': ''})

def is_admin(user_id):
    """Проверяет, является ли пользователь админом"""
    try:
        user_info = vk.users.get(user_ids=user_id, fields='screen_name')[0]
        return user_info.get('screen_name') == ADMIN_ID or user_info.get('id') == ADMIN_USER_ID
    except Exception as e:
        logging.error(f"Ошибка проверки админа: {e}")
        return False

def send_message(peer_id, message, keyboard=None):
    """Отправка сообщения"""
    try:
        vk.messages.send(
            peer_id=peer_id,
            message=message,
            random_id=get_random_id(),
            keyboard=keyboard
        )
        logging.info(f"Сообщение отправлено в {peer_id}")
        return True
    except Exception as e:
        logging.error(f"Ошибка отправки сообщения в {peer_id}: {e}")
        return False

def broadcast_message(message):
    """Рассылка сообщения во все чаты"""
    if not chats:
        logging.warning("Нет чатов для рассылки")
        return
    
    success_count = 0
    for chat in chats:
        try:
            if send_message(chat['peer_id'], message):
                success_count += 1
            time.sleep(0.3)  # Задержка чтобы не превысить лимиты
        except Exception as e:
            logging.error(f"Ошибка рассылки в чат {chat['peer_id']}: {e}")
    
    logging.info(f"Рассылка завершена. Успешно: {success_count}/{len(chats)}")

def get_group_posts():
    """Получение последних постов сообщества"""
    try:
        posts = vk.wall.get(owner_id=-int(GROUP_ID), count=5)['items']
        return posts
    except Exception as e:
        logging.error(f"Ошибка получения постов: {e}")
        return []

def check_new_posts():
    """Проверка новых постов"""
    logging.info("Запущен мониторинг новых постов")
    while True:
        try:
            posts = get_group_posts()
            if posts:
                latest_post = posts[0]
                post_time = latest_post['date']
                
                if post_time > last_post_data['time'] and latest_post.get('text'):
                    last_post_data['time'] = post_time
                    last_post_data['text'] = latest_post['text']
                    save_json('last_post.json', last_post_data)
                    
                    # Рассылка поста
                    post_message = f"📢 Новый пост в сообществе!\n\n{latest_post['text'][:1000]}"
                    if len(latest_post['text']) > 1000:
                        post_message += "..."
                    
                    broadcast_message(post_message)
                    logging.info(f"Новый пост отправлен в {len(chats)} чатов")
            
            time.sleep(60)  # Проверка каждую минуту
        except Exception as e:
            logging.error(f"Ошибка проверки постов: {e}")
            time.sleep(60)

def create_keyboard():
    """Создание клавиатуры"""
    keyboard = {
        "one_time": False,
        "buttons": [
            [{
                "action": {
                    "type": "text",
                    "payload": "{\"button\": \"1\"}",
                    "label": "/help"
                },
                "color": "primary"
            }],
            [{
                "action": {
                    "type": "text",
                    "payload": "{\"button\": \"2\"}",
                    "label": "/start"
                },
                "color": "positive"
            }],
            [{
                "action": {
                    "type": "text",
                    "payload": "{\"button\": \"3\"}",
                    "label": "/stop"
                },
                "color": "negative"
            }]
        ]
    }
    return json.dumps(keyboard, ensure_ascii=False)

def handle_private_message(event):
    """Обработка личных сообщений"""
    user_id = event.message.from_id
    message_text = event.message.text.lower()
    
    if not is_admin(user_id):
        send_message(user_id, "❌ У вас нет прав для использования команд.")
        return
    
    keyboard = create_keyboard()
    
    if message_text == '/start':
        send_message(user_id, 
                    "🤖 Бот активирован!\n\n"
                    "Доступные команды:\n"
                    "/help - показать справку\n"
                    "/text - отправить сообщение во все чаты\n"
                    "/stop - остановить бота", 
                    keyboard)
    
    elif message_text == '/help':
        send_message(user_id,
                    "📋 Справка по командам:\n\n"
                    "/start - активировать бота\n"
                    "/text [сообщение] - отправить сообщение во все чаты\n"
                    "/stop - остановить бота\n\n"
                    "Бот автоматически:\n"
                    "• Добавляется в чаты\n"
                    "• Рассылает новые посты из сообщества", 
                    keyboard)
    
    elif message_text.startswith('/text '):
        message_to_send = message_text[6:].strip()
        if message_to_send:
            send_message(user_id, f"📤 Рассылка сообщения: {message_to_send}")
            broadcast_message(message_to_send)
            send_message(user_id, f"✅ Сообщение отправлено в {len(chats)} чатов")
        else:
            send_message(user_id, "❌ Используйте: /text [ваше сообщение]")
    
    elif message_text == '/stop':
        send_message(user_id, 
                    "🛑 Бот остановлен. Для возобновления работы перезапустите приложение.", 
                    keyboard)
        logging.info("Бот остановлен по команде админа")

def main():
    logging.info("Бот запущен...")
    
    # Запуск потока для проверки постов
    post_thread = threading.Thread(target=check_new_posts, daemon=True)
    post_thread.start()
    
    # Основной цикл обработки событий
    while True:
        try:
            for event in longpoll.listen():
                if event.type == VkBotEventType.MESSAGE_NEW:
                    if event.message.peer_id == event.message.from_id:
                        # Личное сообщение
                        handle_private_message(event)
                    
                    else:
                        # Сообщение в беседе
                        chat_id = event.message.peer_id - 2000000000
                        
                        # Проверяем, есть ли уже этот чат в списке
                        chat_exists = any(chat['chat_id'] == chat_id for chat in chats)
                        
                        if not chat_exists:
                            # Добавляем новый чат
                            chat_info = {
                                'chat_id': chat_id,
                                'peer_id': event.message.peer_id,
                                'added_date': datetime.now().isoformat()
                            }
                            chats.append(chat_info)
                            save_json('chats.json', chats)
                            logging.info(f"Бот добавлен в новый чат: {chat_id}")
                            
                            # Приветственное сообщение
                            send_message(event.message.peer_id,
                                        "🤖 Бот успешно добавлен в чат!\n"
                                        "Теперь все новые посты из сообщества будут автоматически приходить сюда.")
                
                elif event.type == VkBotEventType.GROUP_JOIN:
                    # Бота добавили в беседу
                    chat_id = event.object.peer_id - 2000000000
                    
                    chat_info = {
                        'chat_id': chat_id,
                        'peer_id': event.object.peer_id,
                        'added_date': datetime.now().isoformat()
                    }
                    
                    if not any(chat['chat_id'] == chat_id for chat in chats):
                        chats.append(chat_info)
                        save_json('chats.json', chats)
                        logging.info(f"Бот добавлен в чат через событие: {chat_id}")
                        
                        # Приветственное сообщение
                        send_message(event.object.peer_id,
                                    "🤖 Бот успешно добавлен в чат!\n"
                                    "Теперь все новые посты из сообщества будут автоматически приходить сюда.")
        
        except Exception as e:
            logging.error(f"Ошибка в основном цикле: {e}")
            time.sleep(10)

if __name__ == '__main__':
    main()